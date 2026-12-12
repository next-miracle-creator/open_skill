"""Shared deployment package and mode-specific numeric transformations.

The training backend provides inference-ready parameters and a tokenizer.
No framework or simulator is imported to inspect a package.
"""
import json
import shutil

import numpy as np

from .artifacts import digest, identifier, release, verify
from .deployment import CONFIG, image_slots, load_profile, read_config


def bounds(stats, field, width):
    low, high = (np.asarray(stats[field][k], dtype=np.float32) for k in ("q01", "q99"))
    if (low.shape != (width,) or high.shape != (width,) or not np.isfinite([low, high]).all()
            or np.any(low > high)):
        raise ValueError(f"invalid {field} normalization")
    return low, high


def encode(observation, profile, stats):
    """Deployment-visible fields only, before image resizing and tokenization."""
    names = stats["state_joints"]
    state = observation.joint_position[[observation.joint_names.index(j) for j in names]]
    low, high = bounds(stats, "state", len(names))
    state = np.clip(2 * (state - low) / (high - low + 1e-6) - 1, -1, 1).astype(np.float32)
    rgb = {slot: observation.rgb[key] for key, slot in image_slots(profile).items()}
    slots = ("base_0_rgb", "left_wrist_0_rgb", "right_wrist_0_rgb")
    return {"state": state, "images": rgb, "image_masks": {s: s in rgb for s in slots},
            "prompt": f"{observation.instruction} {profile['id']} {profile['side']} {profile['hz']} Hz."}


def encode_actions(chunk, valid, stats):
    """Normalize only real action coordinates, keeping the padding exactly zero."""
    width = len(stats["action"]["q01"])
    low, high = bounds(stats, "action", width)
    if (chunk.shape != (50, 80) or valid.shape != chunk.shape or valid.dtype != np.bool_
            or not 1 <= width <= 80 or valid[:, width:].any()
            or not np.all(valid[:, :width] == valid[:, :1])):
        raise ValueError("action mask and normalization disagree")
    out = np.zeros_like(chunk, dtype=np.float32)
    active = valid[:, 0]
    out[active, :width] = 2 * (chunk[active, :width] - low) / (high - low + 1e-6) - 1
    return out


def decode_prefix(chunk, profile, stats):
    """Return unpadded policy commands. SONIC still requires the robot decoder."""
    width = 78 if profile["mode"] == "sonic_dex3" else len(profile["positions"])
    low, high = bounds(stats, "action", width)
    if chunk.shape != (50, 80):
        raise ValueError("expected a 50 x 80 action block")
    active = chunk[:profile["prefix"], :width]
    if not np.isfinite(active).all():
        raise ValueError("nonfinite policy output")
    return (active + 1) * 0.5 * (high - low + 1e-6) + low


def export(source, output, profiles):
    """Copy one prepared parameters tree and bind its versioned preprocessing."""
    if source.resolve() in output.resolve().parents:
        raise ValueError("package destination must be outside its source")
    specs = [load_profile(path) for path in profiles]
    if not specs or len({s["id"] for s in specs}) != len(specs):
        raise ValueError("expected distinct profiles")
    meta = json.loads((source / "training.json").read_text())
    protocol = read_config(CONFIG / "pi05.toml")
    if (not meta["code_revision"] or not meta["datasets"] or meta["action_dim"] != protocol["action_dim"]
            or meta["action_horizon"] != protocol["action_horizon"]):
        raise ValueError("incompatible training provenance")
    if not any(f.is_file() and f.stat().st_size for f in (source / "params").rglob("*")):
        raise ValueError("missing prepared inference parameters")
    if not (source / "tokenizer.model").stat().st_size:
        raise ValueError("empty tokenizer")
    manifest = {"format": 1, "policy": protocol, "profiles": {}, "status": "candidate"}
    with release(output) as stage:
        (stage / "stats").mkdir()
        for profile in specs:
            name = identifier(profile["id"])
            if profile["status"] == "reference":
                raise ValueError(f"{name}: reference-only profile")
            file = source / "stats" / f"{name}.json"
            stats = json.loads(file.read_text())
            joints = stats["state_joints"]
            if not joints or len(set(joints)) != len(joints):
                raise ValueError("expected unique state joints")
            bounds(stats, "state", len(joints))
            width = 78 if profile["mode"] == "sonic_dex3" else len(profile["positions"])
            bounds(stats, "action", width)
            shutil.copyfile(file, stage / "stats" / file.name)
            manifest["profiles"][name] = profile
        shutil.copytree(source / "params", stage / "params")
        for name in ("tokenizer.model", "training.json"):
            shutil.copyfile(source / name, stage / name)
        (stage / "deployment.json").write_text(json.dumps(manifest, indent=2) + "\n")


def freeze(candidate, output, acceptance):
    """Promote exactly the evaluated files. Do not re-export from a mutable training run."""
    manifest = load_package(candidate)
    if manifest["status"] != "candidate":
        raise ValueError("expected a candidate")
    specs = manifest["profiles"].values()
    if candidate.resolve() in output.resolve().parents:
        raise ValueError("destination inside candidate")
    with release(output) as stage:
        shutil.copytree(candidate, stage, dirs_exist_ok=True)
        if load_package(stage)["deployment_id"] != manifest.pop("deployment_id"):
            raise ValueError("candidate changed while copying")
        if any(s["status"] != "validated" for s in specs):
            raise ValueError("freezing requires validated profiles")
        evidence = json.loads(acceptance.read_text())
        if evidence["candidate_id"] != digest(stage / "SHA256SUMS"):
            raise ValueError("acceptance refers to another candidate")
        for profile in specs:
            for task in ("OpenCabinet", "OpenFridge"):
                result = evidence[profile["id"]][task]
                if (type(result["success"]) is not int or type(result["valid"]) is not int
                    or not 0 < result["success"] <= result["valid"] or not result["report"]):
                    raise ValueError("missing positive closed-loop evidence")
        manifest["status"] = "frozen"
        (stage / "acceptance.json").write_text(json.dumps(evidence, indent=2) + "\n")
        (stage / "deployment.json").write_text(json.dumps(manifest, indent=2) + "\n")


def load_package(path):
    spec = verify(path, "deployment.json")
    if spec["format"] != 1 or spec["status"] not in ("candidate", "frozen"):
        raise ValueError("unsupported deployment package")
    return {**spec, "deployment_id": digest(path / "SHA256SUMS")}
