"""Binary novelty metrics with higher scores indicating greater anomaly."""
from collections import defaultdict
from math import isfinite

from app.modules.ml_features.synthetic import SCENARIOS


def points(rows, scores):
    """Sweep whole tie groups together, including all tied boundary observations."""
    buckets = defaultdict(lambda: [0, 0])
    for row, score in zip(rows, scores, strict=True):
        if not isfinite(score) or row.label not in (0, 1):
            raise ValueError("Invalid score or label")
        buckets[score][row.label] += 1
    tp = fp = 0
    for threshold in sorted(buckets, reverse=True):
        negatives, positives = buckets[threshold]
        tp += positives
        fp += negatives
        yield threshold, tp, fp


def choose_threshold(rows, scores):
    if any(r.split != "validation" for r in rows) or {r.label for r in rows} != {0, 1}:
        raise ValueError("Threshold selection needs both classes in validation only")
    positives = sum(r.label for r in rows)
    return max((2 * tp / (tp + fp + positives), -fp, threshold)
               for threshold, tp, fp in points(rows, scores))[2]


def rate(numerator, denominator):
    return numerator / denominator if denominator else None


def evaluate(rows, scores, threshold):
    positives = sum(r.label for r in rows)
    negatives = len(rows) - positives
    # Average precision is a recall-weighted step sum, not trapezoidal PR-AUC.
    # ROC area uses trapezoids over cumulative FP/TP counts.
    ap = area = last_tp = last_fp = 0
    for _, tp, fp in points(rows, scores):
        ap += (tp - last_tp) * tp / (tp + fp)
        area += (fp - last_fp) * (tp + last_tp) / 2
        last_tp, last_fp = tp, fp
    predicted = [int(s >= threshold) for s in scores]
    tp = sum(p * row.label for row, p in zip(rows, predicted))
    fp = sum(predicted) - tp
    tn, fn = negatives - fp, positives - tp
    admins = [p for r, p in zip(rows, predicted) if r.label == 0 and r.administrator]
    categories = {}
    for scenario in SCENARIOS:
        flags = [p for r, p in zip(rows, predicted) if r.scenario == scenario and r.label]
        categories[scenario] = dict(support=len(flags), detected=sum(flags),
                                    recall=rate(sum(flags), len(flags)))
    return dict(
        confusion_matrix=dict(tn=tn, fp=fp, fn=fn, tp=tp),
        precision=rate(tp, tp + fp) or 0.0, recall=rate(tp, positives),
        f1=rate(2 * tp, 2 * tp + fp + fn) or 0.0,
        average_precision=rate(ap, positives), roc_auc=rate(area, positives * negatives),
        false_positive_rate=rate(fp, negatives), by_scenario=categories,
        legitimate_administrators=dict(support=len(admins), false_positives=sum(admins),
                                       false_positive_rate=rate(sum(admins), len(admins))),
    )
