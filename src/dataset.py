"""Shared episode grouping and SDK-independent observation/action windows."""

import json
import numpy as np

from .actions import native_chunk
from .artifacts import identifier
from .deployment import check_action
from .trajectory import PolicyObservation

GROUPS = ("parent_id", "door_family", "house", "layout")


def check_splits(rows):
    """A retry, augmentation or different robot must not bypass a global holdout."""
    seen = {}
    attempts = set()
    for row in rows:
        split = row["split"]
        if split not in ("train", "validation", "test"):
            raise ValueError(f"unknown split: {split}")
        attempt = identifier(row["attempt_id"])
        if attempt in attempts:
            raise ValueError(f"duplicate attempt: {attempt}")
        attempts.add(attempt)
        identifier(row["target"])
        if type(row["seed"]) is not int:
            raise ValueError("seed must be an integer")
        for field in ("job_id", *GROUPS):
            key = field, identifier(row[field])
            if seen.setdefault(key, split) != split:
                raise ValueError(f"split leakage: {key}")


def check_records(records):
    if not records:
        raise ValueError("no episodes")
    if len({identifier(r["episode"]) for r in records}) != len(records):
        raise ValueError("duplicate episode")
    if any("attempt_id" in r for r in records):
        check_splits(records)
    profiles = {}
    for row in records:
        spec = row.get("profile")
        if spec and profiles.setdefault(spec["id"], spec) != spec:
            raise ValueError(f"conflicting definitions for {spec['id']}")
        check_action(row.get("profile"), row["action_mode"], row["action_width"])


class TrainingEpisode:
    """Read one small numeric episode. Decode RGB by index only when needed."""

    def __init__(self, root, record):
        self.record = record
        self.path = root / identifier(record["episode"])
        with np.load(self.path / "steps.npz", allow_pickle=False) as data:
            self.data = dict(data)
        n = record["steps"]
        joints = len(record["state_joints"])
        shapes = {"action": (n, record["action_width"]), "frame_index": (n,),
                  "timestamp": (n,), "root_orientation_wxyz": (n, 4),
                  "joint_position": (n, joints), "joint_velocity": (n, joints)}
        for name, shape in shapes.items():
            if self.data[name].shape != shape or not np.isfinite(self.data[name]).all():
                raise ValueError(f"{self.path}: invalid {name}")
        if (not n or not np.array_equal(self.data["frame_index"], np.arange(n))
                or not np.allclose(self.data["timestamp"], np.arange(n) / record["fps"], rtol=0, atol=1e-8)):
            raise ValueError(f"{self.path}: mismatched observation and control clock")
        check_action(record.get("profile"), record["action_mode"], record["action_width"])

    def window(self, start, decode):
        """decode(path, frame_index) returns one uint8 RGB image."""
        if not 0 <= start < self.record["steps"]:
            raise IndexError(start)
        rgb = {}
        for name, camera in self.record["cameras"].items():
            image = decode(self.path / identifier(camera["file"]), start)
            w, h = camera["size"]
            if image.shape != (h, w, 3) or image.dtype != np.uint8:
                raise ValueError(f"invalid decoded image: {name}")
            rgb[name] = image
        obs = PolicyObservation(self.record["instruction"], float(self.data["timestamp"][start]),
                                rgb, tuple(self.record["state_joints"]),
                                self.data["joint_position"][start].copy(),
                                self.data["joint_velocity"][start].copy(),
                                self.data["root_orientation_wxyz"][start].copy())
        return obs, *native_chunk(self.data["action"][start:start + 50])


def read_shards(roots):
    """Call after checksum verification. Scan split assignments before filtering."""
    items = []
    for root in roots:
        dataset = json.loads((root / "dataset.json").read_text())
        if dataset["format"] not in (1, 2):
            raise ValueError("unsupported demonstration format")
        if dataset["format"] == 2:
            check_splits(dataset["episodes"])
        elif len(roots) > 1:
            raise ValueError("cross-shard checks require reviewed format 2 snapshots")
        items.extend((root, row) for row in dataset["episodes"])
    check_records([r for _, r in items])
    return items
