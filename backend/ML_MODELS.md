# Task 016 — Offline anomaly detection and evaluation

## Scope and approval

This is a **normal-only novelty detection** experiment on the synthetic [Task 015 export](ML_FEATURES.md). Ground-truth labels identify normal training rows and support validation and evaluation. They are never input columns. The experiment uses no live identities, database, external API or serialized model. Performance on these scenarios cannot establish real-world detection accuracy.

The default command performs an integrity and preprocessing audit only. No detector is fitted. Model fitting requires explicit human approval for the dependencies and training. Existing outputs are never overwritten. Use a new output name for a deliberate repeat.

## Commands

Run from the repository root in PowerShell with the existing Python 3.12 virtual environment.

~~~powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -B -m app.modules.ml_anomaly.experiment --output-name task016-audit-repeat
& $py -B -m pytest -p no:cacheprovider --capture=sys -q -rs tests/test_ml_anomaly.py
~~~

The input directory is `datasets/task015/`. If it is absent, reproduce the default export using the [Task 015 instructions](ML_FEATURES.md). The synthetic generator, dependency versions and file contents must be compatible with the supplied manifest.

**Only after approval**, install the two new requirements in the existing environment. Pip also resolves scikit-learn's runtime dependencies.

~~~powershell
& $py -m pip install "numpy==2.2.6" "scikit-learn==1.7.2"
& $py -m pip check
~~~

**Only after approval to fit models**, enable the integration test for its own short synthetic fixture. This test uses a separate seed and does not select settings on the evaluation dataset.

~~~powershell
$env:ACCESSTWIN_APPROVED_ML_TESTS = '1'
try {
    & $py -B -m pytest -p no:cacheprovider --capture=sys -q -rs tests/test_ml_anomaly.py
    if ($LASTEXITCODE -ne 0) { throw 'Review ML tests before continuing' }
} finally {
    Remove-Item Env:ACCESSTWIN_APPROVED_ML_TESTS -ErrorAction SilentlyContinue
}
~~~

After reviewing the selection protocol, execute the approved experiment:

~~~powershell
& $py -B -m app.modules.ml_anomaly.experiment --approved-training --seed 16016 --output-name task016
~~~

Treat the holdout as final evaluation. Repeating the same locked protocol can check reproducibility. Changing settings in response to test metrics requires a new independent holdout for an unbiased comparison.

## Integrity and split discipline

`app/modules/ml_anomaly/data.py` checks all five SHA-256 digests against the manifest, verifies the schema and column order, checks row counts and assignment indices, and enforces one split per organization and template family. The matrix contains no identity key. To detect a reordered matrix even with recomputed digests, the loader regenerates Task 015 in memory and compares all five payloads byte for byte. This is a consistency check, not authentication of a third-party dataset.

Integrity checks include the complete export. The audit does not decode held-out scenario labels for analysis, compute test statistics or transform test rows. Only after every detector configuration and threshold has been frozen to disk does the experiment request the test partition. No test result feeds back into preprocessing, selection or fitting.

| Partition | Rows | Use |
| --- | ---: | --- |
| Training | 1,400 | Fit using 1,288 labeled normal rows. Retain 112 injected rows for audit only. |
| Validation | 300 | Select parameters and score thresholds using both classes |
| Test | 300 | Evaluate locked configurations once, then report all-split overlaps |

The existing grouped split is preserved. No row is deduplicated, relabeled or moved. The dataset identifier is the SHA-256 of the manifest, which contains the per-file hashes. The experiment seed is independent of the synthetic generator seed.

## Preprocessing

The loader enforces all 14 Task 015 columns and their declared order. It rejects invalid widths, missing or nonfinite values, invalid binary and count fields, impossible role count relationships, inconsistent degree totals and out-of-range peer rarity. Metadata, IDs and scenarios are excluded from the input matrix.

Use only normal training records to detect constant columns and compute column means and population standard deviations. Each retained feature becomes (value minus training mean) divided by training standard deviation. Never update these values on validation or test. The current matrix drops constant `in_degree`, redundant `degree` and redundant `out_degree`. In this graph, out-degree equals direct and inherited assignment counts plus direct group count plus the machine indicator. Revisit this relationship if graph directions or edge types change.

The retained 11 features are `is_machine`, `enabled`, `effective_role_count`, `direct_role_count`, `inherited_role_count`, `privileged_role_count`, `group_membership_count`, `accessible_client_count`, `peer_role_count_z`, `peer_client_count_z` and `peer_role_rarity`. Task 015 peer features assume an entire organization snapshot is available at inference.

### Observed audit results

For the default export, the 1,700 training and validation rows yield 931 unique vectors. **28 distinct vectors occur in both partitions**. Eleven vectors have conflicting labels among 44 rows. Four of the conflicting vectors occur in both partitions. These counts agree for the raw and selected columns. The audit records zero-based row groups for investigation. The locked run reports overlaps across all three partitions below.

Independent organizations can produce the same aggregate features. Conflicting labels show that features alone cannot distinguish every intervention. LOF can also assign extreme scores around repeated points. Inspect subgroup false positives and avoid interpreting anomaly scores as probabilities.

## Selection protocol

`models.py` enumerates the following candidates. Higher scores always indicate more anomalous examples. Only the 1,288 normal training examples enter either estimator's fit call.

| Detector | Score and settings |
| --- | --- |
| All normal | Constant 0 with fixed threshold 0.5 |
| Statistical baseline | Largest absolute standardized coordinate per row, with validation-selected threshold |
| Isolation Forest | Negative score_samples. Cross 100 and 200 trees with 128 and 256 samples per tree. Fixed random_state from the experiment seed and one job. |
| Local Outlier Factor | Negative score_samples on unseen records, novelty=True, Euclidean KD-tree, one job, 10, 20 or 35 neighbors |

Both learned estimators use contamination=auto. Classification uses the independently selected score threshold rather than estimator predict defaults. LOF is never evaluated on the fitted examples.

For each tunable candidate, sweep distinct validation scores in descending order. Predict anomalous for score greater than or equal to threshold. Tied observations enter together. Maximize validation F1, break ties by fewer false positives, then prefer the higher threshold. Across candidate settings, use F1, then fewer false positives, then the first configuration in the documented grid. Both validation classes must be present. Keep one winner per detector and compare all four on the same held-out rows without refitting.

## Evaluation

`metrics.py` computes binary precision, recall, F1, false-positive rate, TN/FP/FN/TP counts and the following additional measurements:

- **Average precision (AP)** sums precision weighted by each increase in recall, processing tied scores together. This is a step-based precision-recall summary. Trapezoidal PR-AUC is not reported.
- **ROC-AUC** uses trapezoids over the grouped ROC points. It is undefined with only one class.
- **Scenario detection** includes support, detections and recall for each Task 015 anomaly category.
- **Legitimate administrators** are normal rows with an authorized administrative baseline. Report support, false positives and their false-positive rate separately.

Undefined denominators produce JSON null, except precision and F1 use zero when no positives are predicted. Timing uses elapsed wall-clock seconds. Fit time measures estimator fitting only, with zero for baselines. Inference time covers scoring and conversion to the common anomaly score. Selection time includes preprocessing transforms, candidates and validation evaluations. Times vary by machine and load.

## Synthetic held-out test results

Source: `experiments/artifacts/task016/summary.json`, experiment seed 16016. **All performance metrics below describe 300 synthetic held-out rows (276 normal, 24 injected anomalies). They do not measure real-world performance.**

### Settings locked before test access

Validation selected the tunable settings and thresholds. The all-normal control was fixed. A score at or above the threshold triggers an alert.

| Detector | Configuration | Threshold |
| --- | --- | ---: |
| All normal | Constant score of zero (fixed) | 0.5 |
| Max absolute z-score | Maximum absolute standardized feature value | 3.566827591750339 |
| Isolation Forest | `n_estimators=100`, `max_samples=256`, `max_features=1.0`, `bootstrap=False`, `random_state=16016` | 0.6588509217566763 |
| LOF | `n_neighbors=35`, `novelty=True`, Euclidean KD-tree, `leaf_size=30` | 2.307738692743427 |

### Model comparison and confusion matrices

FPR is the fraction of normal rows flagged. Metrics are rounded to four decimal places.

| Detector | Precision | Recall | F1 | FPR | AP | ROC-AUC |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| All normal | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0800 | 0.5000 |
| Max absolute z-score | 0.4857 | 0.7083 | 0.5763 | 0.0652 | 0.6074 | 0.8963 |
| Isolation Forest | 0.7333 | 0.4583 | 0.5641 | 0.0145 | 0.6831 | 0.9061 |
| LOF | 0.5484 | 0.7083 | 0.6182 | 0.0507 | 0.4989 | 0.9005 |

Each row gives one confusion matrix. The first two counts cover actual normal rows and the last two cover actual anomalies.

| Detector | TN | FP | FN | TP |
| --- | ---: | ---: | ---: | ---: |
| All normal | 276 | 0 | 24 | 0 |
| Max absolute z-score | 258 | 18 | 7 | 17 |
| Isolation Forest | 272 | 4 | 13 | 11 |
| LOF | 262 | 14 | 7 | 17 |

### Scenario recall and legitimate administrator false positives

Scenario cells show detections divided by injected cases (recall). The last column shows false alerts among the six legitimate administrators (subgroup FPR).

| Detector | Excess privilege | Machine admin | Peer outlier | Unusual combination | Legitimate admin FPR |
| --- | ---: | ---: | ---: | ---: | ---: |
| All normal | 0/2 (0%) | 0/5 (0%) | 0/10 (0%) | 0/7 (0%) | 0/6 (0%) |
| Max absolute z-score | 2/2 (100%) | 5/5 (100%) | 10/10 (100%) | 0/7 (0%) | 6/6 (100%) |
| Isolation Forest | 2/2 (100%) | 0/5 (0%) | 9/10 (90%) | 0/7 (0%) | 2/6 (33.3%) |
| LOF | 0/2 (0%) | 4/5 (80%) | 9/10 (90%) | 4/7 (57.1%) | 4/6 (66.7%) |

LOF and the statistical baseline each detected 17 anomalies. Only LOF detected any unusual combinations (4 of 7). Isolation Forest produced the fewest false alerts among the three tunable detectors (4), but missed every machine-admin and unusual-combination case.

### Research limitations

- One grouped split and one experiment seed cannot establish stability across populations or time. The synthetic anomaly mix and 8% prevalence affect precision and F1.
- Each scenario contains only 2 to 10 cases. One additional false alert among legitimate administrators changes their FPR by 16.7 percentage points.
- Across all three synthetic partitions, 51 selected feature vectors appeared in multiple partitions. Eleven distinct vectors had conflicting labels across 48 rows. Identical inputs limit how well a score can separate injected behavior from legitimate access.
- Real deployments may lack complete organization snapshots for peer features. Assess generalization and administrator alert burden independently before operational use.

## Outputs and reproducibility

`experiments/artifacts/<output-name>/` is Git-ignored. No estimator is saved or deserialized.

| File | Availability | Contents |
| --- | --- | --- |
| audit.json | Audit and approved run | Dataset hashes, generator manifest, seed, versions, scaler parameters, selected and removed features, training/validation overlap and contradictions |
| selection.json | Approved run before test access | Locked detector settings, thresholds, scaler, dataset identifier, seed and runtime versions |
| predictions.csv | Approved run | Validation and test row indices, detector, actual label, scenario, legitimate administrator flag, score, threshold and prediction |
| summary.json | Approved run | Audit metadata, all-split collision reports, candidate validation metrics, selected settings, validation and test results and timings |

No predictions for the normal training rows are produced. Check reproducibility using the same source, inputs, seed and library versions. Compare selections, predictions and metrics separately from elapsed times. Small numeric differences are possible across numerical libraries and hardware.
