"""Serve a RoboCasa π0.5 checkpoint using its own normalization and native action protocol."""

import argparse
from dataclasses import replace
import hashlib
import logging
from pathlib import Path

PROFILES = {
    "human300": ("pi05_pretrain_human300", "robocasa/robocasa365_checkpoints",
                 "c484448aba1a9b60a04c9b0ca117241518ea69f3",
                 "4aed1af411bd0e0f49d2b0e6d6832b11b8682917231a07173fbc30fd493bbdee"),
    "atomic65": ("pi05_atomic65_50k", "ducido/pi05_atomic65_50k",
                 "7b4e1bd42038bab959a215418a7bd1e012b14b84",
                 "a34cc0860a0c90ed9a0f4ad2f12f45b682235ac6cf51e017688032bd00d406da"),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--policy", choices=PROFILES, required=True)
    parser.add_argument("--checkpoint", type=Path, required=True)
    args = parser.parse_args()
    checkpoint = args.checkpoint.resolve(strict=True)
    name, repo, revision, expected_stats = PROFILES[args.policy]
    metadata = {
        "checkpoint": checkpoint.name,
        "config": name,
        "source": repo,
        "revision": revision,
        "inference_protocol": "RoboCasa-PandaOmron",
    }
    stats = hashlib.sha256((checkpoint / "assets/norm_stats.json").read_bytes()).hexdigest()
    if stats != expected_stats:
        raise ValueError(f"Unexpected normalization statistics for {name}")
    metadata["norm_stats_sha256"] = stats
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")

    import jax
    from openpi.policies.policy_config import create_trained_policy
    from openpi.serving.websocket_policy_server import WebsocketPolicyServer
    from openpi.training.config import get_config

    config = get_config("pi05_pretrain_human300")
    # Use checkpoint normalization for inference. The training config otherwise
    # tries to recompute missing statistics from all Human300 demo directories.
    config = replace(config, name=metadata["config"], data=replace(config.data, data_dirs=()))
    logging.info("JAX devices: %s", jax.devices())
    logging.info("Loading %s from %s", config.name, checkpoint)
    policy = create_trained_policy(config, checkpoint)
    metadata = {**policy.metadata, **metadata}
    WebsocketPolicyServer(
        policy=policy,
        host="127.0.0.1",
        port=args.port,
        metadata=metadata,
    ).serve_forever()


if __name__ == "__main__":
    main()
