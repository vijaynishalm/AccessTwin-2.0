"""Audit by default. Training and final evaluation require explicit approval."""
import argparse
from dataclasses import asdict
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
import platform
import re
from time import perf_counter

from app.modules.ml_features.export import csv_bytes, json_bytes
from .data import collisions, load, preprocessing
from .metrics import evaluate
from .models import select

OUTPUT = Path(__file__).resolve().parents[4] / "experiments" / "artifacts"
VERSION = "016.1"


def versions():
    result = {"python": platform.python_version()}
    for package in ("numpy", "scikit-learn", "scipy", "networkx", "joblib", "threadpoolctl"):
        try:
            result[package] = version(package)
        except PackageNotFoundError:
            result[package] = None
    return result


def write(path, content):
    with path.open("xb") as stream:
        stream.write(content)


def prepare(dataset, seed):
    train = dataset.partition("train")
    validation = dataset.partition("validation")
    normal = [row for row in train if row.label == 0]
    scaler = preprocessing(normal)
    audit = dict(
        experiment_version=VERSION, experiment_seed=seed, dataset_manifest_sha256=dataset.checksum,
        dataset_manifest=dataset.manifest, libraries=versions(),
        protocol="normal-only novelty detection", training_rows=len(train),
        fit_rows=len(normal), validation_rows=len(validation), scaler=asdict(scaler),
        redundant_features=["degree", "out_degree"],
        train_validation_overlap=collisions(train + validation),
        train_validation_selected_overlap=collisions(train + validation, scaler.selected),
    )
    return train, normal, validation, scaler, audit


def predictions(name, rows, scores, threshold):
    for row, score in zip(rows, scores, strict=True):
        yield dict(model=name, split=row.split, row_index=row.index, label=row.label,
                   scenario=row.scenario, legitimate_admin=int(row.administrator),
                   anomaly_score=score, threshold=threshold, predicted=int(score >= threshold))


def run(dataset, output, seed, *, approved=False):
    train, normal, validation, scaler, audit = prepare(dataset, seed)
    output.mkdir(parents=True, exist_ok=False)
    write(output / "audit.json", json_bytes(audit))
    if not approved:
        return
    start = perf_counter()
    winners = select(normal, validation, scaler, seed)
    selection_seconds = perf_counter() - start
    frozen = {name: dict(parameters=s.detector.params, threshold=s.threshold)
              for name, s in winners.items()}
    write(output / "selection.json", json_bytes(dict(
        seed=seed, dataset_manifest_sha256=dataset.checksum, scaler=asdict(scaler),
        detectors=frozen, experiment_version=VERSION, libraries=audit["libraries"])))
    # All choices are written before decoding held-out examples. No refitting.
    test = dataset.partition("test")
    matrix = scaler.transform(test)
    results, records = {}, []
    for name, choice in winners.items():
        scores, seconds = choice.detector.score(matrix)
        results[name] = dict(
            **frozen[name], validation=choice.validation, candidates=choice.candidates,
            test=evaluate(test, scores, choice.threshold), fit_seconds=choice.detector.fit_seconds,
            validation_inference_seconds=choice.inference_seconds, test_inference_seconds=seconds,
        )
        records.extend(predictions(name, validation, choice.scores, choice.threshold))
        records.extend(predictions(name, test, scores, choice.threshold))
    all_rows = train + validation + test
    summary = dict(**audit, selection_seconds=selection_seconds, test_rows=len(test),
                   all_split_overlap=collisions(all_rows),
                   all_split_selected_overlap=collisions(all_rows, scaler.selected), results=results)
    write(output / "predictions.csv", csv_bytes(list(records[0]), records))
    write(output / "summary.json", json_bytes(summary))


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--approved-training", action="store_true",
                        help="After human approval, run validation selection and final evaluation")
    parser.add_argument("--seed", type=int, default=16016)
    parser.add_argument("--output-name")
    args = parser.parse_args()
    name = args.output_name or ("task016" if args.approved_training else "task016-audit")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", name) or not 0 <= args.seed < 2**32:
        parser.error("Invalid output name or seed")
    output = OUTPUT / name
    for directory in (OUTPUT.parent, OUTPUT, output):
        if directory.is_symlink() or directory.is_junction():
            parser.error("Linked output paths are unsupported")
    if output.exists():
        parser.error("Choose a fresh output name")
    if args.approved_training and any(versions()[p] is None for p in ("numpy", "scikit-learn")):
        parser.error("Approved ML dependencies must be available before training")
    run(load(), output, args.seed, approved=args.approved_training)
    print("Experiment complete" if args.approved_training else "Audit only, no model fitted")
    print(f"Output: experiments/artifacts/{name}")


if __name__ == "__main__":
    main()
