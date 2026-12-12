"""Validate and convert recorded physical OPEN episodes."""

from dataclasses import dataclass
from functools import cache
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np

from .isaac_robot import OpenJob, pose


@dataclass(frozen=True)
class PolicyObservation:
    """Only deployment observations, with each name tied to the job's camera or joint."""

    instruction: str
    timestamp: float
    rgb: dict[str, np.ndarray]
    joint_names: tuple[str, ...]
    joint_position: np.ndarray
    joint_velocity: np.ndarray
    root_orientation_wxyz: np.ndarray

    @classmethod
    def from_frame(cls, job, metadata, arrays):
        views = job.profile.get("views", job.cameras)
        return cls(
            instruction=job.instruction, timestamp=metadata["timestamp"],
            rgb={name: arrays[f"rgb.{name}"].copy() for name in views},
            joint_names=tuple(metadata["joint_names"]),
            joint_position=arrays["joint_position"].copy(),
            joint_velocity=arrays["joint_velocity"].copy(),
            root_orientation_wxyz=arrays["root_pose"][3:].copy(),
        )


@dataclass(frozen=True)
class ControlSample:
    """Record a policy action together with the native commands actually executed."""

    commands: dict[str, np.ndarray]
    policy_action: np.ndarray
    action_mode: str


def load_commands(path, job):
    channels = job.robot.channels
    with np.load(path, allow_pickle=False) as source:
        commands = {name: np.asarray(source[name], dtype=np.float64) for name, joints in channels.items() if joints}
        for name in commands:
            key = f"{name}_joints"
            if key in source and source[key].tolist() != list(channels[name]):
                raise ValueError(f"replay joint order differs from job: {name}")
        for key in ("physics_hz", "step_ticks"):
            if key in source and source[key].item() != getattr(job, key):
                raise ValueError(f"replay timing differs from job: {key}")
    lengths = set()
    for name, data in commands.items():
        if data.ndim != 2 or data.shape[1] != len(channels[name]) or not np.isfinite(data).all():
            raise ValueError(f"invalid replay array {name}: expected [steps, {len(channels[name])}]")
        lengths.add(len(data))
    if len(lengths) != 1 or not next(iter(lengths)):
        raise ValueError("replay command arrays must share a positive number of steps")
    return commands


def ffmpeg():
    executable = shutil.which("ffmpeg")
    if executable:
        return executable
    try:
        import imageio_ffmpeg
    except ImportError as error:
        raise RuntimeError("install ffmpeg or the media extra in the client environment") from error
    return imageio_ffmpeg.get_ffmpeg_exe()


@cache
def sync_options(executable):
    # Older distro builds only support -vsync. Current builds may remove it.
    help_text = subprocess.check_output(
        [executable, "-hide_banner", "-h", "full"], stderr=subprocess.STDOUT, text=True, errors="replace")
    if "-fps_mode" in help_text:
        return ("-fps_mode", "passthrough")
    if "-vsync" in help_text:
        return ("-vsync", "0")
    raise RuntimeError(f"{executable}: no timestamp passthrough mode")


def check_video(path, size, frames, fps):
    executable = ffmpeg()
    # Frame hashes avoid buffering large decoded images in the client process.
    probe = subprocess.run(
        [executable, "-nostdin", "-v", "error", "-xerror", "-i", str(path),
         "-map", "0:v:0", *sync_options(executable), "-f", "framemd5", "-"],
        check=True, capture_output=True, text=True,
    )
    lines = probe.stdout.splitlines()
    dims = next((line.split(": ", 1)[1] for line in lines if line.startswith("#dimensions ")), None)
    timebase = next((line.split(": ", 1)[1] for line in lines if line.startswith("#tb ")), None)
    if dims is None or timebase is None:
        raise ValueError(f"{path}: no decoded video stream")
    numerator, denominator = map(int, timebase.split("/"))
    pts = [int(line.split(",")[2]) for line in lines if line and not line.startswith("#")]
    if dims != f"{size[0]}x{size[1]}" or len(pts) != frames:
        raise ValueError(f"{path}: unexpected image size or frame count")
    observed_time = (np.asarray(pts) - pts[0]) * numerator / denominator
    if not np.allclose(observed_time, np.arange(frames) / fps, rtol=0, atol=1e-5):
        raise ValueError(f"{path}: frame timestamps do not match executed actions")


@dataclass
class Episode:
    directory: Path

    def __post_init__(self):
        self.result = json.loads((self.directory / "result.json").read_text())
        self.job = OpenJob.load(self.directory / "job.json")
        self.commands = load_commands(self.directory / "commands.npz", self.job)
        self.steps = len(next(iter(self.commands.values())))
        self.frames = [json.loads(line) for line in (self.directory / "frames.jsonl").read_text().splitlines()]
        if len(self.frames) != self.steps + 1 or self.result["steps"] != self.steps:
            raise ValueError("the episode needs one observation per command and one terminal observation")
        self.joint_names = self.frames[0]["joint_names"]
        known = set(self.joint_names)
        required = {name for group in self.job.robot.channels.values() for name in group}
        if len(known) != len(self.joint_names) or not required <= known:
            raise ValueError("joint state names do not cover the command layout")
        self.validate_frames()
        self.state = self.read_state()
        labels = self.directory / "policy_actions.npz"
        self.action_mode = "native_joint_commands"
        self.actions = np.concatenate(list(self.commands.values()), axis=1).astype(np.float32)
        if labels.exists():
            with np.load(labels, allow_pickle=False) as data:
                self.actions = np.asarray(data["actions"], dtype=np.float32)
                self.action_mode = data["mode"].item()
            if not isinstance(self.action_mode, str) or not self.action_mode.strip():
                raise ValueError("policy action layout needs a mode name")
        if self.actions.ndim != 2 or self.actions.shape[0] != self.steps or not self.actions.shape[1]:
            raise ValueError("policy actions do not match the executed step count")
        if not np.isfinite(self.actions).all():
            raise ValueError("nonfinite policy action")

    def validate_frames(self):
        consecutive = 0
        for index, frame in enumerate(self.frames):
            tick = index * self.job.step_ticks
            if frame["tick"] != tick or not np.isclose(frame["timestamp"], tick / self.job.physics_hz,
                                                        rtol=0, atol=1e-8):
                raise ValueError(f"frame {index} has a mismatched simulation clock")
            if frame["joint_names"] != self.joint_names:
                raise ValueError(f"frame {index} changed the joint state layout")
            if frame["channels"] != {key: list(val) for key, val in self.job.robot.channels.items()}:
                raise ValueError(f"frame {index} changed the native command layout")
            angle = frame["door_rad"]
            if not np.isfinite(angle) or frame["door_open"] != self.job.door.is_open(angle):
                raise ValueError(f"frame {index} has inconsistent door feedback")
            consecutive = consecutive + 1 if frame["door_open"] else 0
            if frame["success"] and consecutive < self.job.open_hold_steps:
                raise ValueError(f"frame {index} reports success before stable opening")
        if self.frames[0]["door_open"] or abs(self.frames[0]["door_rad"] - self.job.door.closed_rad) > self.job.door.closed_tolerance_rad:
            raise ValueError("episode did not start at the declared closed door")
        for key in ("door_open", "door_rad", "success"):
            if self.result[key] != self.frames[-1][key]:
                raise ValueError(f"result {key} disagrees with recorded terminal state")
        if self.result["task"] != self.job.task or self.result["robot"] != self.job.robot.model:
            raise ValueError("result task or robot disagrees with the job")

    def read_state(self):
        sizes = {"joint_position": (len(self.joint_names),), "joint_velocity": (len(self.joint_names),),
                 "root_pose": (7,)}
        if self.job.robot.tool_prim:
            sizes["tool_pose"] = (7,)
        sizes.update({f"link_pose.{name}": (7,) for name in self.job.robot.observed_links})
        sizes.update({f"door_pose.{name}": (7,) for name in self.job.door.observed_links})
        for name in self.job.cameras:
            sizes[f"camera_pose.{name}"] = (7,)
            sizes[f"camera_intrinsics.{name}"] = (3, 3)
        with np.load(self.directory / "state.npz", allow_pickle=False) as data:
            state = {key: data[key] for key in data.files}
        for key in state.keys() | sizes.keys():
            if key not in state:
                raise ValueError(f"missing state array {key}")
            array = state[key]
            if array.ndim < 1 or array.shape != (self.steps + 1, *sizes.get(key, array.shape[1:])):
                raise ValueError(f"state array {key} does not match the frame layout")
            if not np.isfinite(array).all():
                raise ValueError(f"nonfinite state array {key}")
        return state

    @property
    def fps(self):
        return self.job.physics_hz / self.job.step_ticks

    def summary(self):
        return {
            **self.result,
            "first_open_step": next((i for i, frame in enumerate(self.frames) if frame["door_open"]), None),
            "first_stable_open_step": next((i for i, frame in enumerate(self.frames) if frame["success"]), None),
            "start_root_pose": self.state["root_pose"][0].tolist(),
            "end_root_pose": self.state["root_pose"][-1].tolist(),
            "joint_names": self.joint_names,
            "start_joint_position": self.state["joint_position"][0].tolist(),
            "end_joint_position": self.state["joint_position"][-1].tolist(),
            "duration_s": self.frames[-1]["timestamp"],
        }

    def check_media(self):
        for name, camera in self.job.cameras.items():
            check_video(self.directory / f"rgb.{name}.mp4", camera.size, self.steps + 1, self.fps)
            if camera.depth:
                directory = self.directory / f"depth.{name}"
                expected = [f"{index:06d}.npy" for index in range(self.steps + 1)]
                if sorted(p.name for p in directory.glob("*.npy")) != expected:
                    raise ValueError(f"depth sequence {name} does not match the frame count")
                for frame in expected:
                    image = np.load(directory / frame, mmap_mode="r", allow_pickle=False)
                    if image.shape != tuple(reversed(camera.size)) or image.dtype != np.float32:
                        raise ValueError(f"depth {name}/{frame} has wrong shape or dtype")


def compare_episodes(reference, candidate, *, replay=False):
    """Compare two attempts under the same requested job using measured endpoints."""
    if reference.job != candidate.job or reference.joint_names != candidate.joint_names:
        raise ValueError("comparison requires the same job and measured joint layout")
    ref_start = reference.state["root_pose"][0]
    cand_start = candidate.state["root_pose"][0]
    pose(ref_start[:3], ref_start[3:])
    pose(cand_start[:3], cand_start[3:])
    similarity = np.dot(ref_start[3:], cand_start[3:]) / (
        np.linalg.norm(ref_start[3:]) * np.linalg.norm(cand_start[3:]))
    dot = np.clip(abs(similarity), 0, 1)
    report = {
        "reference": {"episode": str(reference.directory), **reference.summary()},
        "candidate": {"episode": str(candidate.directory), **candidate.summary()},
        "start_root_distance_m": float(np.linalg.norm(ref_start[:3] - cand_start[:3])),
        "start_root_rotation_difference_rad": float(2 * np.arccos(dot)),
        "start_joint_position_max_abs_difference": float(np.max(np.abs(
            reference.state["joint_position"][0] - candidate.state["joint_position"][0]))),
        "terminal_door_angle_difference_rad": abs(reference.result["door_rad"] - candidate.result["door_rad"]),
        "same_terminal_outcome": all(reference.result[key] == candidate.result[key]
                                     for key in ("door_open", "success")),
    }
    if replay:
        report["same_native_commands"] = all(np.array_equal(commands, candidate.commands[name])
                                             for name, commands in reference.commands.items())
    return report
