# Hybrid risk assessment

`GET /api/v1/organizations/{organization_id}/risks/hybrid` accepts the same optional
`snapshot_id` UUID and requires the same `risks.view` access as the [risk endpoint](RISK_ENGINE.md).
Both routes use the authorized organization and the same snapshot loader, size limits
and error handling. Omit the query parameter for the latest eligible snapshot.
No writes, remediation, external inference or cross-request snapshot cache occur.

## Evidence and review

* `rules` is the complete Task 014 response. Its policy, finding IDs, evidence,
  severity and counts remain authoritative. Join findings to `identities` by
  `identity_id` within this response. Identities without findings also appear.
* Task 015 [features](ML_FEATURES.md) come from the same projection through NetworkX.
  They include assignment counts, graph degrees, group and client counts, privileged
  roles and peer deviations. Same-kind peer count describes the available fallback
  population. Actual comparison uses matching groups first.
* Each detector reports negative score_samples, its frozen threshold and a flag
  for score >= threshold. Higher values indicate more unusual observations on
  that detector's scale. Scores are neither probabilities nor directly comparable
  across detectors. Either flag suggests advisory review. Agreement records both,
  neither or split flags and conveys no calibrated confidence.
* Every live result is experimental. The 11-identity demo falls outside the
  synthetic 40–60 range. We mark fewer than 40 identities or any identity without
  same-kind peers as insufficient. More than 60 also triggers the size warning.
  Small nonempty snapshots still receive advisory scores when available.
  Empty snapshots return no identities. With initialized models,
  `outside_normal_range` lists input fields beyond normal training minima or maxima.
  This screen cannot detect every distribution shift. Without initialized models
  the list is empty and range coverage is unknown.
* `model_version` identifies the targeted experiment and selection digest prefix.
  Check `model_status` before interpretation. Disabled, initialization_failed and
  inference_failed responses preserve rules and features with null detector,
  agreement and review fields. A failed detector invalidates the whole score batch.
  NetworkX remains required for deterministic graph analysis.

## Initialization and testing

Run from the repository root in PowerShell with the existing backend environment.
Keep the trusted local Task 015 export in `datasets/task015/` and the approved
[Task 016](ML_MODELS.md) selection in `experiments/artifacts/task016/selection.json`.
Preserve exact bytes and library versions. The selection SHA-256 is
`01582bfda0b702f37b20cc80516d2ae08d39de26dbeb32863ae203e50eb0bd20`.
A replacement requires review of the code pin. No serialized estimators are loaded.

```powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -B -m pytest -q -p no:cacheprovider --tb=short -rs
& $py -B -c "from app.modules.risk_analysis.hybrid import initialize, Models; assert isinstance(initialize(), Models), 'Check local artifacts and versions'"
```

The frozen integration test skips when the local selection is absent. The separate
Task 016 estimator experiment remains opt-in. The standalone check fits in a
disposable process. To enable the API in an already configured backend shell
from the same directory, run

```powershell
$env:ACCESSTWIN_HYBRID_ML = '1'
& $py -B -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

FastAPI lifespan initializes once per worker. Restart after fixing artifacts
or changing the switch. Set it to `0` and restart for rules and features only.
Startup checks the pinned selection, runtime versions and manifest digest, then
uses Task 016 checksum, schema, split and generator replay validation across
the export. Only the training partition is requested. Normal rows alone determine
the scaler and bounds. The scaler must match the frozen selection. Each estimator
is fitted once with the selected settings and seed and checked against the full
parameter map. No threshold search, validation or held-out evaluation runs.
Requests only transform and score the current snapshot in memory.
