import unittest

import numpy as np

from conama_manipulation.policy.action_chunks import native_chunk, verify_reconstruction


class SourceActionMigrationTest(unittest.TestCase):
    def test_both_sonic_layouts_preserve_packets_across_chunks(self):
        packets = np.arange(57 * 78, dtype=np.float32).reshape(57, 78) / 100
        for layout in ("native80", "packed32"):
            with self.subTest(layout=layout):
                restored = verify_reconstruction(packets, layout)
                self.assertEqual(restored.tobytes(), packets.tobytes())

    def test_valid_zero_action_is_distinct_from_padding(self):
        actions, mask = native_chunk(np.zeros((3, 13), dtype=np.float32))
        self.assertEqual(actions.shape, (50, 80))
        self.assertFalse(actions.any())
        self.assertTrue(mask[:3, :13].all())
        self.assertEqual(mask.sum(), 39)


if __name__ == "__main__":
    unittest.main()
