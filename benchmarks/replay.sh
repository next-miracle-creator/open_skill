#!/usr/bin/env bash
set -euo pipefail

script_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
mode="${1:-}"
case "$mode" in
    fetch|g1) shift ;;
    *) printf 'Usage: bash %s {fetch|g1} --output NEW_DIRECTORY [arguments]\n' "$0" >&2; exit 2 ;;
esac
assets="${CONAMA_MANIP_ASSETS:?Set CONAMA_MANIP_ASSETS to the prepared asset workspace}"
runtime="$assets/shared-open-runtime"
sources="$runtime/sources"
package="$script_dir/../src"
python="$assets/openpi-env/bin/python"
export PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1

case "$mode" in
    fetch)
        export MS_ASSET_DIR="$runtime/maniskill/data"
        export PYTHONPATH="$package:$runtime/fetch-deps:$sources/mani-skill-min:$sources/mshab-e9ff3d23496d38e4431c8d913e147ffa007f7f72"
        scene_data="$MS_ASSET_DIR/scene_datasets/replica_cad_dataset/rearrange"
        exec "$python" "$script_dir/mani_skill_hab/replay_fetch.py" \
            --data "$assets/open-data/fetch-ms-hab/open" \
            --task-plans "$scene_data/task_plans/set_table/open/train/fridge.json" \
            --spawn-data "$scene_data/spawn_data/set_table/open/train/spawn_data.pt" "$@"
        ;;
    g1)
        task="${G1_REPLAY_TASK:-IThorKitchenOpenFridge}"
        case "$task" in
            IThorKitchenOpenFridge) data="$assets/open-data/g1-dex3-scene13" ;;
            IThorKitchenOpenCabinet) data="$assets/open-data/g1-dex3-cabinet-scene13" ;;
            *) printf 'Unknown G1_REPLAY_TASK %s\n' "$task" >&2; exit 2 ;;
        esac
        sim="$sources/hbench-min"
        backend="$sources/g1_backend-25d262a56a6f034e679c0f4bc6be63585233ad20"
        export PYTHONPATH="$package:$runtime/g1-mujoco331:$runtime/g1-scipy115:$runtime/g1-deps:$sim:$sim/robosuite_src:$backend:$assets/client-deps"
        export MUJOCO_GL="${MUJOCO_GL:-egl}"
        # The upstream simulator updates a file in the shared scene cache.
        exec 9> "$runtime/g1-replay.lock"
        flock 9
        exec "$python" "$script_dir/locomanilab/replay_g1.py" \
            --data "$data" --task "$task" \
            --policy-config "$backend/checkpoints/sonic/v1_1/g1/policy.yaml" "$@"
        ;;
esac
