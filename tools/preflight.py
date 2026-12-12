"""Inspect local inputs before starting an Isaac worker or transferring assets."""
import argparse
import json
import os
from pathlib import Path
import subprocess

from src.deployment import CONFIG, load_profile
from src.isaac_robot import OpenJob, dataset_root
from src.trajectory import ffmpeg, sync_options


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--job", type=Path, help="check this capture job and its client environment")
    parser.add_argument("--output", type=Path, default=Path("outputs"))
    args = parser.parse_args()
    if not args.job:
        for path in sorted((CONFIG / "robots").glob("*.toml")):
            spec = load_profile(path)
            asset = dataset_root() / spec["asset"]
            print(json.dumps({"profile": spec["id"], "status": spec["status"], "asset": str(asset),
                              "present": asset.is_file(), "pending": spec.get("pending")}))
        return
    job = OpenJob.load(args.job)
    errors = []
    for asset in [job.scene, *(a.usd for a in job.assets)]:
        if "://" not in asset and not Path(asset).is_file():
            errors.append(f"missing {asset}")
    if job.profile.get("status") == "reference":
        errors.append("reference asset needs a physical deployment")
    if any(any(n % 2 for n in camera.size) for camera in job.cameras.values()):
        errors.append("yuv420p requires even image dimensions")
    parent = args.output.resolve()
    while not parent.exists():
        parent = parent.parent
    if not parent.is_dir() or not os.access(parent, os.W_OK | os.X_OK):
        errors.append(f"output parent is not writable: {parent}")
    try:
        executable = ffmpeg()
        sync_options(executable)
        available = subprocess.check_output([executable, "-hide_banner", "-encoders"], text=True)
        if " libx264 " not in available:
            errors.append("missing libx264")
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        errors.append(str(error))
    print(json.dumps({"job": str(args.job), "profile": job.profile.get("id"), "issues": errors}))
    return int(bool(errors))


if __name__ == "__main__":
    raise SystemExit(main())
