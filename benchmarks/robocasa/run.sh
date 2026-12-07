#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
mode="${1:-}"
case "$mode" in
    serve|rollout) shift ;;
    *) printf 'Usage: bash %s {serve|rollout} [arguments]\n' "$0" >&2; exit 2 ;;
esac
assets="${CONAMA_MANIP_ASSETS:?Set CONAMA_MANIP_ASSETS to the prepared asset workspace}"

export PYTHONDONTWRITEBYTECODE=1
export OPENBLAS_NUM_THREADS="${ROBOCASA_CPU_THREADS:-1}"
export OMP_NUM_THREADS="${ROBOCASA_CPU_THREADS:-1}"
case "$mode" in
    serve)
        export PYTHONPATH="$assets/policy-data"
        export OPENPI_DATA_HOME="$assets/openpi-cache"
        export JAX_PLATFORMS="${JAX_PLATFORMS:-cuda}"
        export XLA_PYTHON_CLIENT_PREALLOCATE="${XLA_PYTHON_CLIENT_PREALLOCATE:-false}"
        exec "$assets/openpi-env/bin/python" "$script_dir/serve.py" "$@"
        ;;
    rollout)
        openpi="$assets/sources/openpi-ca4c6d710db75e276bc7c866a57bd7e4aee5b6e8"
        robosuite="$assets/sources/robosuite-5ce6643f3092639d08f7b0f90ed1c6a84f50552c"
        export PYTHONPATH="$assets/client-deps:$openpi/packages/openpi-client/src:$assets/sources/robocasa-1.0:$robosuite"
        export MUJOCO_GL="${MUJOCO_GL:-egl}"
        exec "$assets/robocasa-env/bin/python" "$script_dir/rollout.py" "$@"
        ;;
esac
