import unittest

import numpy as np

from src.hinge import hinged_tool_target
from src.isaac_robot import Camera, Door, OpenJob, RobotDeployment
from src.trajectory import PolicyObservation


class OpenSkillTest(unittest.TestCase):
    def test_hinge_rotates_the_pose_about_an_offset_world_axis(self):
        axis = np.array([0.0, 0.0, 2.0])
        axis.flags.writeable = False
        root_half = np.sqrt(0.5)
        start = [3, 2, 4, 1, 0, 0, 0]
        positive = hinged_tool_target(start, [2, 2, 3], axis, np.pi / 2)
        np.testing.assert_allclose(positive, [2, 3, 4, root_half, 0, 0, root_half], atol=1e-12)
        np.testing.assert_allclose(
            hinged_tool_target(positive, [2, 2, 3], axis, -np.pi / 2), start, atol=1e-12)

    def test_hinge_rejects_a_missing_axis(self):
        with self.assertRaisesRegex(ValueError, "nonzero axis"):
            hinged_tool_target([0, 0, 0, 1, 0, 0, 0], [0, 0, 0], [0, 0, 0], 0.1)

    def test_policy_observation_copies_deployable_fields_only(self):
        job = OpenJob("cabinet.usda", "OpenCabinet", "Open the left cabinet door.",
                      RobotDeployment("test", "/Robot", position_joints=("arm",)),
                      Door("/Door", "hinge", 0.0, 0.6),
                      {"main": Camera("/Camera", (2, 2))})
        metadata = {"joint_names": ["arm"], "timestamp": 0.05, "door_rad": 0.7, "success": True}
        arrays = {"rgb.main": np.zeros((2, 2, 3), dtype=np.uint8), "depth.main": np.ones((2, 2)),
                  "door_pose.handle": np.ones(7), "joint_position": np.array([0.1]),
                  "joint_velocity": np.array([0.2]), "root_pose": np.array([2, 3, 4, 1, 0, 0, 0])}
        observation = PolicyObservation.from_frame(job, metadata, arrays)
        self.assertEqual(set(vars(observation)), {"instruction", "timestamp", "rgb", "joint_names",
                                                  "joint_position", "joint_velocity", "root_orientation_wxyz"})
        self.assertEqual(set(observation.rgb), {"main"})
        self.assertEqual(observation.joint_names, ("arm",))
        np.testing.assert_array_equal(observation.root_orientation_wxyz, [1, 0, 0, 0])
        observation.joint_position[:] = 1
        observation.rgb["main"][:] = 1
        self.assertEqual(arrays["joint_position"][0], 0.1)
        self.assertFalse(arrays["rgb.main"].any())


if __name__ == "__main__":
    unittest.main()
