# Task 015 — Synthetic IAM features

This offline experiment generates independent organization graphs and numeric identity features for a future anomaly detection study. All identities and assignments are synthetic. It uses the existing Python 3.12 environment, Task 013 graph builder, Task 012 composite expansion and Task 014 qualified privilege catalog. It opens no database session, contacts no identity provider and trains no model.

## Reproduce the export

From the repository root in PowerShell, using the existing backend environment:

~~~powershell
Set-Location backend
$py = '.\.venv\Scripts\python.exe'
& $py -B -m app.modules.ml_features.export --seed 15015 --records 2000 --families 20 --anomaly-rate 0.08 --output-name task015
~~~

The initial export already occupies `datasets/task015/`. The command refuses to overwrite an existing directory. For a repeat, choose a fresh name and compare the bytes of all files:

~~~powershell
& $py -B -m app.modules.ml_features.export --output-name task015_repeat
if ($LASTEXITCODE -ne 0) { throw 'Generation failed' }
foreach ($file in Get-ChildItem -File ..\datasets\task015) {
    $copy = Join-Path ..\datasets\task015_repeat $file.Name
    if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $copy).Hash) {
        throw "Mismatch in $($file.Name)"
    }
}
~~~

A base scenario is a family of two synthetic organizations. Configure 7–100 families, an average of 80–400 records per family and an anomaly rate between 0 and 0.25. Each organization's intervention count is rounded independently. The seed controls templates, organization sizes, baseline access, interventions, splits and final row order. Keep the source revision, configuration, Python and NetworkX versions fixed for byte-level comparisons. Generator version 015.1 was verified on Python 3.12.10 and NetworkX 3.7.

## Files and alignment

All six exports live under the existing Git-ignored datasets directory. The tracked schema definitions are in `app/modules/ml_features/features.py` and `export.py`.

| File | Contents |
| --- | --- |
| features.csv | Fourteen numeric model inputs with a header and no index or identifier column |
| schema.json | Ordered column names, types, definitions, metadata columns and target meaning |
| scenarios.jsonl | Row index, tenant-local synthetic identity ID, binary label, scenario, injected direct grants and legitimate administrative baseline grants |
| splits.csv | Row index, synthetic organization UUID, base scenario ID and split |
| manifest.json | Generator and privilege catalog versions, seed, configuration, runtime versions, split sizes and SHA-256 digests of the other five files |
| statistics.json | Overall and per-split class counts, scenario counts, organizations, families, feature minima, maxima, means and population standard deviations |

Row index zero means the first data row after the CSV header. Assign the index before filtering or sorting. Use the split file to select rows by position. Preserve the pair of organization ID and local identity ID for analysis outside the feature matrix. Never concatenate the metadata files with model inputs. The generator shuffles the aligned records before export.

## Graph and features

`synthetic.py` builds a fresh in-memory projection per organization. Families share a department portfolio and editor and machine rates. The two organizations have separate deterministic random streams and UUIDs. Every identity has a department. Some humans have a second membership. Departments inherit a common staff role from their parent group and grant their own client read role. Editor roles include read access through composites. Machines link to a service client. Human expense duties and authorized human and machine administrators provide normal variation.

`features.extract(projection)` builds the existing NetworkX MultiDiGraph. It accepts only the projection. Labels, metadata and splits never enter the extractor.

| Inputs | Definition |
| --- | --- |
| is_machine, enabled | Binary identity type and snapshot enabled flag |
| effective_role_count, direct_role_count, inherited_role_count | Cardinalities of the union and each distinct assignment set. A role can contribute to both provenance counts. |
| privileged_role_count | Distinct effective roles matching the exact client-qualified Task 014 catalog. Approvals, rule findings and severities are excluded. |
| group_membership_count | Number of direct group memberships |
| accessible_client_count | Distinct clients owning effective roles. Service-account associations and realm roles alone do not count. This proxy cannot establish successful access or usage. |
| in_degree, out_degree, degree | Directed multigraph edge counts, including parallel direct and inherited edges |
| peer_role_count_z, peer_client_count_z | Subject count minus peer mean divided by the larger of one and the peer population standard deviation |
| peer_role_rarity | Average fraction of peers lacking each effective role held by the subject, in [0, 1] |

Peers share a single organization, identity type and exact set of direct groups. Each calculation leaves the subject out. A singleton cohort falls back to other identities of the same type in that organization. Missing peers produce zeros. Role rarity is zero for a roleless identity. Peer values are rounded to six decimal places.

## Ground truth and split design

An intervention is applied only after the baseline is generated. The binary label is one exactly when an intervention adds direct assignments. The scenario metadata records those assignments separately. Authorized administrators remain normal and are excluded from intervention selection. Task 014's rule outputs never determine the target.

| Scenario | Controlled change | Default count |
| --- | --- | ---: |
| normal | Baseline unchanged, including 40 authorized humans and 14 authorized machines with administrative roles | 1,840 |
| machine_admin | Grant a machine one management privilege | 43 |
| excess_privilege | Grant manage-users, manage-clients and manage-realm | 28 |
| unusual_combination | Complete the expenses submit and approve pair | 52 |
| peer_outlier | Grant editor access outside the assigned departments | 37 |

Family assignment happens before graph generation. Each holdout receives the nearest whole number of families to 15% of the total. Training gets the remainder. Both variants of every base remain together. No organization or base scenario crosses partitions. Intervention categories intentionally recur across partitions. A zero-rate control is generated only in memory during tests.

| Default split | Families | Organizations | Normal | Injected | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| Train | 14 | 28 | 1,288 | 112 | 1,400 |
| Validation | 3 | 6 | 276 | 24 | 300 |
| Test | 3 | 6 | 276 | 24 | 300 |

## Research limitations

- The default 8% intervention rate and role structures are design choices. They offer no estimate of enterprise incident prevalence. Disabled accounts may retain assignments. No usage, login events or activity labels are synthesized.
- The graph describes static entitlements. Different role sets can have identical counts. An unusual combination can be difficult to detect with aggregate features alone. Conversely, injected administrative grants can make some cases unusually easy. Matching feature vectors can recur across independent organizations.
- All current identity edges point outward. In-degree is constant zero and total degree equals out-degree. Retain these requested diagnostics in the export and evaluate redundant columns using training data only.
- Peer statistics assume a complete organizational snapshot at inference. No global standardization is applied. Future models must fit preprocessing on training organizations alone, select thresholds on validation data and reserve test organizations for final evaluation. Never use whole-dataset summaries to fit a transform.
- Shared generator mechanics limit generalization. Report performance by scenario and organization, including false positives among legitimate administrators. No model accuracy claims are supported by this export.

## Offline tests

~~~powershell
# From backend/
& $py -B -m pytest -p no:cacheprovider --capture=sys -q tests/test_ml_features.py
& $py -B -m pytest -p no:cacheprovider --capture=sys -q
Set-Location ..
python -B -m unittest discover -s scripts -p 'test_*.py'
~~~

Tests cover deterministic exports, graph evidence, peer normalization, input ranges, feature-only columns, assignment and sidecar alignment, split isolation, class distributions and counterfactual baseline comparisons.
