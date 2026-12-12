"""Summarize autonomous batch attempts or publish frozen same-door trials."""
import argparse
import json
from pathlib import Path
import shutil

from src.artifacts import identifier, release, verify
from src.bridge import outcome, summarize, validate
from src.isaac_robot import dataset_root


def read_attempts(directories, exceptions):
    attempts = {}
    for path in exceptions:
        for line in path.read_text().splitlines():
            row = json.loads(line)
            if row["outcome"] not in ("interrupted", "unknown", "no_handoff") or not row["reason"]:
                raise ValueError("exceptions need a non-label outcome and reason")
            key = identifier(row["attempt_id"])
            if key in attempts:
                raise ValueError(f"duplicate exception: {key}")
            attempts[key] = (row, None)
    for root in directories:
        if not root.is_dir():
            raise FileNotFoundError(root)
        for file in sorted(root.glob("*/attempt.json")):
            directory = file.parent
            if not (directory / "result.json").is_file() and directory.name in attempts:
                continue
            row = outcome(directory)
            key = row["attempt_id"]
            if key != directory.name or key in attempts:
                raise ValueError(f"inconsistent or duplicate attempt: {key}")
            attempts[key] = (row, directory)
    return list(attempts.values())


def publish(version, attempts):
    if not identifier(version).startswith("handoff_open_"):
        raise ValueError("version must start with handoff_open_")
    rows = [row for row, _ in attempts]
    validate(rows, bridge=True)
    target = dataset_root() / "open_skill" / version
    with release(target) as stage:
        for row, directory in attempts:
            if directory is not None:
                name = f"{row['attempt_id']}.mp4"
                shutil.copyfile(directory / "rgb.main.mp4", stage / name)
                row["endpoint_video"] = name
        data = {"format": 1, "attempts": rows}
        (stage / "handoff.json").write_text(json.dumps(data, indent=2, allow_nan=False) + "\n")
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="mode", required=True)
    for action in ("summary", "publish"):
        cmd = sub.add_parser(action)
        if action == "publish":
            cmd.add_argument("version")
        cmd.add_argument("runs", type=Path, nargs="+")
        cmd.add_argument("--exceptions", type=Path, action="append", default=[])
    sub.add_parser("verify").add_argument("snapshot", type=Path)
    args = parser.parse_args()
    if args.mode == "verify":
        rows = verify(args.snapshot, "handoff.json")["attempts"]
        validate(rows, bridge=True)
    else:
        attempts = read_attempts(args.runs, args.exceptions)
        rows = [row for row, _ in attempts]
        if args.mode == "publish":
            print(publish(args.version, attempts))
    for result in summarize(rows):
        print(json.dumps(result))


if __name__ == "__main__":
    main()
