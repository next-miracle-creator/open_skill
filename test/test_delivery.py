"""Offline tests with a synthetic physics client and tiny temporary artifacts."""
import argparse
import copy
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from src.artifacts import verify
from src.bridge import summarize, validate
from src.dataset import TrainingEpisode, check_splits, read_shards
from src.deployment import CONFIG, check_action, load_profile
from src.isaac_robot import OpenJob
from src.policy import decode_prefix, encode, encode_actions, export, freeze, load_package
from src.trajectory import Episode, ffmpeg
from tools import eval_open, isaac_open, open_data


def factory(seed, profile, package=None):
    def action(*args):
        return {"position": np.zeros(len(profile["positions"]))}
    return action


class Physics:
    def __init__(self, success=True):
        self.success = success
        self.resets = 0

    def reset(self, job):
        self.resets += 1
        self.job = job
        self.step_id = -1
        return self.step(None)

    def step(self, action):
        self.step_id += 1
        job = self.job
        tick = self.step_id * job.step_ticks
        joints = job.robot.position_joints
        opened = bool(self.step_id and self.success)
        meta = dict(tick=tick, timestamp=tick / job.physics_hz, joint_names=joints,
                    channels=job.robot.channels, door_rad=0.8 if opened else 0.0,
                    door_open=opened, success=opened and self.step_id >= job.open_hold_steps)
        pose = np.array([0., 0., 0., 1., 0., 0., 0.])
        arrays = dict(root_pose=pose, joint_position=np.zeros(len(joints)),
                      joint_velocity=np.zeros(len(joints)), tool_pose=pose)
        for name in job.cameras:
            arrays[f"rgb.{name}"] = np.full((16, 16, 3), self.step_id, np.uint8)
            arrays[f"camera_pose.{name}"] = pose
            arrays[f"camera_intrinsics.{name}"] = np.eye(3)
        return meta, arrays


class DeliveryTest(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        env = patch.dict(os.environ, DATASET_DIR=str(self.root / "capture"))
        env.start()
        self.addCleanup(env.stop)
        self.job = OpenJob.load(CONFIG / "isaac_open.example.toml").recorded()
        for camera in self.job["cameras"].values():
            camera.update(size=[16, 16], depth=False)
        self.plan = self.root / "plan.toml"
        plan = (CONFIG / "collection.toml").read_text().replace("isaac_open.example.toml", "job.json")
        plan += 'scene_group = "same-door"\nhistory = "frames_v1/key1"\ncandidate_id = "q1"\nq_goal = [0,0,0]\n'
        self.plan.write_text(plan)
        self.run = self.root / "run"
        self.args = argparse.Namespace(plan=self.plan, output=self.run, steps=4, shards=1, index=0,
                                       resume=False, package=None, controller=f"{__name__}:factory", policy=None)
        self.episode = self.run / "fetch-cabinet-001-a"

    def batch(self, client):
        try:
            ffmpeg()
        except RuntimeError:
            self.skipTest("install ffmpeg or imageio-ffmpeg")
        (self.root / "job.json").write_text(json.dumps(self.job))
        isaac_open.run_batch(client, self.args)

    def test_profiles_and_groups(self):
        paths = list((CONFIG / "robots").glob("*.toml"))
        self.assertEqual(len({load_profile(p)["id"] for p in paths}), 5)
        g1 = load_profile(CONFIG / "robots/unitree_g1.toml")
        check_action(g1, "sonic_dex3", 78)
        with self.assertRaises(ValueError):
            check_action(g1, "native_joint_commands", 43)
        row = dict(job_id="a", attempt_id="a1", target="door", seed=0, split="train",
                   door_family="A", parent_id="parent", layout="L", house="H")
        with self.assertRaisesRegex(ValueError, "duplicate"):
            check_splits([row, row])
        with self.assertRaisesRegex(ValueError, "leakage"):
            check_splits([row, dict(row, attempt_id="b1", job_id="b", split="test")])

    def test_batch_replay_and_transfer(self):
        physics = Physics()
        self.batch(physics)
        self.args.resume = True
        self.batch(physics)
        self.assertEqual(physics.resets, 1)
        Episode(self.episode).check_media()
        replay = self.root / "replay"
        isaac_open.collect(physics, OpenJob.load(self.episode / "job.json"),
                           argparse.Namespace(commands=self.episode / "commands.npz", output=replay))
        review = self.root / "review.jsonl"
        review.write_text(json.dumps(dict(episode=str(self.episode), split="train", approved=True,
                                          replay="replay", review_id="fixture")))
        opts = argparse.Namespace(review=[review], train=[], test=[], validation=[], version="isaac_open_tmp")
        open_data.publish(opts)
        target = self.root / "training/open_skill/isaac_open_tmp"
        shutil.copytree(self.root / "capture/open_skill/isaac_open_tmp", target)
        os.environ["DATASET_DIR"] = str(self.root / "training")
        open_data.verify_snapshot([target])
        with self.assertRaises(ValueError):
            read_shards([target, target])
        item, = read_shards([target])
        data = TrainingEpisode(*item)
        relocated = OpenJob.load(data.path / "job.json")
        self.assertTrue(Path(relocated.scene).is_relative_to(self.root / "training"))
        obs, actions, mask = data.window(3, lambda path, i: np.zeros((16, 16, 3), dtype=np.uint8))
        self.assertEqual(set(obs.rgb), {"main", "wrist"})
        self.assertEqual(actions.shape, (50, 80))
        self.assertEqual(mask.sum(), 10)
        (target / "dataset.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "checksum"):
            open_data.verify_snapshot([target])

    def package(self):
        source = self.root / "exported"
        (source / "params").mkdir(parents=True)
        (source / "stats").mkdir()
        (source / "params/mock").write_bytes(b"fixture")
        (source / "tokenizer.model").write_bytes(b"fixture")
        (source / "training.json").write_text(json.dumps(dict(
            code_revision="fixture", datasets=["synthetic"], action_dim=80, action_horizon=50)))
        profile = self.root / "profile.toml"
        profile.write_text((CONFIG / "robots/fetch.toml").read_text().replace("candidate", "validated"))
        self.job["profile"] = load_profile(profile)
        name = self.job["profile"]["id"]
        stats = dict(state_joints=["torso_lift_joint"], state=dict(q01=[0], q99=[1]),
                     action=dict(q01=[0]*10, q99=[1]*10))
        (source / f"stats/{name}.json").write_text(json.dumps(stats))
        candidate = self.root / "candidate"
        export(source, candidate, [profile])
        evidence = self.root / "evidence.json"
        record = dict(success=2, valid=3, report="fixture")
        evidence.write_text(json.dumps({"candidate_id": load_package(candidate)["deployment_id"],
                                        name: dict(OpenCabinet=record, OpenFridge=record)}))
        self.args.package = self.root / "frozen"
        freeze(candidate, self.args.package, evidence)
        self.args.policy, self.args.controller = self.args.controller, None
        return stats

    def test_frozen_failure_is_a_label(self):
        stats = self.package()
        self.batch(Physics(success=False))
        attempts = eval_open.read_attempts([self.run], [])
        target = eval_open.publish("handoff_open_tmp", attempts)
        rows = verify(target, "handoff.json")["attempts"]
        validate(rows, bridge=True)
        self.assertEqual(rows[0]["outcome"], "failure")
        self.assertEqual(rows[0]["q_arr"]["root"], rows[0]["q_after"]["root"])
        rows.append(dict(rows[0], outcome="interrupted", attempt_id="another"))
        result, = summarize(rows)
        self.assertEqual(result["valid"], 1)
        self.assertEqual(result["success_rate"], 0)
        rows[0]["status"] = "candidate"
        with self.assertRaisesRegex(ValueError, "frozen"):
            validate(rows, bridge=True)
        with self.assertRaisesRegex(ValueError, "successful"):
            open_data.publish(argparse.Namespace(train=[self.episode], validation=[], test=[],
                                                 review=[], version="isaac_open_failure"))

    def test_command_adapter(self):
        stats = self.package()
        profile = self.job["profile"]
        decoded = decode_prefix(np.zeros((50, 80)), profile, stats)
        self.assertEqual(decoded.shape, (5, 10))
        actions = np.zeros((50, 80), dtype=np.float32)
        mask = np.zeros_like(actions, dtype=bool)
        mask[:5, :10] = True
        encoded_action = encode_actions(actions, mask, stats)
        self.assertTrue((encoded_action[mask] == -1).all())
        self.assertFalse(encoded_action[~mask].any())
        np.testing.assert_allclose(decode_prefix(encoded_action, profile, stats), 0.)
        from src.trajectory import PolicyObservation
        job = OpenJob.from_dict(copy.deepcopy(self.job))
        observation = PolicyObservation.from_frame(job, *Physics().reset(job))
        encoded = encode(observation, profile, stats)
        self.assertFalse(encoded["image_masks"]["left_wrist_0_rgb"])
        self.assertTrue(encoded["image_masks"]["right_wrist_0_rgb"])
        del profile["views"]["wrist"]
        self.assertFalse(encode(observation, profile, stats)["image_masks"]["right_wrist_0_rgb"])
