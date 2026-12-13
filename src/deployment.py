"""Portable robot profiles shared by collection, data readers and model delivery."""

from pathlib import Path
import tomllib

CONFIG = Path(__file__).resolve().parents[1] / "config"


def read_config(path):
    with Path(path).open("rb") as stream:
        return tomllib.load(stream)


def load_profile(path):
    spec = read_config(path)
    for key in ("id", "model", "hand", "side", "controller", "mode", "asset"):
        if not isinstance(spec[key], str) or not spec[key].strip():
            raise ValueError(f"missing deployment field {key}")
    asset = Path(spec["asset"])
    if asset.is_absolute() or ".." in asset.parts:
        raise ValueError("profile asset must be relative to the repository root")
    if spec["status"] not in ("reference", "candidate", "validated"):
        raise ValueError("unknown profile status")
    if spec["side"] not in ("single", "left", "right"):
        raise ValueError("unknown working side")
    if (type(spec["hz"]) is not int or type(spec["prefix"]) is not int
            or not 0 < spec["hz"] or not 1 <= spec["prefix"] <= 50):
        raise ValueError("invalid profile timing")
    if not spec["views"].get("main") or set(spec["views"]) - {"main", "wrist"}:
        raise ValueError("expected main and optional working wrist")
    if spec["mode"] == "sonic_dex3":
        if spec["packet"] != ["motion_token:64", "left_hand_joints:7", "right_hand_joints:7"]:
            raise ValueError("invalid SONIC packet layout")
    elif spec["mode"] == "native_joint_commands":
        names = spec["positions"]
        if not 1 <= len(names) <= 80 or len(set(names)) != len(names) or set(spec["linear"]) - set(names):
            raise ValueError("invalid native position layout")
    else:
        raise ValueError("unknown action mode")
    return spec


def check_profile(job):
    spec = job.profile
    if not spec:
        return
    if spec["model"] != job.robot.model or spec["hz"] * job.step_ticks != job.physics_hz:
        raise ValueError("job model or control rate differs from profile")
    if not spec["views"].keys() <= job.cameras.keys():
        raise ValueError("missing deployment camera")
    if spec["mode"] == "native_joint_commands":
        channels = job.robot.channels
        if (tuple(spec["positions"]) != channels["position"] or channels["velocity"] or channels["effort"]):
            raise ValueError("native command order differs from profile")


def check_action(spec, mode, width):
    if not 1 <= width <= 80:
        raise ValueError("action width outside shared [1, 80] layout")
    if spec:
        expected = 78 if spec["mode"] == "sonic_dex3" else len(spec["positions"])
        if mode != spec["mode"] or width != expected:
            raise ValueError(f"expected {spec['mode']} with {expected} channels")


def image_slots(spec):
    slots = {"main": "base_0_rgb"}
    if "wrist" in spec["views"]:
        side = "left" if spec["side"] == "left" else "right"
        slots["wrist"] = f"{side}_wrist_0_rgb"
    return slots
