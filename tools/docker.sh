#!/usr/bin/env bash
set -euo pipefail

image=${OPEN_SKILL_IMAGE:-open-skill:openpi}
case "${1:-}" in
  build)
    shift
    root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
    exec docker build -t "$image" "$@" "$root"
    ;;
  run)
    : "${REPO_DIR:?Set REPO_DIR to the absolute open_skill path}" "${DATASET_DIR:?Set DATASET_DIR}"
    exec docker run -it --init --name open-skill-openpi --shm-size 8g \
      --gpus "${OPEN_SKILL_GPUS:-device=0}" --user "$(id -u):$(id -g)" \
      --mount "type=bind,src=$REPO_DIR,dst=$REPO_DIR" \
      --mount "type=bind,src=$DATASET_DIR,dst=$DATASET_DIR" \
      -e REPO_DIR -e DATASET_DIR -e HOME=/tmp \
      -e "OPENPI_DATA_HOME=$REPO_DIR/.venv/openpi-cache" "$image"
    ;;
  *) echo "Usage: tools/docker.sh build [DOCKER BUILD OPTIONS] | run" >&2; exit 2 ;;
esac
