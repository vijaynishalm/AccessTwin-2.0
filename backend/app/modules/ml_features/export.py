"""Generate and export the synthetic benchmark. No training or live ingestion."""
import argparse
from collections import Counter
import csv
from dataclasses import asdict
from hashlib import sha256
import io
import json
from pathlib import Path
import platform
from random import Random
import re
from statistics import mean, pstdev

import networkx as nx

from app.modules.risk_analysis.policy import DEFAULT_POLICY
from .features import COLUMNS, extract
from .synthetic import Config, generate, plan

VERSION = "015.1"
DATASETS = Path(__file__).resolve().parents[4] / "datasets"


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def csv_bytes(columns, rows):
    buffer = io.StringIO(newline="")
    writer = csv.DictWriter(buffer, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return buffer.getvalue().encode()


def summarize(rows):
    stats = {}
    for field in COLUMNS:
        values = [features[field] for features, _, _ in rows]
        stats[field] = dict(min=min(values), max=max(values), mean=round(mean(values), 6),
                            population_std=round(pstdev(values), 6))
    positives = sum(truth["label"] for _, truth, _ in rows)
    return dict(records=len(rows), normal=len(rows) - positives, anomalous=positives,
                organizations=len({scope["organization_id"] for _, _, scope in rows}),
                base_scenarios=len({scope["base_scenario_id"] for _, _, scope in rows}),
                scenarios=Counter(truth["scenario"] for _, truth, _ in rows), features=stats)


def artifacts(config):
    records = []
    for tenant in plan(config):
        graph, truth = generate(tenant, config.anomaly_rate)
        features = extract(graph)
        if features.keys() != truth.keys():
            raise ValueError("Projection and scenario identities differ")
        for identity, row in features.items():
            scope = dict(organization_id=str(graph.snapshot.organization_id),
                         base_scenario_id=tenant.family, split=tenant.split)
            records.append((row, dict(identity_id=identity, **truth[identity]), scope))
    Random(f"{config.seed}:rows").shuffle(records)
    stats = {"all": summarize(records)}
    for split in ("train", "validation", "test"):
        stats[split] = summarize([r for r in records if r[2]["split"] == split])

    schema = {
        "version": VERSION,
        "alignment": "Zero-based row_index counts feature data rows, excluding the CSV header.",
        "model_inputs": [{"name": name, "type": kind, "description": description}
                         for name, (kind, description) in COLUMNS.items()],
        "metadata_only": {
            "splits.csv": ["row_index", "organization_id", "base_scenario_id", "split"],
            "scenarios.jsonl": ["row_index", "identity_id", "label", "scenario",
                                "injected_direct_roles", "legitimate_admin_roles"],
        },
        "labels": {"0": "normal baseline", "1": "synthetic intervention"},
    }
    files = {
        "features.csv": csv_bytes(list(COLUMNS), (r[0] for r in records)),
        "schema.json": json_bytes(schema),
        "splits.csv": csv_bytes(schema["metadata_only"]["splits.csv"],
                                (dict(row_index=i, **r[2]) for i, r in enumerate(records))),
        "scenarios.jsonl": "".join(json.dumps(dict(row_index=i, **r[1]), sort_keys=True) + "\n"
                                   for i, r in enumerate(records)).encode(),
        "statistics.json": json_bytes(stats),
    }
    manifest = dict(generator_version=VERSION, config=asdict(config),
                    python=platform.python_version(), networkx=nx.__version__,
                    privileged_catalog_version=DEFAULT_POLICY.version,
                    source="synthetic", split_unit="base_scenario_id",
                    records_by_split={k: v["records"] for k, v in stats.items() if k != "all"},
                    sha256={name: sha256(content).hexdigest() for name, content in files.items()})
    files["manifest.json"] = json_bytes(manifest)
    return files


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--records", type=int, default=Config.records)
    parser.add_argument("--seed", type=int, default=Config.seed)
    parser.add_argument("--families", type=int, default=Config.families)
    parser.add_argument("--anomaly-rate", type=float, default=Config.anomaly_rate)
    parser.add_argument("--output-name", default="task015")
    args = parser.parse_args()
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", args.output_name):
        parser.error("Choose a simple directory name under datasets")
    if DATASETS.is_symlink() or DATASETS.is_junction():
        parser.error("Expected a local datasets directory")
    output = DATASETS / args.output_name
    if output.exists() or output.is_symlink():
        parser.error("Output exists. Choose a fresh --output-name")
    try:
        config = Config(args.seed, args.records, args.families, args.anomaly_rate)
    except ValueError as error:
        parser.error(str(error))
    files = artifacts(config)
    output.mkdir()
    for name, content in files.items():
        with (output / name).open("xb") as stream:
            stream.write(content)
    for split, summary in json.loads(files["statistics.json"]).items():
        print(split, {k: v for k, v in summary.items() if k != "features"})
    print(f"Exported {len(files)} files under datasets/{args.output_name}")


if __name__ == "__main__":
    main()
