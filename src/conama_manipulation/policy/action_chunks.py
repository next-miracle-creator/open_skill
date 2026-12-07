"""Map source controls to a shared 80-D action or to the stock 32-D comparison."""
import argparse
import json
from pathlib import Path

import numpy as np


CHUNK_SHAPE = (50, 32)
ROWS_PER_TICK = 3
MAX_TICKS = CHUNK_SHAPE[0] // ROWS_PER_TICK
PACKET_FIELDS = ("motion_token", "left_hand_joints", "right_hand_joints")


def native_chunk(commands):
    """Pad one source window; time and active command channels keep their order."""
    commands = np.asarray(commands, dtype=np.float32)
    if (commands.ndim != 2 or not 1 <= commands.shape[0] <= 50 or not 1 <= commands.shape[1] <= 80
            or not np.isfinite(commands).all()):
        raise ValueError("Expected 1..50 ticks with 1..80 finite native command values each")
    actions = np.zeros((50, 80), dtype=np.float32)
    valid = np.zeros_like(actions, dtype=bool)
    ticks, channels = commands.shape
    actions[:ticks, :channels] = commands
    valid[:ticks, :channels] = True
    return actions, valid


def pack_chunk(packets):
    """Pack 1..16 native 50 Hz ticks into one chunk and mark supervised entries."""
    packets = np.asarray(packets, dtype=np.float32)
    if (packets.ndim != 2 or packets.shape[1] != 78 or not 1 <= len(packets) <= MAX_TICKS
            or not np.isfinite(packets).all()):
        raise ValueError("Expected 1..16 finite packets of 64 motion and 7+7 hand values")
    actions = np.zeros(CHUNK_SHAPE, dtype=np.float32)
    valid = np.zeros(CHUNK_SHAPE, dtype=bool)
    rows = slice(0, ROWS_PER_TICK * len(packets))
    triples = actions[rows].reshape(-1, ROWS_PER_TICK, 32)
    triples[:, :2] = packets[:, :64].reshape(-1, 2, 32)
    triples[:, 2, :14] = packets[:, 64:]
    valid_rows = valid[rows].reshape(-1, ROWS_PER_TICK, 32)
    valid_rows[:, :2] = True
    valid_rows[:, 2, :14] = True
    return actions, valid


def unpack_chunk(actions, ticks):
    """Read a physical prefix. The profile specifies the number of ticks."""
    if np.shape(actions) != CHUNK_SHAPE or not 1 <= ticks <= MAX_TICKS:
        raise ValueError("Invalid SONIC chunk or physical prefix length")
    triples = np.asarray(actions)[:ROWS_PER_TICK * ticks].reshape(ticks, ROWS_PER_TICK, 32)
    packets = np.concatenate((triples[:, :2].reshape(ticks, 64), triples[:, 2, :14]), axis=1)
    if not np.isfinite(packets).all():
        raise ValueError("Nonfinite SONIC control value")
    return packets


def verify_reconstruction(packets, layout="packed32"):
    if packets.ndim != 2 or packets.shape[1] != 78 or len(packets) == 0 or packets.dtype != np.float32:
        raise ValueError("Expected nonempty float32 SONIC commands with 78 columns")
    restored = []
    if layout not in ("native80", "packed32"):
        raise ValueError(f"Unknown SONIC action layout: {layout}")
    ticks_per_chunk = 50 if layout == "native80" else MAX_TICKS
    for start in range(0, len(packets), ticks_per_chunk):
        source = packets[start:start + ticks_per_chunk]
        if layout == "native80":
            actions, valid = native_chunk(source)
            decoded = actions[:len(source), :78].copy()
        else:
            actions, valid = pack_chunk(source)
            decoded = unpack_chunk(actions, len(source))
        if valid.sum() != source.size or np.any(actions[~valid] != 0):
            raise ValueError("Inconsistent SONIC training mask")
        if decoded.tobytes() != source.tobytes():
            raise ValueError("Decoded packet differs from the source float32 command")
        restored.append(decoded)
    return np.concatenate(restored)


def main():
    import pyarrow.parquet as pq

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directories", nargs="+", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = {}
    columns = ("action.motion_token", "teleop.left_hand_joints", "teleop.right_hand_joints")
    for directory in args.directories:
        paths = sorted(directory.glob("data/chunk-*/episode_*.parquet"))
        expected = json.loads((directory / "meta/info.json").read_text())["total_episodes"]
        if not paths or len(paths) != expected:
            raise ValueError(f"Incomplete trajectory set in {directory}")
        ticks = 0
        for path in paths:
            table = pq.read_table(path, columns=list(columns))
            arrays = [np.asarray(table[column].to_pylist(), dtype=np.float32) for column in columns]
            packets = np.concatenate(arrays, axis=1)
            for layout in ("native80", "packed32"):
                verify_reconstruction(packets, layout)
            ticks += len(packets)
        report[directory.name] = {"episodes": len(paths), "ticks": ticks,
                                  "layouts_checked": ["native80", "packed32"], "float32_roundtrip_exact": True}
    args.output.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
