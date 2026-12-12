"""Unpack the original two-task LeRobot releases and exercise the pinned OpenPI data reader."""
import argparse
import json
from pathlib import Path
import tarfile
import tempfile

def unpack(archive):
    directory = archive.parent/"lerobot"
    if directory.is_dir():
        return directory
    with tempfile.TemporaryDirectory(prefix=".extract-", dir=archive.parent) as stage:
        with tarfile.open(archive, "r:") as tar:
            for member in tar:
                name = Path(member.name)
                if (not name.parts or name.parts[0] != "lerobot" or ".." in name.parts
                        or not (member.isdir() or member.isfile())):
                    raise ValueError(f"Unexpected archive member {name}")
                tar.extract(member, stage, filter="data")
        (Path(stage)/"lerobot").rename(directory)
    return directory


def check(directory, native):
    import cv2
    import numpy as np
    import pyarrow.parquet as pq

    info = json.loads((directory/"meta/info.json").read_text())
    episodes = [json.loads(s) for s in (directory/"meta/episodes.jsonl").read_text().splitlines()]
    cameras = [k for k,v in info["features"].items() if v["dtype"] == "video"]
    frames = 0
    for ep in episodes:
        idx = ep["episode_index"]
        fmt = {"episode_chunk": idx//info["chunks_size"], "episode_index":idx}
        frames_ep = pq.read_metadata(directory/info["data_path"].format(**fmt)).num_rows
        if frames_ep != ep["length"]:
            raise ValueError(f"Episode length mismatch in {directory}, {idx}")
        frames += frames_ep
        for camera in cameras:
            path = directory/info["video_path"].format(**fmt, video_key=camera)
            if not path.is_file():
                raise FileNotFoundError(path)
            if ep is episodes[0] or ep is episodes[-1]:
                player = cv2.VideoCapture(str(path))
                try:
                    if not player.read()[0]:
                        raise ValueError(f"Could not decode {path}")
                finally:
                    player.release()
    if len(episodes) != info["total_episodes"] or frames != info["total_frames"]:
        raise ValueError(f"Dataset metadata mismatch in {directory}")
    row = {"path":str(directory), "episodes":len(episodes), "frames":frames,
           "hz":info["fps"], "robot_type":info.get("robot_type"), "cameras":cameras,
           "videos":len(episodes)*len(cameras)}
    if native:
        # Import config first because the pinned OpenPI fork has a circular dataset/config import.
        from openpi.training import config
        from openpi.groot_utils.groot_openpi_dataset import GrootOpenpiSingleDataset
        ds = GrootOpenpiSingleDataset({"path":str(directory), "filter_key":None}, action_horizon=50)
        for i in (0,len(ds)//2,len(ds)-1):
            sample = ds[i]
            if (sample["observation/state"].shape != (16,) or sample["actions"].shape != (50,12)
                    or not np.isfinite(sample["actions"]).all() or not np.isfinite(sample["observation/state"]).all()
                    or not sample["prompt"]):
                raise ValueError(f"Incompatible OpenPI training sample {i}")
            for view in ("observation/image","observation/right_image","observation/wrist_image"):
                if sample[view].ndim != 3 or sample[view].shape[-1] != 3:
                    raise ValueError(f"RGB input missing in {view}")
        row.update(openpi_reader_samples=3, action_horizon=50, action_dim=12, state_dim=16)
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="+", type=Path, help="LeRobot tar archives or directories")
    parser.add_argument("--foreign", action="store_true", help="Audit native storage only, for a different action protocol")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for src in args.sources:
        directory = unpack(src.resolve()) if src.is_file() else src.resolve()
        rows.append(check(directory, native=not args.foreign))
    args.output.write_text(json.dumps(rows,indent=2)+"\n")


if __name__ == "__main__":
    main()
