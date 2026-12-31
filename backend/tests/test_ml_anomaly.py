"""No learned estimator runs without a separate explicit training-test opt-in."""
from dataclasses import replace
from hashlib import sha256
import json
import os
from unittest.mock import Mock

import pytest

from app.modules.ml_anomaly import data, experiment, metrics, models
from app.modules.ml_features.export import artifacts, json_bytes
from app.modules.ml_features.synthetic import Config


@pytest.fixture(scope="module")
def files():
    return artifacts(Config(seed=8765, records=560, families=7))


@pytest.fixture(scope="module")
def dataset(files):
    return data.validate(files)


def resigned(files, name, content):
    manifest = json.loads(files["manifest.json"])
    manifest["sha256"][name] = sha256(content).hexdigest()
    return {**files, name: content, "manifest.json": json_bytes(manifest)}


def test_integrity_and_permutation(files):
    with pytest.raises(ValueError, match="checksum"):
        data.validate({**files, "features.csv": files["features.csv"] + b" "})
    lines = files["features.csv"].splitlines(keepends=True)
    lines[1:] = reversed(lines[1:])
    with pytest.raises(ValueError, match="alignment"):
        data.validate(resigned(files, "features.csv", b"".join(lines)))


def test_schema_and_grouping(files):
    content = files["features.csv"].replace(b"enabled", b"label", 1)
    with pytest.raises(ValueError, match="header"):
        data.validate(resigned(files, "features.csv", content))
    lines = files["splits.csv"].decode().splitlines()
    org = lines[1].split(",")[1]
    for i, line in enumerate(lines[2:], 2):
        if org in line:
            prefix, split = line.rsplit(",", 1)
            lines[i] = prefix + (",validation" if split == "train" else ",train")
            break
    with pytest.raises(ValueError, match="overlapping"):
        data.validate(resigned(files, "splits.csv", "\n".join(lines).encode()))


@pytest.mark.parametrize("index,value", [(0, "2"), (1, ""), (3, "-1"), (5, "0.1"),
                                         (10, "999"), (11, "NaN"), (12, "inf"), (13, "1.5")])
def test_invalid_numbers(files, index, value):
    row = files["features.csv"].decode().splitlines()[1].split(",")
    row[index] = value
    with pytest.raises(ValueError):
        data.numeric(row)


def test_normal_only_preprocessing(dataset):
    train, normal, validation, scaler, audit = experiment.prepare(dataset, 17)
    assert len(normal) == audit["fit_rows"] < len(train)
    assert "in_degree" in scaler.constants
    assert not set(scaler.selected) & {"degree", "out_degree", "label", "scenario"}
    matrix = scaler.transform(normal)
    for column in zip(*matrix):
        assert sum(column) / len(column) == pytest.approx(0, abs=1e-10)
        assert sum(x*x for x in column) / len(column) == pytest.approx(1)
    for bad in (train, normal + validation[:1], [replace(normal[0], split="test")]):
        with pytest.raises(ValueError):
            data.preprocessing(bad)
        with pytest.raises(ValueError):
            models.select(bad, validation, scaler, 17)
    with pytest.raises(ValueError):
        models.select(normal, [replace(validation[0], split="test")], scaler, 17)


def test_constant_selection_never_uses_heldout():
    def row(i, a, b):
        return data.Row(i, "train", (a, b) + (0,) * 12, 0, "normal", False)
    scaler = data.preprocessing([row(0, 0, 1), row(1, 1, 1)])
    assert scaler.selected == ("is_machine",)
    assert scaler.transform([replace(row(2, 0, 0), split="validation")]) == [[-1.0]]


def examples():
    return [data.Row(i, "validation", (i % 2,), y,
                     "machine_admin" if y else "normal", i == 1)
            for i, y in enumerate([1, 0, 1, 0])]


def test_tied_metrics_and_subgroups():
    rows = examples()
    scores = [0.9, 0.8, 0.8, 0.1]
    threshold = metrics.choose_threshold(rows, scores)
    assert threshold == 0.8
    result = metrics.evaluate(rows, scores, threshold)
    assert result["confusion_matrix"] == dict(tn=1, fp=1, fn=0, tp=2)
    assert result["precision"] == pytest.approx(2/3)
    assert result["recall"] == 1 and result["f1"] == 0.8
    assert result["average_precision"] == pytest.approx(5/6)
    assert result["roc_auc"] == 0.875
    assert result["false_positive_rate"] == 0.5
    assert result["legitimate_administrators"]["false_positive_rate"] == 1
    assert result["by_scenario"]["machine_admin"]["recall"] == 1
    assert result["by_scenario"]["peer_outlier"]["recall"] is None


def test_constant_and_undefined_metrics():
    rows = examples()
    result = metrics.evaluate(rows, [0.] * 4, 0.5)
    assert result["average_precision"] == result["roc_auc"] == 0.5
    assert result["precision"] == result["recall"] == result["f1"] == 0
    result = metrics.evaluate(rows[1::2], [0., 0.], 0.5)
    assert result["roc_auc"] is result["average_precision"] is result["recall"] is None
    with pytest.raises(ValueError):
        metrics.choose_threshold(rows[1::2], [0., 0.])
    with pytest.raises(ValueError):
        metrics.choose_threshold([replace(r, split="test") for r in rows], [0.] * 4)


def test_collision_reporting_keeps_all_rows():
    rows = examples()
    rows.append(replace(rows[0], label=0, split="train", index=4))
    report = data.collisions(rows, ("is_machine",))
    assert report["rows"] == 5 and report["unique_vectors"] == 2
    assert report["contradictory_shared_vectors"] == 1
    assert report["contradictory_row_groups"] == report["shared_row_groups"] == [[0, 2, 4]]


def test_audit_cannot_call_models_or_read_test(dataset, monkeypatch):
    observed = []
    original = dataset.partition

    def partition(split):
        observed.append(split)
        assert split != "test"
        return original(split)

    monkeypatch.setattr(dataset, "partition", partition)
    monkeypatch.setattr(experiment, "select", Mock(side_effect=AssertionError))
    written = []
    monkeypatch.setattr(experiment, "write", lambda _, content: written.append(content))
    output = Mock()
    output.__truediv__ = Mock(return_value=None)
    experiment.run(dataset, output, 16)
    assert observed == ["train", "validation"]
    assert len(written) == 1 and "results" not in json.loads(written[0])


def test_freeze_before_holdout_and_selection_reproducibility(dataset, monkeypatch):
    # Use synthetic score functions only. No scikit-learn imports or estimator fits.
    from unittest.mock import MagicMock
    original = dataset.partition
    written = {}

    def partition(split):
        if split == "test":
            assert "selection.json" in written
        return original(split)

    def stub(name, params, matrix, seed):
        assert len(matrix) == sum(r.label == 0 for r in original("train"))
        return models.Detector("max_abs_z", params, None, 0.0)

    monkeypatch.setattr(dataset, "partition", partition)
    monkeypatch.setattr(models, "fit_candidate", stub)
    monkeypatch.setattr(experiment, "write", lambda name, content: written.update({name: content}))
    output = MagicMock()
    output.__truediv__.side_effect = lambda name: name
    experiment.run(dataset, output, 16, approved=True)
    expected = written.copy()
    written.clear()
    experiment.run(dataset, output, 16, approved=True)
    assert expected["selection.json"] == written["selection.json"]
    assert expected["predictions.csv"] == written["predictions.csv"]


@pytest.mark.skipif(os.environ.get("ACCESSTWIN_APPROVED_ML_TESTS") != "1",
                    reason="Model fitting requires explicit human approval")
def test_approved_real_estimators(dataset):
    from sklearn.metrics import average_precision_score, roc_auc_score

    _, normal, validation, scaler, _ = experiment.prepare(dataset, 16)
    a = models.select(normal, validation, scaler, 16)
    b = models.select(normal, validation, scaler, 16)
    assert a["lof"].detector.estimator.novelty is True
    assert a["lof"].detector.estimator.n_samples_fit_ == len(normal)
    assert a["isolation_forest"].detector.estimator.random_state == 16
    for name, result in a.items():
        assert result.scores == pytest.approx(b[name].scores)
        assert result.threshold == pytest.approx(b[name].threshold)
        assert result.detector.params == b[name].detector.params
        y = [r.label for r in validation]
        assert result.validation["average_precision"] == pytest.approx(average_precision_score(y, result.scores))
        assert result.validation["roc_auc"] == pytest.approx(roc_auc_score(y, result.scores))
