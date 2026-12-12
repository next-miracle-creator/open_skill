"""OpenPI model setup for shared, mode-conditioned 80-D OPEN actions."""
import argparse
import dataclasses
import json
import math
from pathlib import Path

from .deployment import CONFIG, read_config

from flax import nnx
import jax
import numpy as np
from openpi.models.pi0_config import Pi0Config
from openpi.shared import array_typing as at
from openpi.shared.nnx_utils import PathRegex
from openpi.training.weight_loaders import CheckpointWeightLoader


def model_config():
    config = read_config(CONFIG / "pi05.toml")
    return Pi0Config(pi05=True, **{k: config[k] for k in (
        "action_dim", "action_horizon", "paligemma_variant", "action_expert_variant")})


def trainable_parameters():
    return nnx.Any(PathRegex(".*lora.*"), PathRegex("action_(in|out)_proj/.*"))


@dataclasses.dataclass(frozen=True)
class SharedOpenWeightLoader:
    """Preserve existing action axes and let the shared optimizer learn the added ones."""
    params_path: str

    def load(self, params):
        values = CheckpointWeightLoader(self.params_path).load(params)
        for layer, field, axis in (("action_in_proj", "kernel", 0), ("action_out_proj", "kernel", 1),
                                   ("action_out_proj", "bias", 0)):
            source = values[layer][field]
            target = params[layer][field]
            if source.shape[axis] != 32 or target.shape[axis] != 80:
                raise ValueError(f"Unexpected source/target action width in {layer}/{field}")
            padding = [(0, 48) if i == axis else (0, 0) for i in range(source.ndim)]
            values[layer][field] = np.pad(source, padding)
        at.check_pytree_equality(expected=params, got=values, check_shapes=True, check_dtypes=True)
        return values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--params", type=Path, required=True, help="Official pi05_base params directory")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    config = model_config()
    params = nnx.state(nnx.eval_shape(config.create, jax.random.key(0)), nnx.Param)
    loaded = SharedOpenWeightLoader(str(args.params.resolve(strict=True))).load(params.to_pure_dict())
    leaves = jax.tree.leaves(loaded)
    ready = [v for v in leaves if not isinstance(v, jax.ShapeDtypeStruct)]
    trainable = params.filter(trainable_parameters()).flat_state()
    shapes = {key: {field: list(array.shape) for field, array in loaded[key].items()}
              for key in ("action_in_proj", "action_out_proj")}
    assert np.all(loaded["action_in_proj"]["kernel"][32:] == 0)
    assert np.all(loaded["action_out_proj"]["kernel"][:, 32:] == 0)
    assert np.all(loaded["action_out_proj"]["bias"][32:] == 0)
    record = {"base_checkpoint": "pi05_base", "action_horizon": 50, "action_dim": 80,
              "restored_and_shape_checked_arrays": len(ready), "fresh_lora_arrays": len(leaves) - len(ready),
              "trainable_parameter_count": sum(math.prod(v.value.shape) for v in trainable.values()),
              "action_projections": shapes, "evidence": "base load and parameter filter; no optimizer step"}
    args.output.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record))


if __name__ == "__main__":
    main()
