"""Inspect, collect or replay a standalone Isaac OPEN job."""

import argparse
from copy import deepcopy
from contextlib import ExitStack
from fractions import Fraction
import importlib
import json
from pathlib import Path
import subprocess

import numpy as np

from src.dataset import check_splits
from src.deployment import check_action, read_config
from src.isaac_robot import OpenJob
from src.policy import load_package
from src.isaac_worker import DEFAULT_SOCKET, WorkerClient
from src.trajectory import ControlSample, PolicyObservation, ffmpeg, load_commands


class Video:
    def __init__(self, path, image, fps):
        height, width, channels = image.shape
        if channels != 3:
            raise ValueError("RGB video expects three channels")
        self.shape = image.shape
        self.process = subprocess.Popen(
            [ffmpeg(), "-nostdin", "-loglevel", "error", "-f", "rawvideo",
             "-pix_fmt", "rgb24", "-s", f"{width}x{height}", "-r", str(fps),
             "-i", "pipe:0", "-an", "-c:v", "libx264", "-preset", "fast",
             "-pix_fmt", "yuv420p", str(path)], stdin=subprocess.PIPE)

    def write(self, image):
        if image.shape != self.shape or image.dtype != np.uint8:
            raise ValueError("camera RGB shape or dtype changed")
        self.process.stdin.write(np.ascontiguousarray(image).tobytes())

    def close(self):
        try:
            self.process.stdin.close()
        finally:
            status = self.process.wait()
        if status:
            raise RuntimeError(f"ffmpeg failed with status {status}")


def collect(client, job, args, *, attempt=None, factory=None):
    ffmpeg()
    channels = job.robot.channels
    callback = None
    if args.commands:
        recorded = load_commands(args.commands, job)
        steps = len(next(iter(recorded.values())))
        source = "replay"
        stop_reason = "commands_exhausted"
    else:
        callback_name = args.policy or args.controller
        module, name = callback_name.split(":", 1)
        callback = getattr(importlib.import_module(module), name)
        if factory is not None:
            callback = callback(**factory)
        if not callable(callback) or args.steps is None or args.steps <= 0:
            raise ValueError("a teacher or policy callback requires a positive --steps")
        steps = args.steps
        source = "policy" if args.policy else "controller"
        stop_reason = "step_limit"
    output = args.output
    output.mkdir(parents=True, exist_ok=False)
    (output / "job.json").write_text(json.dumps(job.recorded(), indent=2) + "\n")
    if attempt is not None:
        (output / "attempt.json").write_text(json.dumps(attempt, indent=2) + "\n")
    meta, arrays = client.reset(job)
    commands = {name: [] for name, joints in channels.items() if joints}
    policy_actions = []
    action_mode = None
    states = {}
    frames = []
    with ExitStack() as stack:
        videos = {}
        for name, image in arrays.items():
            if name.startswith("rgb."):
                video = Video(output / f"{name}.mp4", image, Fraction(job.physics_hz, job.step_ticks))
                stack.callback(video.close)
                videos[name] = video
        for step in range(steps + 1):
            frames.append(meta)
            for name, array in arrays.items():
                if name in videos:
                    videos[name].write(array)
                elif name.startswith("depth."):
                    directory = output / name
                    directory.mkdir(exist_ok=True)
                    np.save(directory / f"{step:06d}.npy", array, allow_pickle=False)
                else:
                    states.setdefault(name, []).append(array)
            if step == steps:
                break
            if source == "replay":
                action = {name: data[step] for name, data in recorded.items()}
            elif source == "policy":
                action = callback(PolicyObservation.from_frame(job, meta, arrays))
            else:
                action = callback(job, meta, arrays)
            if action is None:
                stop_reason = "callback_stop"
                break
            if isinstance(action, ControlSample):
                values = np.asarray(action.policy_action, dtype=np.float32)
                if not action.action_mode.strip() or values.ndim != 1 or not values.size or not np.isfinite(values).all():
                    raise ValueError("invalid policy action")
                if step != len(policy_actions) or (policy_actions and
                        (action.action_mode != action_mode or values.shape != policy_actions[0].shape)):
                    raise ValueError("policy action layout changed within the episode")
                action_mode = action.action_mode
                policy_actions.append(values.copy())
                action = action.commands
            elif policy_actions:
                raise ValueError("missing policy action within the episode")
            if source != "replay" and job.profile:
                if policy_actions:
                    check_action(job.profile, action_mode, len(policy_actions[-1]))
                elif job.profile["mode"] != "native_joint_commands":
                    raise ValueError("this profile needs a ControlSample with policy actions")
            expected = {name: np.asarray(array, dtype=np.float64) for name, array in action.items()}
            meta, arrays = client.step(expected)
            for name in commands:
                commands[name].append(expected[name].copy())
    steps = len(frames) - 1
    if not steps:
        raise RuntimeError("controller ended before submitting a command")
    np.savez_compressed(output / "commands.npz", physics_hz=job.physics_hz, step_ticks=job.step_ticks,
        **{f"{key}_joints": np.asarray(channels[key]) for key in commands},
        **{key: np.stack(value) for key, value in commands.items()})
    np.savez_compressed(output / "state.npz", **{key: np.stack(value) for key, value in states.items()})
    if policy_actions:
        np.savez_compressed(output / "policy_actions.npz", actions=np.stack(policy_actions), mode=action_mode)
    (output / "frames.jsonl").write_text("".join(json.dumps(frame) + "\n" for frame in frames))
    result = {"task": job.task, "robot": job.robot.model, "steps": steps,
              "door_open": meta["door_open"], "door_rad": meta["door_rad"], "success": meta["success"],
              "source": source, "stop_reason": stop_reason}
    if callback is not None:
        result["callback"] = callback_name
    pending = output / "result.json.tmp"
    pending.write_text(json.dumps(result, indent=2) + "\n")
    pending.replace(output / "result.json")
    print(json.dumps(result))


def run_batch(client, args):
    """Each factory creates fresh per-attempt controller state on one connection."""
    rows = read_config(args.plan)["jobs"]
    check_splits(rows)
    if not rows or args.steps <= 0 or not 0 <= args.index < args.shards:
        raise ValueError("empty plan or invalid zero-based shard index")
    package = load_package(args.package) if args.package else None
    if bool(package) != bool(args.policy):
        raise ValueError("--policy requires --package, teachers do not use a policy package")
    for row in rows[args.index::args.shards]:
        if {"deployment_id", "status"} & row.keys():
            raise ValueError("deployment provenance comes from the policy package")
        job = OpenJob.load(args.plan.parent / row["job"])
        if not job.profile or job.profile["status"] == "reference":
            raise ValueError("batch jobs need a physical deployment profile")
        factory = {"seed": row["seed"], "profile": deepcopy(job.profile)}
        attempt = dict(row, step_limit=args.steps)
        if package:
            if package["profiles"].get(job.profile["id"]) != job.profile:
                raise ValueError("job and package use different profiles")
            factory["package"] = args.package
            attempt.update(deployment_id=package["deployment_id"], status=package["status"])
        output = args.output / row["attempt_id"]
        if output.exists() and args.resume:
            previous = json.loads((output / "attempt.json").read_text())
            result = output / "result.json"
            recorded_job = json.loads((output / "job.json").read_text())
            if (previous == attempt and recorded_job == json.loads(json.dumps(job.recorded())) and result.is_file()
                    and json.loads(result.read_text()).get("callback") == (args.policy or args.controller)):
                continue
            raise ValueError(f"{output}: changed or incomplete attempt, use a new attempt_id")
        run = argparse.Namespace(**{**vars(args), "output": output, "commands": None})
        collect(client, job, run, attempt=attempt, factory=factory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--socket", type=Path, default=DEFAULT_SOCKET, help="default: outputs/isaac-open.sock")
    parser.add_argument("--job", type=Path)
    subcommands = parser.add_subparsers(dest="mode", required=True)
    subcommands.add_parser("inspect", help="reset the scene and print measured joint and door feedback")
    recording = subcommands.add_parser("collect", help="record a rollout from a controller or native replay")
    source = recording.add_mutually_exclusive_group(required=True)
    source.add_argument("--commands", type=Path, help="replay commands.npz at the declared native control rate")
    source.add_argument("--controller", help="teacher module:function(job, metadata, arrays)")
    source.add_argument("--policy", help="deployment module:function(observation) using only PolicyObservation")
    recording.add_argument("--steps", type=int, help="number of command steps for a controller callback")
    recording.add_argument("--output", type=Path, required=True)
    replay = subcommands.add_parser("replay", help="run a recorded episode again through Isaac")
    replay.add_argument("episode", type=Path)
    replay.add_argument("--output", type=Path, required=True)
    batch = subcommands.add_parser("batch", help="run a TOML plan on one worker connection")
    batch.add_argument("plan", type=Path)
    batch.add_argument("--steps", type=int, required=True)
    batch.add_argument("--output", type=Path, required=True)
    batch.add_argument("--shards", type=int, default=1)
    batch.add_argument("--index", type=int, default=0)
    batch.add_argument("--resume", action="store_true")
    factories = batch.add_mutually_exclusive_group(required=True)
    factories.add_argument("--controller", help="module:factory(seed, profile)")
    factories.add_argument("--policy", help="module:factory(seed, profile, package)")
    batch.add_argument("--package", type=Path)
    args = parser.parse_args()
    if args.mode == "batch":
        with WorkerClient(args.socket) as client:
            run_batch(client, args)
        return
    if args.mode == "replay":
        args.job = args.job or args.episode / "job.json"
        args.commands = args.episode / "commands.npz"
    elif args.job is None:
        parser.error("--job is required for inspect and collect")
    job = OpenJob.load(args.job)
    with WorkerClient(args.socket) as client:
        if args.mode == "inspect":
            meta, arrays = client.reset(job)
            print(json.dumps({**meta, "observation_shapes": {key: val.shape for key, val in arrays.items()}}, indent=2))
        else:
            collect(client, job, args)


if __name__ == "__main__":
    main()
