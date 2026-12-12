#!/usr/bin/env bash
set -euo pipefail

repo="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
env_dir="${OPEN_SKILL_ENV_DIR:-$repo/.venv}"
replay_dir="${OPEN_REPLAY_SDK_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/conama-open-replay}"
export DATASET_DIR="${DATASET_DIR:-/data0/dataset}"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1

mode="${1:-}"
if [[ -z "$mode" ]]; then
    printf 'Usage: %s {serve|robocasa|fetch|g1|g1-amo} [arguments]\n' "$0" >&2
    exit 2
fi
shift
cd "$repo"
case "$mode" in
    serve)
        export PYTHONPATH="$env_dir/policy-data"
        export OPENPI_DATA_HOME="${OPENPI_DATA_HOME:-$env_dir/openpi-cache}"
        export JAX_PLATFORMS="${JAX_PLATFORMS:-cuda}"
        export XLA_PYTHON_CLIENT_PREALLOCATE="${XLA_PYTHON_CLIENT_PREALLOCATE:-false}"
        exec "$env_dir/openpi/bin/python" -m tools.reference.serve_robocasa "$@"
        ;;
    robocasa)
        openpi="$env_dir/sources/openpi-ca4c6d710db75e276bc7c866a57bd7e4aee5b6e8"
        robosuite="$env_dir/sources/robosuite-5ce6643f3092639d08f7b0f90ed1c6a84f50552c"
        export PYTHONPATH="$env_dir/client-deps:$openpi/packages/openpi-client/src:$env_dir/sources/robocasa-1.0:$robosuite"
        export MUJOCO_GL="${MUJOCO_GL:-egl}"
        exec "$env_dir/robocasa/bin/python" -m tools.reference.evaluate_robocasa "$@"
        ;;
    fetch)
        export MS_ASSET_DIR="${MS_ASSET_DIR:-$DATASET_DIR/ManiSkill-HAB/assets/data}"
        export PYTHONPATH="$replay_dir/fetch-deps:$replay_dir/sources/mani-skill-min:$replay_dir/sources/mshab-e9ff3d23496d38e4431c8d913e147ffa007f7f72"
        exec "$env_dir/openpi/bin/python" -m tools.reference.replay_fetch "$@"
        ;;
    g1|g1-amo)
        sim="$replay_dir/sources/hbench-min"
        backend="$replay_dir/sources/g1_backend-25d262a56a6f034e679c0f4bc6be63585233ad20"
        export PYTHONPATH="$replay_dir/g1-mujoco331:$replay_dir/g1-scipy115:$replay_dir/g1-deps:$sim:$sim/robosuite_src:$backend:$env_dir/client-deps"
        export MUJOCO_GL="${MUJOCO_GL:-egl}"
        # The upstream simulator modifies a file in its scene cache.
        exec 9> "$replay_dir/g1-replay.lock"
        flock 9
        module=tools.reference.replay_g1
        [[ "$mode" != g1-amo ]] || module=tools.reference.probe_g1_amo_velocity
        exec "$env_dir/openpi/bin/python" -m "$module" "$@"
        ;;
    *)
        printf 'Unknown reference mode: %s\n' "$mode" >&2
        exit 2
        ;;
esac
