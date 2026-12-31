"""Optional worker-local novelty detectors and snapshot-scoped evidence."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
from typing import Literal

from pydantic import BaseModel

from app.modules.ml_features.features import extract
from .engine import assess
from .schemas import Assessment

SELECTION = Path(__file__).resolve().parents[4] / "experiments/artifacts/task016/selection.json"
DIGEST = "01582bfda0b702f37b20cc80516d2ae08d39de26dbeb32863ae203e50eb0bd20"
VERSION = "016.1-" + DIGEST[:12]


class Signal(BaseModel):
    score: float
    threshold: float
    flagged: bool


class Identity(BaseModel):
    identity_id: str
    features: dict[str, int | float]
    same_kind_peers: int
    outside_normal_range: list[str]
    isolation_forest: Signal | None = None
    lof: Signal | None = None
    agreement: Literal["both_flagged", "neither_flagged", "split"] | None = None
    advisory_review: bool | None = None


class Hybrid(BaseModel):
    rules: Assessment
    model_version: str = VERSION
    model_status: Literal["disabled", "initialization_failed", "available", "inference_failed"]
    experimental: bool = True
    identity_count: int
    insufficient_data: bool
    outside_synthetic_size_range: bool
    identities: list[Identity]


@dataclass(frozen=True)
class Models:
    scaler: object
    bounds: dict
    detectors: dict

    def score(self, features):
        from app.modules.ml_anomaly.data import FIELDS

        matrix = self.scaler.transform_values(
            tuple(row[k] for k in FIELDS) for row in features.values())
        output = {}
        for name, (detector, threshold) in self.detectors.items():
            scores, _ = detector.score(matrix)
            if len(scores) != len(matrix) or not all(map(isfinite, scores)):
                raise ValueError("Invalid scores")
            output[name] = [Signal(score=s, threshold=threshold, flagged=s >= threshold)
                            for s in scores]
        return output


def _fit(raw):
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unrecognized selection")
    from app.modules.ml_anomaly import data, experiment, models

    frozen = json.loads(raw)
    if (frozen["experiment_version"] != experiment.VERSION
            or frozen["libraries"] != experiment.versions()):
        raise ValueError("Incompatible runtime")
    folder = data.DATASETS / "task015"
    manifest = (folder / "manifest.json").read_bytes()
    if sha256(manifest).hexdigest() != frozen["dataset_manifest_sha256"]:
        raise ValueError("Unexpected dataset")
    dataset = data.validate({"manifest.json": manifest, **{
        name: (folder / name).read_bytes() for name in data.FILES}})
    normal = [r for r in dataset.partition("train") if r.label == 0]
    scaler = data.preprocessing(normal)
    if json.loads(json.dumps(asdict(scaler))) != frozen["scaler"]:
        raise ValueError("Preprocessing mismatch")
    matrix = scaler.transform(normal)
    detectors = {}
    for name in ("isolation_forest", "lof"):
        spec = frozen["detectors"][name]
        params = {k: spec["parameters"][k] for k in models.GRID[name][0]}
        detector = models.fit_candidate(name, params, matrix, frozen["seed"])
        if detector.params != spec["parameters"]:
            raise ValueError("Estimator mismatch")
        detectors[name] = detector, spec["threshold"]
    bounds = {k: (min(col), max(col)) for k, col in
              zip(data.FIELDS, zip(*(r.values for r in normal)), strict=True)}
    return Models(scaler, bounds, detectors)


def initialize():
    try:
        return _fit(SELECTION.read_bytes())
    except Exception:
        # Optional libraries, artifacts and native estimator failures are isolated.
        return "initialization_failed"


def hybrid(data, runtime=None):
    rules = assess(data)
    features = extract(data)
    count = len(features)
    machines = sum(row["is_machine"] for row in features.values())
    status = runtime or "disabled"
    scores = None
    bounds = {}
    if isinstance(runtime, Models):
        status = "available"
        bounds = runtime.bounds
        if count:
            try:
                scores = runtime.score(features)
            except Exception:
                status = "inference_failed"

    identities = []
    for i, (key, row) in enumerate(features.items()):
        peers = (machines if row["is_machine"] else count - machines) - 1
        item = Identity(identity_id=key, features=row, same_kind_peers=peers,
                        outside_normal_range=[k for k, (lo, hi) in bounds.items()
                                              if not lo <= row[k] <= hi])
        if scores:
            item.isolation_forest = scores["isolation_forest"][i]
            item.lof = scores["lof"][i]
            flags = item.isolation_forest.flagged + item.lof.flagged
            item.agreement = ("neither_flagged", "split", "both_flagged")[flags]
            item.advisory_review = flags > 0
        identities.append(item)
    return Hybrid(rules=rules, model_status=status, identity_count=count,
                  insufficient_data=count < 40 or any(not x.same_kind_peers for x in identities),
                  outside_synthetic_size_range=not 40 <= count <= 60, identities=identities)
