"""Closed-loop OPEN results. Only autonomous, observed outcomes are labels."""
from collections import Counter, defaultdict
import json
import math

from .artifacts import identifier
from .deployment import CONFIG, read_config
from .trajectory import Episode

PROTOCOL = read_config(CONFIG / "bridge.toml")


def outcome(directory):
    """Read measured poses and terminal state. Never infer success from the command."""
    attempt = json.loads((directory / "attempt.json").read_text())
    if "deployment_id" not in attempt:
        raise ValueError(f"{directory}: missing autonomous deployment")
    episode = Episode(directory)
    if episode.result["source"] != "policy":
        raise ValueError("teacher and replay results are not autonomous outcomes")
    episode.check_media()
    row = {k: attempt[k] for k in ("attempt_id", "job_id", "target", "deployment_id",
                                  "status", "seed", "split", "door_family", "house", "layout")}
    row.update(task=episode.job.task, robot=episode.job.robot.model, profile=episode.job.profile["id"],
               outcome="success" if episode.result["success"] else "failure",
               door_open=episode.result["door_open"], duration_s=episode.frames[-1]["timestamp"],
               reason=episode.result["stop_reason"], endpoint_frame=episode.steps,
               joint_names=episode.joint_names)
    for key, index in (("q_arr", 0), ("q_after", -1)):
        row[key] = {"root": episode.state["root_pose"][index].tolist(),
                    "joints": episode.state["joint_position"][index].tolist()}
    for key in ("scene_group", "q_goal", "history", "candidate_id"):
        if key in attempt:
            row[key] = attempt[key]
    return row


def validate(rows, *, bridge=False):
    if not rows:
        raise ValueError("no attempts")
    attempts, groups, splits = set(), {}, {}
    for row in rows:
        key = identifier(row["attempt_id"])
        if key in attempts:
            raise ValueError(f"duplicate attempt: {key}")
        attempts.add(key)
        if row["task"] not in PROTOCOL["tasks"] or row["outcome"] not in PROTOCOL["outcomes"]:
            raise ValueError("unknown task or outcome")
        for field in ("deployment_id", "robot", "target", "profile"):
            identifier(row[field])
        if not bridge:
            continue
        if row["status"] != "frozen":
            raise ValueError("bridge requires a frozen deployment")
        if not row["q_goal"] or not row["history"] or not row["candidate_id"]:
            raise ValueError("missing candidate or pre-selection history reference")
        if row["split"] not in ("train", "validation", "test"):
            raise ValueError("unknown split")
        for field in ("scene_group", "door_family", "house", "layout"):
            group = (field, identifier(row[field]))
            if splits.setdefault(group, row["split"]) != row["split"]:
                raise ValueError(f"split leakage: {group}")
        group = tuple(row[k] for k in PROTOCOL["group_by"])
        evidence = (row["history"], row["house"], row["layout"], row["door_family"], row["profile"])
        if groups.setdefault(group, evidence) != evidence:
            raise ValueError(f"inconsistent same-door group: {group}")
        if row["outcome"] in ("success", "failure"):
            if not row["q_arr"] or not row["q_after"] or not math.isfinite(row["duration_s"]):
                raise ValueError("missing measured endpoints")
            if row["outcome"] == "success" and row["door_open"] is not True:
                raise ValueError("success for a closed door")
    if bridge and len({r["deployment_id"] for r in rows}) != 1:
        raise ValueError("mixed frozen deployments")


def summarize(rows):
    validate(rows)
    counts = defaultdict(Counter)
    for row in rows:
        counts[(row["deployment_id"], row["profile"], row["task"])][row["outcome"]] += 1
    for (deployment, profile, task), counter in sorted(counts.items()):
        valid = counter["success"] + counter["failure"]
        yield dict(deployment_id=deployment, profile=profile, task=task, valid=valid,
                   success_rate=counter["success"] / valid if valid else None,
                   **{key: counter[key] for key in PROTOCOL["outcomes"]})
