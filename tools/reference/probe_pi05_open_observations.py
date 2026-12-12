"""Run the same pi05_base instance on recorded Fetch and G1 fridge observations.

This is an input compatibility probe. Its normalized model outputs have no
deployment action decoder. No control commands are sent.
"""
import argparse
import dataclasses
import hashlib
import json
from pathlib import Path

import av
import h5py
import jax
import jax.numpy as jnp
import numpy as np
import pyarrow.parquet as pq
from openpi.models import model, pi0_config
from openpi.models.tokenizer import PaligemmaTokenizer
from openpi.shared.nnx_utils import module_jit
from openpi_client.image_tools import resize_with_pad


EPISODE = 1


def fetch_observation(path):
    with h5py.File(path, "r") as data:
        obs = data[f"traj_{EPISODE}/obs"]
        head = obs["sensor_data/fetch_head/rgb"][0]
        hand = obs["sensor_data/fetch_hand/rgb"][0]
        pose = obs["extra/tcp_pose_wrt_base"][0]
    return [head, hand, None], [pose], "Fetch, single gripper pose in base frame"


def g1_observation(directory):
    episode = f"episode_{EPISODE:06d}"
    video = directory / f"videos/chunk-000/observation.images.ego_view/{episode}.mp4"
    with av.open(str(video)) as stream:
        ego = next(stream.decode(video=0)).to_ndarray(format="rgb24")
    table = pq.read_table(directory / f"data/chunk-000/{episode}.parquet",
                          columns=["timestamp", "observation.eef_state"])
    assert table["timestamp"][0].as_py() == 0
    left, right = np.asarray(table["observation.eef_state"][0].as_py()).reshape(2, 7)
    return [ego, None, None], [left, right], "G1 Dex3, left and right wrists in pelvis frame"


def prepare(sample, tokenizer, config):
    images, poses, description = sample
    # Probe units only. Body-to-endpoint XYZ in metres divided by 2, followed
    # by WXYZ. Source frames and endpoint identities are explicit in the prompt.
    # The trained deployment adapter will need calibrated TCPs and norm stats.
    state = np.asarray(poses, dtype=np.float32).copy()
    state[:, :3] /= 2
    assert np.isfinite(state).all() and np.all(np.abs(state) <= 1)
    state = state.ravel()
    prompt = f"Open the fridge. {description}."
    tokens, token_mask = tokenizer.tokenize(prompt, state)
    assert token_mask.sum() < config.max_token_len
    slots = dict(zip(model.IMAGE_KEYS, images, strict=True))
    rgb = {key: (resize_with_pad(value, 224, 224) if value is not None
                 else np.zeros((224, 224, 3), dtype=np.uint8))
           for key, value in slots.items()}
    masks = {key: value is not None for key, value in slots.items()}
    obs = model.Observation.from_dict({
        "image": {key: value[None] for key, value in rgb.items()},
        "image_mask": {key: np.array([value]) for key, value in masks.items()},
        "state": np.pad(state, (0, config.action_dim - len(state)))[None],
        "tokenized_prompt": tokens[None], "tokenized_prompt_mask": token_mask[None],
    })
    return obs, {"episode": EPISODE, "frame": 0, "prompt": prompt, "image_mask": masks,
                 "source_image_shapes": [list(v.shape) if v is not None else None for v in images],
                 "tokenized_state_values": len(state), "nonpadding_tokens": int(token_mask.sum())}


def verify_mixed_batch(sample_actions, observations, config):
    """Changing pixels in disabled slots must leave every row's actions intact."""
    batch = jax.tree.map(lambda *leaves: jnp.concatenate(leaves, axis=0),
                         *(obs for obs, _ in observations))
    changed_images = {
        key: jnp.where(batch.image_masks[key][:, None, None, None], value, 0.625)
        for key, value in batch.images.items()
    }
    changed = dataclasses.replace(batch, images=changed_images)
    key = jax.random.key(17)
    first = np.asarray(sample_actions(key, batch))
    second = np.asarray(sample_actions(key, changed))
    expected = (len(observations), config.action_horizon, config.action_dim)
    if first.shape != expected or second.shape != expected:
        raise ValueError(f"Expected mixed policy output shape {expected}")
    if not np.isfinite(first).all() or not np.isfinite(second).all():
        raise ValueError("Mixed policy output contains nonfinite actions")
    deltas = np.abs(first - second).reshape(len(observations), -1).max(axis=1)
    if np.any(deltas > 1e-4):
        raise ValueError(f"Masked pixels changed actions by {deltas}")
    return {
        "action_shape": list(first.shape),
        "seed": 17,
        "masked_replacement": 0.625,
        "max_abs_action_delta": deltas.tolist(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch-h5", type=Path, required=True)
    parser.add_argument("--g1-dataset", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--mixed-batch", action="store_true",
                        help="Also verify action invariance to masked image slots in a mixed batch")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = pi0_config.Pi0Config(pi05=True)
    tokenizer = PaligemmaTokenizer(config.max_token_len)
    samples = (fetch_observation(args.fetch_h5), g1_observation(args.g1_dataset))
    observations = [prepare(sample, tokenizer, config) for sample in samples]
    checkpoint = args.checkpoint
    print("Loading pi05_base once", flush=True)
    policy = config.load(model.restore_params(checkpoint / "params", dtype=jnp.bfloat16))
    policy.eval()
    sample_actions = module_jit(policy.sample_actions)
    records = []
    for obs, record in observations:
        print(record["prompt"], flush=True)
        chunk = np.asarray(sample_actions(jax.random.key(0), obs))
        assert chunk.shape == (1, config.action_horizon, config.action_dim) and np.isfinite(chunk).all()
        record.update(action_chunk_shape=list(chunk.shape), all_finite=True,
                      chunk_sha256=hashlib.sha256(chunk.tobytes()).hexdigest())
        records.append(record)
    report = {
        "checkpoint": "pi05_base", "device": str(jax.devices()[0]),
        "release_manifest_sha256": hashlib.sha256((checkpoint / "google-release.json").read_bytes()).hexdigest(),
        "flow_steps": 10, "observations": records, "evidence": "offline forward only; no actions executed",
    }
    if args.mixed_batch:
        report["mixed_batch"] = verify_mixed_batch(sample_actions, observations, config)
    args.output.write_text(json.dumps(report, indent=2) + "\n")
    print(args.output, flush=True)


if __name__ == "__main__":
    main()
