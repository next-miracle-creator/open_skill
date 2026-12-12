"""Verify Fetch and G1 source conventions and export candidate shared commands.

The exported arrays are for replay evaluation. They do not certify dynamics,
contact, or whether a particular low-level controller can realize the command.
"""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from scipy.spatial.transform import Rotation

FETCH_JOINTS = (
    "torso_lift_joint", "head_pan_joint", "shoulder_pan_joint", "head_tilt_joint",
    "shoulder_lift_joint", "upperarm_roll_joint", "elbow_flex_joint",
    "forearm_roll_joint", "wrist_flex_joint", "wrist_roll_joint",
    "r_gripper_finger_joint", "l_gripper_finger_joint",
)
FETCH_ARM = (
    "shoulder_pan_joint", "shoulder_lift_joint", "upperarm_roll_joint",
    "elbow_flex_joint", "forearm_roll_joint", "wrist_flex_joint", "wrist_roll_joint",
)
SIDES = ("left", "right")


def rotation(quaternion_wxyz):
    return Rotation.from_quat(quaternion_wxyz[..., (1, 2, 3, 0)])


def motion(current_position, current_rotation, target_position, target_rotation):
    return np.column_stack((target_position - current_position,
                            (target_rotation * current_rotation.inv()).as_rotvec()))


def errors(position, attitude, reference):
    return {
        "max_position_error_m": float(np.max(np.linalg.norm(position-reference[:, :3], axis=1))),
        "max_rotation_error_rad": float(np.max((attitude * rotation(reference[:, 3:]).inv()).magnitude())),
    }


def fetch_trial(data, metadata, adapter, urdf_sha256, episode):
    trial = data[f"traj_{episode}"]
    qpos = np.asarray(trial["obs/agent/qpos"], dtype=np.float64)
    observed_pose = np.asarray(trial["obs/extra/tcp_pose_wrt_base"], dtype=np.float64)
    raw = np.asarray(trial["actions"], dtype=np.float64)

    if qpos.shape != (len(raw)+1, len(FETCH_JOINTS)) or raw.shape[1] != 13:
        raise ValueError("Unexpected Fetch observation or controller action layout")
    # The replay adapter uses the base-to-gripper chain. The virtual yaw is
    # zero for base-relative FK, and head joints do not affect this chain.
    joint_pos = np.column_stack([
        np.zeros(len(qpos)) if name == "root_z_rotation_joint" else qpos[:, FETCH_JOINTS.index(name)]
        for name in adapter.names
    ])
    normalized = raw.clip(-1, 1)
    joint_goal = joint_pos[:-1].copy()
    joint_goal[:, adapter.arm_indices] += normalized[:, :7] * 0.1
    joint_goal[:, adapter.torso_index] += normalized[:, 10] * 0.1

    def tcp(position):
        pose = adapter.chain.forward_kinematics(adapter.torch.from_numpy(position)).get_matrix().numpy()
        return pose[:, :3, 3], Rotation.from_matrix(pose[:, :3, :3])

    position, attitude = tcp(joint_pos)
    target_position, target_attitude = tcp(joint_goal)
    evidence = errors(position, attitude, observed_pose)
    if evidence["max_position_error_m"] > 0.002 or evidence["max_rotation_error_rad"] > 0.005:
        raise ValueError(f"Fetch FK differs from the source proprioception: {evidence}")
    base_velocity = np.column_stack((normalized[:, 11], np.zeros(len(raw)), normalized[:, 12] * 3.14))
    grip = (1 - normalized[:, 7]) / 2
    arrays = {
        "arm_delta": motion(position[:-1], attitude[:-1], target_position, target_attitude)[:, None, :],
        "grip": grip[:, None],
        "base_velocity": base_velocity,
        "base_velocity_valid": np.tile([True, False, True], (len(raw), 1)),
    }
    evidence.update(
        episode=episode, source_terminal_success=metadata[episode]["success_at_end"],
        reference_frame="base_link", arm_frames=["gripper_link"],
        steps=len(raw), rows_with_saturation=int(np.any(raw != normalized, axis=1).sum()),
        max_abs_base_velocity=np.max(np.abs(base_velocity), axis=0).tolist(),
        grip_range=[float(grip.min()), float(grip.max())], urdf_sha256=urdf_sha256,
    )
    return evidence, arrays


def g1_trial(directory, episode):
    import pyarrow.parquet as pq
    from g1_bridge.recording.g1_fk import eef_state_from_state43
    from sim2real.utils.dex3 import grip_to_joint_targets

    info = json.loads((directory / "meta/info.json").read_text())
    path = info["data_path"].format(episode_chunk=episode // info["chunks_size"], episode_index=episode)
    keys = ["observation.state", "observation.eef_state", "action.wbc",
            "teleop.planner_movement", "teleop.stream_mode"]
    if "next.reward" in info["features"]:
        keys.append("next.reward")
    keys.extend(f"teleop.{side}_hand_joints" for side in SIDES)
    keys.extend(f"teleop.{side}_trigger" for side in SIDES
                if f"teleop.{side}_trigger" in info["features"])
    table = pq.read_table(directory / path, columns=keys)
    data = {key: np.asarray(table[key].to_pylist()) for key in keys}
    state, action = data["observation.state"], data["action.wbc"]
    current, target = eef_state_from_state43(state), eef_state_from_state43(action)
    measured = data["observation.eef_state"]
    arm_delta = []
    grip = []
    grip_valid = []
    residual = []
    for i, side in enumerate(SIDES):
        start = i * 7
        pos = slice(start, start+3)
        quat = slice(start+3, start+7)
        check = errors(current[:, pos], rotation(current[:, quat]), measured[:, start:start+7])
        if check["max_position_error_m"] > 1e-5 or check["max_rotation_error_rad"] > 1e-5:
            raise ValueError(f"G1 measured wrist frame mismatch for {side}: {check}")
        arm_delta.append(motion(current[:, pos], rotation(current[:, quat]),
                                target[:, pos], rotation(target[:, quat])))
        finger_start = 22 if side == "left" else 36
        hand = data[f"teleop.{side}_hand_joints"]
        np.testing.assert_allclose(action[:, finger_start:finger_start+7], hand, atol=1e-7, rtol=0)
        trigger_key = f"teleop.{side}_trigger"
        if trigger_key in data:
            trigger = data[trigger_key].reshape(-1)
        else:
            hand_open = grip_to_joint_targets(0, side).astype(np.float64)
            direction = grip_to_joint_targets(1, side) - hand_open
            trigger = ((hand - hand_open) @ direction / (direction @ direction)).clip(0, 1)
        reconstructed = np.stack([grip_to_joint_targets(x, side) for x in trigger])
        err = np.max(np.abs(reconstructed - hand), axis=1)
        grip.append(trigger)
        grip_valid.append(err < 1e-4)
        residual.append(float(err.max()))
    # The source token decoder may move the floating body even without a
    # planner translation request. Planner inputs have a distinct command ABI.
    # Leave base velocity unavailable until a controller round-trip verifies it.
    result = {
        "episode": episode, "dataset": directory.name, "steps": len(action),
        "reference_frame": "pelvis", "arm_frames": ["left_wrist_yaw_link", "right_wrist_yaw_link"],
        "source_terminal_reward": float(data["next.reward"][-1]) if "next.reward" in data else None,
        "stream_modes": np.unique(data["teleop.stream_mode"]).tolist(),
        "nonzero_planner_translation_requests": int(np.count_nonzero(
            np.linalg.norm(data["teleop.planner_movement"], axis=1) > 1e-6)),
        "max_grip_reconstruction_error_rad": residual,
        "valid_grip_frames_by_side": np.sum(grip_valid, axis=1).tolist(),
        "max_trigger": np.max(grip, axis=1).tolist(),
    }
    arrays = {
        "arm_delta": np.stack(arm_delta, axis=1),
        "grip": np.stack(grip, axis=1),
        "grip_valid": np.stack(grip_valid, axis=1),
        "base_velocity": np.full((len(action), 3), np.nan),
        "base_velocity_valid": np.zeros((len(action), 3), dtype=bool),
    }
    return result, arrays


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-data", type=Path)
    parser.add_argument("--fetch-urdf", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    fetch_episodes = parser.add_mutually_exclusive_group()
    fetch_episodes.add_argument("--fetch-episodes", nargs="*", type=int, help="Default with Fetch data: 1 2")
    fetch_episodes.add_argument("--all-successful-fetch", action="store_true")
    parser.add_argument("--g1-episodes", nargs="*", type=int, help="Default with a G1 dataset: 0 1 2")
    parser.add_argument("--g1-dataset", type=Path)
    args = parser.parse_args()

    if args.fetch_data is not None or args.fetch_urdf is not None or args.all_successful_fetch or args.fetch_episodes:
        if args.fetch_data is None or args.fetch_urdf is None:
            parser.error("Fetch requires --fetch-data and --fetch-urdf")
    if args.g1_episodes and args.g1_dataset is None:
        parser.error("G1 requires --g1-dataset")
    if args.fetch_data is None and args.g1_dataset is None:
        parser.error("select Fetch, G1, or both")

    args.output.mkdir(parents=True, exist_ok=False)
    report = {"fetch": [], "g1-dex3": []}
    episodes = [1, 2] if args.fetch_episodes is None else args.fetch_episodes
    if args.fetch_data is not None and (episodes or args.all_successful_fetch):
        import h5py
        from tools.reference.replay_fetch import FetchSharedCommandAdapter

        directory = args.fetch_data
        data_info = json.loads((directory / "fridge.json").read_text())
        metadata = {row["episode_id"]: row for row in data_info["episodes"]}
        if args.all_successful_fetch:
            episodes = [ep for ep, row in metadata.items() if row["success_at_end"]]
        adapter = FetchSharedCommandAdapter(FETCH_ARM, args.fetch_urdf)
        urdf_sha256 = hashlib.sha256(args.fetch_urdf.read_bytes()).hexdigest()
        with h5py.File(directory / "fridge.h5", "r") as data:
            for ep in episodes:
                result, arrays = fetch_trial(data, metadata, adapter, urdf_sha256, ep)
                np.savez_compressed(args.output / f"fetch-{ep:04d}.npz", **arrays)
                report["fetch"].append(result)
    if args.g1_dataset is not None:
        episodes = [0, 1, 2] if args.g1_episodes is None else args.g1_episodes
        for ep in episodes:
            result, arrays = g1_trial(args.g1_dataset, ep)
            np.savez_compressed(args.output / f"g1-dex3-{ep:04d}.npz", **arrays)
            report["g1-dex3"].append(result)
    (args.output/"summary.json").write_text(json.dumps(report, indent=2)+"\n")


if __name__ == "__main__":
    main()
