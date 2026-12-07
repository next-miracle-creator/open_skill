"""Exercise the official G1 AMO velocity interface in MuJoCo without moving the door."""

import argparse
import json
from pathlib import Path

import numpy as np


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--policy-config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    import robocasa  # registers the task
    import robosuite
    from robocasa.g1_host.bridge import load_sim2real_controller_config
    from sim2real.utils.dex3 import grip_to_joint_targets

    controller = load_sim2real_controller_config(backend="amo", pico_source="mock",
                                                policy_config=str(args.policy_config.resolve(strict=True)))
    env = robosuite.make(env_name="IThorKitchenOpenFridge", robots="G1FloatingBody",
                        controller_configs=controller, has_renderer=False,
                        has_offscreen_renderer=False, use_camera_obs=False,
                        control_freq=50, ignore_done=True, renderer="mujoco", seed=0,
                        scene_ids=13, fixed_scene_seed=0)
    stages = []
    try:
        env.reset()
        composite = env.robots[0].composite_controller
        zero = np.zeros(env.action_dim)
        arm_positions, _ = composite.read_joint_state()
        # Hold the spawn arm posture throughout the velocity probe.
        action = {
            "left_arm": arm_positions[15:22], "right_arm": arm_positions[22:29],
            "left_hand_joints": grip_to_joint_targets(0, "left"),
            "right_hand_joints": grip_to_joint_targets(0, "right"),
            "rpy": np.zeros(3, dtype=np.float32), "height": np.array([0.75], dtype=np.float32),
            "torso_vy": np.zeros(1, dtype=np.float32), "torso_vyaw": np.zeros(1, dtype=np.float32),
        }
        for velocity, steps in ((0.0, 60), (-0.12, 80), (0.0, 45), (0.12, 80), (0.0, 45)):
            start = np.asarray(env._robot_base_xy(), dtype=float)
            yaw = float(env._robot_base_yaw())
            for _ in range(steps):
                composite.set_vla_action({**action, "torso_vx": np.array([velocity], dtype=np.float32)})
                env.step(zero)
            delta = np.asarray(env._robot_base_xy(), dtype=float) - start
            stages.append({"command_forward_mps": velocity, "steps": steps,
                           "measured_forward_change_m": float(delta @ [np.cos(yaw), np.sin(yaw)]),
                           "world_xy_change_m": delta.tolist(), "door_open": bool(env._raw_success())})
        result = {"control_hz": 50, "controller": "LocoManiLab AMO", "stages": stages}
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps(result))
    finally:
        env.close()


if __name__ == "__main__":
    main()
