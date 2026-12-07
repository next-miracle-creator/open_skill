"""Replay published G1 Dex3 SONIC packets in the fixed benchmark scene.

The Hub release lacks per-demo reset sidecars. The fixed-scene reset therefore
tests physical execution of those packets from a declared benchmark start.
"""
import argparse
import json
from pathlib import Path

import numpy as np


class G1SharedWristReplay:
    """Test shared wrist commands using the released SONIC waist and leg path."""

    def __init__(self, session):
        import xml.etree.ElementTree as ET
        from g1_bridge.g1_runtime import G1_JOINT_NAMES
        from g1_bridge.recording.g1_fk import DEFAULT_URDF, STATE43_JOINT_NAMES, eef_state_from_state43

        self.native_step = session.vla_step_backend
        self.fk = eef_state_from_state43
        self.body_indices = [STATE43_JOINT_NAMES.index(name) for name in G1_JOINT_NAMES]
        self.waist_indices = [G1_JOINT_NAMES.index(f"waist_{axis}_joint") for axis in ("yaw", "roll", "pitch")]
        limits = {joint.get("name"): joint.find("limit") for joint in ET.parse(DEFAULT_URDF).iter("joint")}
        self.arms = []
        for side in ("left", "right"):
            names = [name for name in G1_JOINT_NAMES if name.startswith((f"{side}_shoulder", f"{side}_elbow", f"{side}_wrist"))]
            native = [G1_JOINT_NAMES.index(name) for name in names]
            state = [STATE43_JOINT_NAMES.index(name) for name in names]
            bounds = np.asarray([[float(limits[name].get(bound)) for name in names] for bound in ("lower", "upper")])
            self.arms.append((native, state, bounds))
        self.hand_delta = None
        self.nominal_wrist = None
        self.residuals = []
        session.vla_step_backend = self.step

    def step(self, tick, action):
        from scipy.optimize import least_squares
        from scipy.spatial.transform import Rotation

        q, kps, kds = self.native_step(tick, action)
        q = q.copy()
        state = np.zeros(43)
        state[self.body_indices] = tick.qpos
        measured = self.fk(state).reshape(2, 7)
        state[np.asarray(self.body_indices)[self.waist_indices]] = q[self.waist_indices]
        reference = measured if self.nominal_wrist is None else self.nominal_wrist

        for i, (body_indices, state_indices, bounds) in enumerate(self.arms):
            target_p = reference[i, :3] + self.hand_delta[i, :3]
            target_r = Rotation.from_rotvec(self.hand_delta[i, 3:]) * Rotation.from_quat(reference[i, 3:], scalar_first=True)
            start = np.clip(tick.qpos[body_indices], *bounds)

            def residual(arm):
                state[state_indices] = arm
                wrist = self.fk(state).reshape(2, 7)[i]
                error = (Rotation.from_quat(wrist[3:], scalar_first=True) * target_r.inv()).as_rotvec()
                return np.r_[wrist[:3] - target_p, 0.25 * error, 0.002 * (arm - start)]

            fit = least_squares(residual, start, bounds=bounds, max_nfev=20)
            q[body_indices] = fit.x
            self.residuals.append((float(np.linalg.norm(fit.fun[:3])), float(np.linalg.norm(fit.fun[3:6]) / 0.25)))
        return q, kps, kds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--episode", type=int, default=0)
    parser.add_argument("--task", choices=("IThorKitchenOpenFridge", "IThorKitchenOpenCabinet"),
                        default="IThorKitchenOpenFridge")
    parser.add_argument("--scene-seed", type=int, default=0)
    parser.add_argument("--policy-config", type=Path, required=True)
    action_source = parser.add_mutually_exclusive_group()
    action_source.add_argument("--shared-commands", type=Path,
                               help="Test shared wrists and grip while retaining the source SONIC body commands")
    action_source.add_argument("--sonic-chunks", choices=("native80", "packed32"),
                               help="Replay demonstrations after the chosen policy action layout")
    parser.add_argument("--anchor-to-recorded-wrist", action="store_true",
                        help="Diagnose delta drift by anchoring each label to the recorded wrist pose")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.anchor_to_recorded_wrist and args.shared_commands is None:
        parser.error("--anchor-to-recorded-wrist requires --shared-commands")

    import robocasa  # registers the task
    import robosuite
    from robocasa.g1_host.bridge import load_sim2real_controller_config
    from robocasa.scripts.replay_augment import load_action_frames

    args.output.mkdir(parents=True, exist_ok=False)
    controller = load_sim2real_controller_config(
        backend="sonic", pico_source="mock", policy_config=str(args.policy_config.resolve(strict=True)),
        inference_backend="onnx-cpu",
    )
    info = json.loads((args.data/"meta/info.json").read_text())
    name = info["data_path"].format(episode_chunk=args.episode // info["chunks_size"],
                                   episode_index=args.episode)
    frames = load_action_frames(args.data/name, "sonic")
    if args.sonic_chunks:
        from conama_manipulation.policy.action_chunks import PACKET_FIELDS, verify_reconstruction

        packets = np.stack([np.concatenate([frame[key] for key in PACKET_FIELDS]) for frame in frames])
        restored = verify_reconstruction(packets, args.sonic_chunks)
        frames = [dict(zip(PACKET_FIELDS, np.split(row, (64, 71)), strict=True)) for row in restored]
    env = robosuite.make(
        env_name=args.task, robots="G1FloatingBody", controller_configs=controller,
        has_renderer=False, has_offscreen_renderer=False, use_camera_obs=False,
        control_freq=50, ignore_done=True, renderer="mujoco", seed=0,
        scene_ids=13, fixed_scene_seed=args.scene_seed,
    )
    try:
        env.reset()
        zero = np.zeros(env.action_dim)
        composite = env.robots[0].composite_controller
        settle = 0
        while not composite.accepts_vla_action:
            env.step(zero)
            settle += 1
            if settle >= 1000:
                raise RuntimeError("SONIC never accepted policy actions")
        initial_open = bool(env._check_success())
        if initial_open or env._raw_success():
            raise RuntimeError("Unexpected success before executing the recorded commands")

        base_start = np.asarray(env._robot_base_xy(), dtype=np.float64)
        peak_base_displacement = 0.0
        door_bodies = set(env._joint_body_ids(env.target_semantic_joint))
        model = env.sim.model
        door_geoms = {i for i in range(model.ngeom) if int(model.geom_bodyid[i]) in door_bodies}
        finger_geoms = {i for i in range(model.ngeom) if any(
            element in (model.body_id2name(int(model.geom_bodyid[i])) or "").lower()
            for element in ("thumb", "index", "middle")) and (
                model.body_id2name(int(model.geom_bodyid[i])) or "").startswith("robot0_")}
        ticks = []
        shared = args.shared_commands is not None
        if shared:
            from sim2real.utils.dex3 import grip_to_joint_targets

            with np.load(args.shared_commands) as labels:
                hand, grip, grip_valid = labels["arm_delta"], labels["grip"], labels["grip_valid"]
                if not (hand.shape == (len(frames), 2, 6) and grip.shape == grip_valid.shape == (len(frames), 2)
                        and np.all(grip_valid) and np.isfinite(hand).all() and np.isfinite(grip).all()):
                    raise ValueError("The command stream has incompatible G1 wrist or grip channels")
            shared_wrist = G1SharedWristReplay(composite._session)
            if args.anchor_to_recorded_wrist:
                import pyarrow.parquet as pq

                table = pq.read_table(args.data / name, columns=["observation.eef_state"])
                nominal = np.asarray(table["observation.eef_state"].to_pylist()).reshape(len(frames), 2, 7)
        for i, frame in enumerate(frames, 1):
            if shared:
                shared_wrist.hand_delta = hand[i - 1]
                shared_wrist.nominal_wrist = nominal[i - 1] if args.anchor_to_recorded_wrist else None
                frame = {**frame, "left_hand_joints": grip_to_joint_targets(grip[i - 1, 0], "left"),
                         "right_hand_joints": grip_to_joint_targets(grip[i - 1, 1], "right")}
            composite.set_vla_action(dict(frame))
            env.step(zero)
            contact = False
            for c in env.sim.data.contact[:env.sim.data.ncon]:
                a, b = int(c.geom1), int(c.geom2)
                if ((a in door_geoms and b in finger_geoms) or (b in door_geoms and a in finger_geoms)):
                    contact = True
                    break
            xy = np.asarray(env._robot_base_xy(), dtype=np.float64)
            ticks.append({"step": i, "success": bool(env._check_success()),
                          "door_open": bool(env._raw_success()), "finger_door_contact": contact,
                          "measured_base_xy_m": xy.tolist(), "measured_base_yaw_rad": float(env._robot_base_yaw())})
            peak_base_displacement = max(peak_base_displacement, float(
                np.linalg.norm(xy - base_start)
            ))
        mode = "shared_wrist_grip_with_source_sonic_body" if shared else "native_sonic_packet_replay_from_benchmark_reset"
        if args.sonic_chunks:
            mode = "demonstration_replay_via_pi05_sonic_chunk_layout"
        result = {
            "mode": mode,
            "reset_provenance": "benchmark_fixed_scene_without_original_demo_reset_sidecars",
            "episode": args.episode, "dataset": args.data.name, "task": args.task, "scene_id": 13,
            "scene_seed": args.scene_seed, "has_physical_controller": True,
            "target_joint": env.target_joint, "target_door_geoms": len(door_geoms),
            "robot_finger_geoms": len(finger_geoms),
            "initial_base_xy_m": base_start.tolist(),
            "initial_success": initial_open, "settle_steps": settle, "steps": len(frames),
            "ever_success": any(row["success"] for row in ticks), "success_at_end": ticks[-1]["success"],
            "door_open_at_end": ticks[-1]["door_open"],
            "first_open_step": next((row["step"] for row in ticks if row["door_open"]), None),
            "finger_door_contact_frames": sum(row["finger_door_contact"] for row in ticks),
            "peak_base_displacement_m": peak_base_displacement,
        }
        if args.sonic_chunks:
            result["sonic_action_layout"] = args.sonic_chunks
        if shared:
            result["wrist_action_anchor"] = "recorded_wrist" if args.anchor_to_recorded_wrist else "live_wrist"
            result["maximum_wrist_IK_position_residual_m"], result["maximum_wrist_IK_rotation_residual_rad"] = (
                np.max(shared_wrist.residuals, axis=0).tolist())
        (args.output/"result.json").write_text(json.dumps(result, indent=2)+"\n")
        (args.output/"ticks.json").write_text(json.dumps(ticks)+"\n")
        print(json.dumps(result))
    finally:
        env.close()


if __name__ == "__main__":
    main()
