"""Replay an existing Fetch fridge demonstration through ManiSkill-HAB's physics."""
import argparse
import json
from pathlib import Path

import h5py
import numpy as np


def scalar(value):
    return np.asarray(value.detach().cpu() if hasattr(value, "detach") else value).reshape(-1)[0].item()


class FetchSharedCommandAdapter:
    """Map base-relative hand, grip and base commands to the native Fetch driver."""

    def __init__(self, arm, urdf):
        import pytorch_kinematics as pk
        import torch

        self.torch = torch
        self.chain = pk.build_serial_chain_from_urdf(urdf.read_bytes(), "gripper_link", "base_link")
        self.chain = self.chain.to(dtype=torch.float64)
        self.names = self.chain.get_joint_parameter_names()
        self.arm_indices = [self.names.index(name) for name in arm]
        self.torso_index = self.names.index("torso_lift_joint")

    def encode(self, robot_joints, hand, grip, base, head_torso):
        from scipy.optimize import least_squares
        from scipy.spatial.transform import Rotation

        # The chain library retains the virtual yaw joint attached to base_link.
        # The requested motion uses base axes, so evaluate that joint at zero.
        q = np.asarray([0.0 if name == "root_z_rotation_joint" else robot_joints[name]
                        for name in self.names], dtype=np.float64)

        def pose(joints):
            matrix = self.chain.forward_kinematics(self.torch.from_numpy(joints)).get_matrix().numpy()[0]
            return matrix[:3, 3], Rotation.from_matrix(matrix[:3, :3])

        start_p, start_r = pose(q)
        target_p = start_p + hand[:3]
        target_r = Rotation.from_rotvec(hand[3:]) * start_r
        # The native Fetch controller also emits head and torso controls. Account
        # for the torso contribution before solving for the arm's TCP motion.
        q[self.torso_index] += 0.1 * head_torso[-1]
        start_arm = q[self.arm_indices].copy()

        def residual(arm_delta):
            q[self.arm_indices] = start_arm + arm_delta
            position, rotation = pose(q)
            error = np.r_[position - target_p, 0.25 * (rotation * target_r.inv()).as_rotvec()]
            return np.r_[error, 0.002 * arm_delta]

        fit = least_squares(residual, np.zeros(len(start_arm)), bounds=(-0.1, 0.1), max_nfev=18)
        command = np.r_[fit.x / 0.1, 1 - 2 * grip, head_torso, base[0], base[2] / 3.14]
        return command.astype(np.float32), float(np.linalg.norm(fit.fun[:3])), float(np.linalg.norm(fit.fun[3:6]) / 0.25)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Directory with fridge.h5 and fridge.json")
    parser.add_argument("--task-plans", type=Path, required=True)
    parser.add_argument("--spawn-data", type=Path, required=True)
    parser.add_argument("--episode", type=int, default=1)
    parser.add_argument("--sim-backend", choices=("gpu", "cpu"),
                        help="Override the source simulation backend for an explicitly separate comparison")
    parser.add_argument("--shared-commands", type=Path, help="Candidate per-frame hand, grip and base commands")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    metadata = json.loads((args.data/"fridge.json").read_text())
    item = next(e for e in metadata["episodes"] if e["episode_id"] == args.episode)
    with h5py.File(args.data/"fridge.h5", "r") as data:
        trial = data[f"traj_{args.episode}"]
        actions = trial["actions"][:]
        source_initial_joints = trial["obs/agent/qpos"][0]
        source_goal_position = trial["obs/extra/goal_pos_wrt_base"][0]

    import gymnasium as gym
    import torch
    from mshab.envs import plan_data_from_file

    init = metadata["env_info"]
    plan = plan_data_from_file(args.task_plans)
    # Only a single world is needed. Retain the source backend, action
    # mapping, native door-success checks and contact dynamics.
    kwargs = {**init["env_kwargs"], "num_envs":1, "obs_mode":"state_dict",
              "task_plans":plan.plans, "spawn_data_fp":args.spawn_data,
              "max_episode_steps":init["max_episode_steps"]}
    if args.sim_backend is not None:
        kwargs["sim_backend"] = args.sim_backend
    env = gym.make(init["env_id"], **kwargs)
    base = env.unwrapped
    args.output.mkdir(parents=True, exist_ok=False)
    try:
        original_seed = item["episode_seed"]
        if isinstance(original_seed, list):
            original_seed = original_seed[0]
        obs, initial = env.reset(seed=original_seed, options={
            "reconfigure": True,
            "build_config_idxs": [item["build_config_idx"]],
            "task_plan_idxs": torch.tensor([item["task_plan_idx"]], device=base.device),
            "spawn_selection_idxs": [item["spawn_selection_idx"]],
        })
        uid = base.task_plan[0].composite_subtask_uids[0]
        q = np.asarray(obs["agent"]["qpos"].detach().cpu())[0]
        initial_diff = float(np.max(np.abs(source_initial_joints-q)))
        goal_position = obs["extra"]["goal_pos_wrt_base"][0].detach().cpu().numpy()
        goal_error = float(np.linalg.norm(source_goal_position - goal_position))
        reset_check = {
            "episode": args.episode, "source_subtask_uid": item["subtask_uid"],
            "replayed_subtask_uid": uid, "initial_joint_max_error": initial_diff,
            "initial_handle_position_error_m": goal_error,
            "source_success_at_end": item["success_at_end"],
            "source_initial_configuration_index": item["init_config_idx"],
            "replayed_initial_configuration_index": base.init_config_idxs[0],
            "sim_backend": kwargs["sim_backend"], "source_sim_backend": init["env_kwargs"]["sim_backend"],
        }
        (args.output/"reset.json").write_text(json.dumps(reset_check, indent=2)+"\n")
        # The local index is an ordinal in the constructed environment's config
        # list. Identify the goal by the subtask and its actual reset geometry.
        if uid != item["subtask_uid"] or initial_diff > 2e-3 or goal_error > 2e-3:
            raise RuntimeError(f"Source reset does not match the recorded trajectory: {reset_check}")

        joint = base.open_subtask.articulation_handle_active_joint_idx
        initial_open = scalar(base.articulation.qpos[:, joint] >= base.target_qpos)
        if initial_open:
            raise RuntimeError("The recorded opening must start closed")
        shared = args.shared_commands is not None
        if shared:
            with np.load(args.shared_commands) as labels:
                hand, grip, velocity = labels["arm_delta"][:, 0], labels["grip"][:, 0], labels["base_velocity"]
                valid = labels["base_velocity_valid"]
                if not (hand.shape == (len(actions), 6) and grip.shape == (len(actions),)
                        and velocity.shape == valid.shape == (len(actions), 3)
                        and np.array_equal(valid, np.broadcast_to([True, False, True], valid.shape))
                        and np.isfinite(np.c_[hand, grip, velocity]).all()
                        and np.all(velocity[:, 1] == 0)):
                    raise ValueError("The command stream has incompatible Fetch channels")
            adapter = FetchSharedCommandAdapter(base.agent.arm_joint_names, Path(base.agent.urdf_path))
            joint_names = [joint.name for joint in base.agent.robot.active_joints]
        steps = []
        for n, command in enumerate(actions, 1):
            tracking = {}
            if shared:
                measured = base.agent.robot.qpos.detach().cpu().numpy()[0]
                i = n - 1
                command, p_error, r_error = adapter.encode(
                    dict(zip(joint_names, measured)), hand[i], grip[i], velocity[i], command[8:11].clip(-1, 1))
                tracking = {"ik_position_residual_m": p_error, "ik_rotation_residual_rad": r_error}
            _, _, terminated, truncated, info = env.step(command)
            steps.append({
                "step": n,
                "door_open": scalar(base.articulation.qpos[:, joint] >= base.target_qpos),
                "grasp": scalar(info["is_grasped"]),
                "finger_door_contact_force_n": scalar(info["robot_target_pairwise_force"]),
                "native_success": scalar(info["success"]),
                "terminated": scalar(terminated),
                "truncated": scalar(truncated),
                **tracking,
            })
            if steps[-1]["terminated"] or steps[-1]["truncated"]:
                break
        mode = "shared_hand_grip_base_replay_with_source_head_torso" if shared else "native_action_replay"
        result = {**reset_check, "mode": mode, "steps": len(steps),
                  "door_open_at_end": steps[-1]["door_open"],
                  "native_success_at_end": steps[-1]["native_success"],
                  "ever_open": any(row["door_open"] for row in steps),
                  "first_open_step": next((row["step"] for row in steps if row["door_open"]), None),
                  "ever_native_success": any(row["native_success"] for row in steps),
                  "grasp_frames": sum(row["grasp"] for row in steps),
                  "finger_door_contact_frames": sum(row["finger_door_contact_force_n"] > 0 for row in steps)}
        (args.output/"result.json").write_text(json.dumps(result, indent=2)+"\n")
        (args.output/"ticks.json").write_text(json.dumps(steps)+"\n")
        print(json.dumps(result))
    finally:
        env.close()


if __name__ == "__main__":
    main()
