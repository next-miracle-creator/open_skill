"""Run a frozen OpenPI policy on a native RoboCasa articulated-door task."""

import argparse
import json
import logging
from collections import deque
from contextlib import nullcontext
from pathlib import Path
from urllib.request import urlopen

import gymnasium as gym
import imageio.v2 as imageio
import numpy as np
from openpi_client import image_tools
from openpi_client.websocket_client_policy import WebsocketClientPolicy
from robocasa.models.fixtures.fixture import Fixture
from robocasa.utils.dataset_registry_utils import get_task_horizon
from robocasa.utils.env_utils import convert_action
import robocasa.wrappers.gym_wrapper  # Registers the native tasks.


CAMERAS = {
    "observation/image": "robot0_agentview_left",
    "observation/right_image": "robot0_agentview_right",
    "observation/wrist_image": "robot0_eye_in_hand",
}
STATE_FIELDS = (
    "end_effector_position_relative", "end_effector_rotation_relative",
    "base_position", "base_rotation", "gripper_qpos",
)
REPLAN_STEPS = 5


def robot_state(obs):
    return np.concatenate([obs[f"state.{key}"] for key in STATE_FIELDS])


def policy_input(obs, state, prompt):
    # Match the upstream RoboCasa eval client's channel mapping and resizer.
    images = {
        key: image_tools.convert_to_uint8(
            image_tools.resize_with_pad(np.ascontiguousarray(obs[f"video.{camera}"]), 224, 224)
        )
        for key, camera in CAMERAS.items()
    }
    return {**images, "observation/state": state, "prompt": prompt}


def rollout(env, client, horizon, output, episode, save_video):
    obs, _ = env.reset()
    native = env.unwrapped.env
    fixture = native.fxtr
    prompt = obs["annotation.human.task_description"]
    state = robot_state(obs)
    if native._check_success() or state.shape != (16,) or not np.isfinite(state).all():
        raise RuntimeError("Expected an unsolved task and a finite 16-D policy state")
    logging.info("Episode %d, fixture %s, prompt %r", episode, fixture.name, prompt)

    initial_state = state.copy()
    max_position_displacement = np.zeros(2)
    queue = deque()
    timings = []
    success = False
    video_path = output / f"episode-{episode:03d}.mp4"
    frame_stride = 4
    video = (
        imageio.get_writer(video_path, fps=native.control_freq / frame_stride)
        if save_video else nullcontext()
    )
    with video as writer:
        for step in range(1, horizon + 1):
            if not queue:
                answer = client.infer(policy_input(obs, state, prompt))
                chunk = np.asarray(answer["actions"])
                if chunk.shape != (50, 12) or not np.isfinite(chunk).all():
                    raise RuntimeError(f"Expected a finite (50, 12) action block, got {chunk.shape}")
                queue.extend(chunk[:REPLAN_STEPS])
                timings.append(answer["server_timing"]["infer_ms"])
                if len(timings) == 1:
                    logging.info("First action block %s, inference %.1f ms", chunk.shape, timings[0])
            obs, _, _, _, info = env.step(convert_action(queue.popleft()))
            state = robot_state(obs)
            displacement = [
                np.linalg.norm(state[:3] - initial_state[:3]),
                np.linalg.norm(state[7:10] - initial_state[7:10]),
            ]
            max_position_displacement = np.maximum(max_position_displacement, displacement)
            success = bool(info["success"])
            if writer is not None and (step % frame_stride == 1 or success):
                writer.append_data(image_tools.convert_to_uint8(np.ascontiguousarray(env.render())))
            if success:
                break
            if step % 100 == 0:
                logging.info("Episode %d, executed %d/%d steps", episode, step, horizon)

    return {
        "episode": episode,
        "fixture": fixture.name,
        "door_joints": list(fixture.door_joint_names),
        "open_door_joints": [
            name for name in fixture.door_joint_names if Fixture.is_open(fixture, native, joint_names=[name])
        ],
        "prompt": prompt,
        "control_hz": native.control_freq,
        "steps": step,
        "success": success,
        "termination": "native_success" if success else "step_limit",
        "inference_calls": len(timings),
        "first_inference_ms": timings[0],
        "median_inference_ms": float(np.median(timings[1:] or timings)),
        "initial_state": initial_state.tolist(),
        "final_state": state.tolist(),
        "max_eef_relative_translation_m": float(max_position_displacement[0]),
        "max_base_translation_m": float(max_position_displacement[1]),
        "video": video_path.name if save_video else None,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=("OpenCabinet", "OpenFridge", "OpenMicrowave"), default="OpenFridge")
    parser.add_argument("--split", choices=("pretrain", "target"), default="target")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--trials", type=int, default=1)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--nominal-start", action="store_true",
                        help="Use the native spawn anchor without x/y reset perturbation")
    parser.add_argument("--no-video", action="store_true")
    args = parser.parse_args()
    horizon = args.max_steps if args.max_steps is not None else int(1.5 * get_task_horizon(args.task))
    if args.trials < 1 or horizon < 1:
        parser.error("trials and horizon must be positive")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    with urlopen(f"http://127.0.0.1:{args.port}/healthz", timeout=5) as health:
        health.read()
    client = WebsocketClientPolicy("127.0.0.1", args.port)
    args.output.mkdir(parents=True, exist_ok=False)
    np.random.seed(args.seed)
    start_options = (
        {"robot_spawn_deviation_pos_x": 0.0, "robot_spawn_deviation_pos_y": 0.0}
        if args.nominal_start else {}
    )
    env = gym.make(f"robocasa/{args.task}", split=args.split, seed=args.seed, **start_options)
    records = []
    try:
        for episode in range(args.trials):
            record = rollout(env, client, horizon, args.output, episode, not args.no_video)
            (args.output / f"episode-{episode:03d}.json").write_text(json.dumps(record, indent=2) + "\n")
            records.append(record)
            logging.info("Episode %d, result %s after %d steps", episode, record["termination"], record["steps"])
    finally:
        env.close()

    summary = {
        "model": client.get_server_metadata(),
        "task": args.task,
        "split": args.split,
        "seed": args.seed,
        "nominal_start": args.nominal_start,
        "horizon": horizon,
        "replan_steps": REPLAN_STEPS,
        "trials": len(records),
        "successes": sum(record["success"] for record in records),
    }
    (args.output / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    main()
