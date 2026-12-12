"""Check source assets and publish verified OPEN training trajectories."""

import argparse
import base64
import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import tomllib

from src.artifacts import digest, release, safe_path, verify
from src.dataset import TrainingEpisode, check_records, read_shards
from src.deployment import CONFIG
from src.isaac_robot import dataset_root


def matches(path, entry, verify_hash):
    if not path.is_file() or path.stat().st_size != entry["bytes"]:
        return False
    if not verify_hash:
        return True
    algorithm = entry.get("digest_type", "sha1")
    if algorithm == "crc32c":
        try:
            import google_crc32c
        except ImportError as error:
            raise ValueError("install google-crc32c to verify pi05_base") from error
        result = google_crc32c.Checksum()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1 << 20), b""):
                result.update(chunk)
        return result.digest() == base64.b64decode(entry["digest"])
    return digest(path, algorithm) == (entry.get("digest") or entry["sha1"])


def download(path, entry):
    url = entry["url"]
    if not url.startswith("https://"):
        raise ValueError(f"expected an HTTPS release URL: {url}")
    if url.startswith("https://utexas.box.com/s/"):
        key = url.rsplit("/", 1)[1]
        url = f"https://utexas.app.box.com/public/static/{key}.tar"
    path.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".download-", dir=path.parent) as temporary:
        pending = Path(temporary) / path.name
        subprocess.run(["curl", "--fail", "--location", "--retry", "2", "--output", str(pending), url],
                       check=True)
        if not matches(pending, entry, True):
            raise ValueError(f"downloaded file failed the release checksum: {path}")
        pending.replace(path)


def source_groups(name, spec):
    """Resolve manifests with the same destination rules for planning and downloading."""
    if name == "tokenizer":
        cache = Path(os.environ.get("OPENPI_DATA_HOME", CONFIG.parent / ".venv/openpi-cache"))
        yield "config/sources.toml", cache.expanduser().resolve(), [spec]
    elif name == "pi05_base":
        items = json.loads((CONFIG.parent / spec["manifest"]).read_text())
        entries = [
            {"path": item["name"].removeprefix("checkpoints/pi05_base/"),
             "bytes": int(item["size"]), "digest_type": "crc32c", "digest": item["crc32c"],
             "url": f"https://storage.googleapis.com/openpi-assets/{item['name']}?generation={item['generation']}"}
            for item in items
        ]
        yield spec["manifest"], CONFIG.parent / "checkpoints/pi05_base", entries
    else:
        paths = [spec["data_manifest"], *spec.get("additional_data_manifests", [])]
        for relative, index in zip(paths, spec["indices"], strict=True):
            root = safe_path(dataset_root(), relative).parent
            yield relative, root, json.loads((CONFIG / "manifests" / index).read_text())


def sources(args):
    with (CONFIG / "sources.toml").open("rb") as file:
        config = tomllib.load(file)
    datasets = [name for name, spec in config.items() if "data_manifest" in spec]
    available = [*datasets, "pi05_base", "tokenizer"]
    names = args.names or (available if args.plan else datasets)
    for name in names:
        if name not in available:
            raise ValueError(f"unknown source {name}; available: {', '.join(available)}")
    failures = 0
    for name in names:
        for manifest, root, entries in source_groups(name, config[name]):
            if args.manifests:
                print(manifest)
                continue
            missing = []
            for entry in entries:
                path = safe_path(root, entry["path"])
                if matches(path, entry, args.hash):
                    continue
                if args.download:
                    download(path, entry)
                else:
                    missing.append(entry)
            if args.plan:
                total = sum(e["bytes"] for e in entries)
                needed = sum(e["bytes"] for e in missing)
                print(f"{name:22} {len(entries):5} files  {total / 2**20:9.1f} MiB  "
                      f"need {needed / 2**20:9.1f} MiB ({len(missing)} files)  {root}")
                continue
            failures += len(missing)
            print(json.dumps({"source": name, "manifest": manifest, "files": len(entries),
                              "mismatches": len(missing), "examples": [e["path"] for e in missing[:5]]}))
    return bool(failures)


def verify_snapshot(roots):
    for root in roots:
        verify(root, "dataset.json")
    items = read_shards(roots)
    counts = {}
    for root, record in items:
        key = (record.get("profile") or {}).get("id", record["robot"]), record["task"], record["split"]
        if key not in counts:
            TrainingEpisode(root, record)
        counts[key] = counts.get(key, 0) + 1
    print(json.dumps({"snapshots": len(roots), "episodes": len(items),
                      "groups": {"/".join(key): value for key, value in sorted(counts.items())}}))


def convert(episode, target, split):
    import numpy as np

    target.mkdir()
    for name in ("commands.npz", "result.json"):
        shutil.copy2(episode.directory / name, target / name)
    (target / "job.json").write_text(json.dumps(episode.job.recorded(), indent=2) + "\n")
    cameras = {}
    for name in episode.job.profile.get("views", episode.job.cameras):
        camera = episode.job.cameras[name]
        filename = f"rgb.{name}.mp4"
        shutil.copy2(episode.directory / filename, target / filename)
        cameras[name] = {"file": filename, "size": camera.size}

    # Terminal observation has no action. The source RGB video keeps that frame
    # for inspection; steps.npz addresses only frames paired with commands.
    np.savez_compressed(
        target / "steps.npz",
        frame_index=np.arange(episode.steps),
        timestamp=np.asarray([frame["timestamp"] for frame in episode.frames[:-1]]),
        action=episode.actions,
        root_orientation_wxyz=episode.state["root_pose"][:-1, 3:],
        **{key: episode.state[key][:-1] for key in ("joint_position", "joint_velocity")},
    )
    return {
        "profile": episode.job.profile,
        "episode": target.name, "split": split, "task": episode.job.task,
        "robot": episode.job.robot.model, "instruction": episode.job.instruction,
        "fps": episode.fps, "steps": episode.steps, "cameras": cameras,
        "state_joints": episode.joint_names, "action_mode": episode.action_mode,
        "action_width": episode.actions.shape[1], "native_channels": episode.job.robot.channels,
    }


def publish(args):
    from src.trajectory import Episode

    episodes = [(split, path.resolve()) for split in ("train", "validation", "test")
                for path in getattr(args, split)]
    reviews = {}
    for manifest in args.review:
        for line in manifest.read_text().splitlines():
            row = json.loads(line)
            path = (manifest.parent / row["episode"]).resolve()
            if path in reviews or row["approved"] is not True:
                raise ValueError(f"duplicate or unapproved episode: {path}")
            if row.get("replay"):
                row["replay"] = (manifest.parent / row["replay"]).resolve()
            reviews[path] = row
    if reviews:
        if episodes:
            raise ValueError("choose reviews or explicit split arguments")
        episodes = [(r["split"], path) for path, r in reviews.items()]
    if not episodes or len({path.name for _, path in episodes}) != len(episodes):
        raise ValueError("provide one or more episode directories with distinct IDs across splits")
    if Path(args.version).name != args.version or not args.version.startswith("isaac_open_"):
        raise ValueError("version must be one directory name beginning with isaac_open_")
    root = dataset_root() / "open_skill"
    final = root / args.version
    with release(final) as stage:
        records = []
        for split, path in episodes:
            episode = Episode(path)
            if episode.result["success"] is not True or episode.result["source"] != "controller":
                raise ValueError(f"{path}: expected a successful teacher demonstration")
            episode.check_media()
            record = convert(episode, stage / path.name, split)
            if reviews:
                if not episode.job.profile or episode.job.profile["status"] == "reference":
                    raise ValueError(f"{path}: need a physical profile")
                row = reviews[path]
                attempt = json.loads((path / "attempt.json").read_text())
                if attempt["attempt_id"] != path.name or not row["review_id"]:
                    raise ValueError(f"{path}: missing review or inconsistent attempt")
                record.update({key: attempt[key] for key in (
                    "attempt_id", "job_id", "seed", "target", "parent_id", "door_family",
                    "house", "layout", "split")})
                if record["split"] != split:
                    raise ValueError(f"{path}: review changed assigned split")
                record["review_id"] = row["review_id"]
                if row.get("replay"):
                    from src.trajectory import compare_episodes
                    replica = Episode(row["replay"])
                    report = compare_episodes(episode, replica, replay=True)
                    if (replica.directory == path or replica.result["source"] != "replay"
                            or not report["same_terminal_outcome"] or not report["same_native_commands"]):
                        raise ValueError(f"{path}: replay mismatch")
                    record["replay_id"] = replica.directory.name
            records.append(record)
        check_records(records)
        data = {"format": 2 if reviews else 1, "episodes": records}
        (stage / "dataset.json").write_text(json.dumps(data, indent=2) + "\n")
    print(final)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    source = modes.add_parser("sources", help="check or restore files from the pinned source manifests")
    source.add_argument("names", nargs="*")
    operation = source.add_mutually_exclusive_group()
    operation.add_argument("--plan", action="store_true", help="show local destinations and missing MiB without downloading")
    operation.add_argument("--manifests", action="store_true", help="print manifest paths")
    source.add_argument("--hash", action="store_true", help="also recompute release checksums")
    operation.add_argument("--download", action="store_true", help="fetch absent or mismatched files")
    check = modes.add_parser("check", help="validate a recorded episode and decode all its media")
    check.add_argument("episode", type=Path)
    comparison = modes.add_parser("compare", help="compare two attempts on the same job")
    comparison.add_argument("reference", type=Path)
    comparison.add_argument("candidate", type=Path)
    comparison.add_argument("--replay", action="store_true", help="also compare native commands exactly")
    conversion = modes.add_parser("publish", help="convert successful episodes and publish a data snapshot")
    conversion.add_argument("version")
    conversion.add_argument("--review", type=Path, action="append", default=[], help="approved JSONL manifest")
    for split in ("train", "validation", "test"):
        conversion.add_argument(f"--{split}", nargs="+", type=Path, default=[])
    verify = modes.add_parser("verify", help="verify a copied snapshot, including in a staging directory")
    verify.add_argument("snapshot", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        if args.mode == "sources":
            return sources(args)
        if args.mode == "publish":
            publish(args)
        elif args.mode == "verify":
            verify_snapshot(args.snapshot)
        elif args.mode == "check":
            from src.trajectory import Episode

            episode = Episode(args.episode)
            episode.check_media()
            print(json.dumps(episode.summary()))
        else:
            from src.trajectory import Episode, compare_episodes

            report = compare_episodes(Episode(args.reference), Episode(args.candidate), replay=args.replay)
            print(json.dumps(report, indent=2))
            if args.replay:
                return int(not (report["same_terminal_outcome"] and report["same_native_commands"]))
    except (OSError, ValueError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
