"""Validate the Task 015 export and isolate held-out examples."""
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from hashlib import sha256
import io
from itertools import combinations
import json
import math
import re
from statistics import mean, pstdev

from app.modules.ml_features.export import DATASETS, VERSION, artifacts
from app.modules.ml_features.features import COLUMNS
from app.modules.ml_features.synthetic import Config

FIELDS = tuple(COLUMNS)
FILES = ("features.csv", "scenarios.jsonl", "schema.json", "splits.csv", "statistics.json")
SPLITS = ("train", "validation", "test")


@dataclass(frozen=True)
class Row:
    index: int
    split: str
    values: tuple[float, ...]
    label: int
    scenario: str
    administrator: bool


def numeric(fields):
    if len(fields) != len(FIELDS):
        raise ValueError("Invalid feature width")
    values = []
    for field, value in zip(FIELDS, fields):
        kind = COLUMNS[field][0]
        if not re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?" if kind == "float" else r"[0-9]+", value):
            raise ValueError(f"Invalid numeric value for {field}")
        x = float(value)
        if not math.isfinite(x) or (kind == "binary" and x not in (0, 1)):
            raise ValueError(f"Out of range: {field}")
        values.append(x)
    v = dict(zip(FIELDS, values))
    direct, inherited = v["direct_role_count"], v["inherited_role_count"]
    effective = v["effective_role_count"]
    if (not max(direct, inherited) <= effective <= direct + inherited
            or max(v["privileged_role_count"], v["accessible_client_count"]) > effective
            or v["degree"] != v["in_degree"] + v["out_degree"]
            or not 0 <= v["peer_role_rarity"] <= 1):
        raise ValueError("Inconsistent feature counts")
    return tuple(values)


@dataclass
class Dataset:
    checksum: str
    manifest: dict
    features: list
    targets: list
    splits: list

    def partition(self, split):
        if split not in SPLITS:
            raise ValueError("Unknown partition")
        rows = []
        for i, assignment in enumerate(self.splits):
            if assignment["split"] != split:
                continue
            target = json.loads(self.targets[i])
            if type(target["row_index"]) is not int or target["row_index"] != i:
                raise ValueError("Misaligned scenario")
            rows.append(Row(i, split, numeric(self.features[i]), target["label"],
                            target["scenario"], bool(target["legitimate_admin_roles"])))
        return rows


def validate(files):
    manifest = json.loads(files["manifest.json"])
    hashes = {name: sha256(files[name]).hexdigest() for name in FILES}
    if hashes != manifest["sha256"]:
        raise ValueError("Dataset checksum mismatch")
    if (manifest["generator_version"] != VERSION or manifest["source"] != "synthetic"
            or manifest["split_unit"] != "base_scenario_id"):
        raise ValueError("Unsupported dataset")
    schema = json.loads(files["schema.json"])
    expected = [dict(name=k, type=t, description=d) for k, (t, d) in COLUMNS.items()]
    if schema["version"] != VERSION or schema["model_inputs"] != expected:
        raise ValueError("Unexpected feature schema")
    reader = csv.reader(io.StringIO(files["features.csv"].decode()), strict=True)
    if tuple(next(reader, ())) != FIELDS:
        raise ValueError("Feature header mismatch")
    features = list(reader)
    targets = files["scenarios.jsonl"].splitlines()
    splits = list(csv.DictReader(io.StringIO(files["splits.csv"].decode()), strict=True))
    config = Config(**manifest["config"])
    if not len(features) == len(targets) == len(splits) == config.records:
        raise ValueError("Record count mismatch")
    organizations, families = {}, {}
    for i, assignment in enumerate(splits):
        org, base, split = (assignment[k] for k in ("organization_id", "base_scenario_id", "split"))
        if (assignment["row_index"] != str(i) or split not in SPLITS
                or organizations.setdefault(org, (base, split)) != (base, split)
                or families.setdefault(base, split) != split):
            raise ValueError("Misaligned or overlapping split assignments")
    counts = Counter(s["split"] for s in splits)
    if counts != manifest["records_by_split"] or set(counts) != set(SPLITS):
        raise ValueError("Bad partition counts")
    # Task 015 deliberately omits IDs from X. Row counts alone cannot detect a
    # permuted matrix. Replay the seeded generator to verify positional alignment.
    replay = artifacts(config)
    if any(files[name] != replay[name] for name in FILES):
        raise ValueError("Task 015 replay mismatch: verify row alignment and generator version")
    if manifest["privileged_catalog_version"] != json.loads(replay["manifest.json"])["privileged_catalog_version"]:
        raise ValueError("Unexpected policy version")
    return Dataset(sha256(files["manifest.json"]).hexdigest(), manifest, features, targets, splits)


def load():
    folder = DATASETS / "task015"
    return validate({name: (folder / name).read_bytes() for name in (*FILES, "manifest.json")})


@dataclass(frozen=True)
class Scaler:
    selected: tuple[str, ...]
    constants: tuple[str, ...]
    means: tuple[float, ...]
    scales: tuple[float, ...]

    def transform(self, rows):
        return self.transform_values(row.values for row in rows)

    def transform_values(self, values):
        indexes = [FIELDS.index(name) for name in self.selected]
        return [[(row[i] - mu) / sd for i, mu, sd in zip(indexes, self.means, self.scales)]
                for row in values]


def preprocessing(train):
    if not train or any(r.split != "train" or r.label != 0 for r in train):
        raise ValueError("Expected only normal training records")
    selected, constants, means, scales = [], [], [], []
    for name, column in zip(FIELDS, zip(*(r.values for r in train), strict=True), strict=True):
        if min(column) == max(column):
            constants.append(name)
        elif name == "degree" or name == "out_degree":
            # In Task 015 out-degree = direct + inherited + memberships + machine flag.
            continue
        else:
            selected.append(name)
            means.append(mean(column))
            scales.append(pstdev(column))
    if not selected:
        raise ValueError("All features constant")
    return Scaler(tuple(selected), tuple(constants), tuple(means), tuple(scales))


def collisions(rows, fields=FIELDS):
    indexes = [FIELDS.index(field) for field in fields]
    vectors = defaultdict(list)
    for row in rows:
        vectors[tuple(row.values[i] for i in indexes)].append(row)
    present = set(r.split for r in rows)
    shared = Counter()
    conflicts, overlaps = [], []
    conflicting_shared = 0
    for group in vectors.values():
        partitions = sorted({r.split for r in group})
        indices = [r.index for r in group]
        if len(partitions) > 1:
            overlaps.append(indices)
            shared.update(f"{a}/{b}" for a, b in combinations(partitions, 2))
        if len({r.label for r in group}) > 1:
            conflicts.append(indices)
            conflicting_shared += int(len(partitions) > 1)
    return dict(rows=len(rows), unique_vectors=len(vectors), shared_vectors=len(overlaps),
                by_pair={f"{a}/{b}": shared[f"{a}/{b}"] for a, b in combinations(sorted(present), 2)},
                contradictory_vectors=len(conflicts), contradictory_rows=sum(map(len, conflicts)),
                contradictory_shared_vectors=conflicting_shared,
                shared_row_groups=overlaps, contradictory_row_groups=conflicts)
