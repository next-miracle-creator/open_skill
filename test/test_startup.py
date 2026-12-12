"""Distribution checks that must work without installed data or a network."""
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from src.trajectory import sync_options
from tools import open_data


class StartupTest(unittest.TestCase):
    def test_plan_is_read_only(self):
        with TemporaryDirectory() as directory:
            root = Path(directory) / "empty"
            out = io.StringIO()
            with patch.dict(os.environ, DATASET_DIR=str(root), OPENPI_DATA_HOME=str(root / "cache")), \
                    patch("sys.argv", ["open_data", "sources", "--plan", "locomanilab_dex3", "tokenizer"]), \
                    patch.object(open_data, "download", side_effect=AssertionError), redirect_stdout(out):
                self.assertEqual(open_data.main(), 0)
            self.assertIn(str(root / "LocoManiLab/demos"), out.getvalue())
            self.assertIn(str(root / "cache"), out.getvalue())
            self.assertFalse(root.exists())

    def test_ffmpeg_timestamp_options(self):
        with patch("src.trajectory.subprocess.check_output", return_value="-vsync"):
            self.assertEqual(sync_options("legacy-test"), ("-vsync", "0"))
        with patch("src.trajectory.subprocess.check_output", return_value="-fps_mode"):
            self.assertEqual(sync_options("current-test"), ("-fps_mode", "passthrough"))
