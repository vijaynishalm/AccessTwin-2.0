"""Model selection has no access to held-out examples."""
from dataclasses import dataclass
from time import perf_counter

from .metrics import choose_threshold, evaluate

GRID = {
    "all_normal": [{}],
    "max_abs_z": [{}],
    "isolation_forest": [
        dict(n_estimators=trees, max_samples=samples)
        for trees in (100, 200) for samples in (128, 256)
    ],
    "lof": [dict(n_neighbors=k) for k in (10, 20, 35)],
}


@dataclass(frozen=True)
class Detector:
    name: str
    params: dict
    estimator: object
    fit_seconds: float

    def score(self, matrix):
        start = perf_counter()
        if self.name == "all_normal":
            scores = [0.0] * len(matrix)
        elif self.name == "max_abs_z":
            scores = [max(map(abs, row)) for row in matrix]
        else:
            scores = [-float(value) for value in self.estimator.score_samples(matrix)]
        return scores, perf_counter() - start


def fit_candidate(name, params, matrix, seed):
    if name in ("all_normal", "max_abs_z"):
        return Detector(name, {}, None, 0.0)
    if name == "isolation_forest":
        from sklearn.ensemble import IsolationForest
        estimator = IsolationForest(**params, random_state=seed, n_jobs=1, contamination="auto")
    elif name == "lof":
        from sklearn.neighbors import LocalOutlierFactor
        estimator = LocalOutlierFactor(**params, novelty=True, algorithm="kd_tree",
                                       metric="euclidean", contamination="auto", n_jobs=1)
    else:
        raise ValueError("Unknown detector")
    start = perf_counter()
    estimator.fit(matrix)
    elapsed = perf_counter() - start
    return Detector(name, estimator.get_params(deep=False), estimator, elapsed)


@dataclass(frozen=True)
class Selection:
    detector: Detector
    threshold: float
    validation: dict
    scores: list
    inference_seconds: float
    candidates: list


def select(normal, validation, scaler, seed):
    if not normal or any(r.split != "train" or r.label for r in normal):
        raise ValueError("Only normal training examples can be fitted")
    if any(r.split != "validation" for r in validation) or {r.label for r in validation} != {0, 1}:
        raise ValueError("Expected validation data containing both classes")
    train_matrix = scaler.transform(normal)
    validation_matrix = scaler.transform(validation)
    selected = {}
    for name, grid in GRID.items():
        best = None
        trials = []
        for params in grid:
            detector = fit_candidate(name, params, train_matrix, seed)
            scores, seconds = detector.score(validation_matrix)
            threshold = 0.5 if name == "all_normal" else choose_threshold(validation, scores)
            metrics = evaluate(validation, scores, threshold)
            rank = (metrics["f1"], -metrics["confusion_matrix"]["fp"])
            trials.append(dict(parameters=params, threshold=threshold, validation=metrics,
                               fit_seconds=detector.fit_seconds, inference_seconds=seconds))
            if best is None or rank > best[0]:
                best = rank, detector, threshold, metrics, scores, seconds
        selected[name] = Selection(*best[1:], trials)
    return selected
