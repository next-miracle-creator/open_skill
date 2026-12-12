#!/usr/bin/env bash
set -euo pipefail

image=${OPEN_SKILL_ISAAC_IMAGE:-open-skill:isaac-5.1}
case "${1:-}" in
  build)
    shift
    root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
    exec docker build -f "$root/Dockerfile.isaac" -t "$image" "$@" "$root"
    ;;
  run)
    : "${REPO_DIR:?Set REPO_DIR to the absolute open_skill path}" "${DATASET_DIR:?Set DATASET_DIR}"
    [[ ${ACCEPT_EULA:-} == Y ]] || { echo "After accepting NVIDIA's license, set ACCEPT_EULA=Y." >&2; exit 2; }
    exec docker run -it --init --name open-skill-isaacsim --shm-size 8g \
      --runtime=nvidia --gpus all --user "isaac-sim:$(id -g)" --entrypoint /bin/bash \
      --mount "type=bind,src=$REPO_DIR,dst=$REPO_DIR" \
      --mount "type=bind,src=$DATASET_DIR,dst=$DATASET_DIR" \
      -e REPO_DIR -e DATASET_DIR -e ACCEPT_EULA=Y -e NVIDIA_DRIVER_CAPABILITIES=all "$image"
    ;;
  *) echo "Usage: tools/docker_isaacsim.sh build [DOCKER BUILD OPTIONS] | run" >&2; exit 2 ;;
esac
