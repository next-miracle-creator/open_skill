#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" != build ]]; then
  printf '%s\n' 'Usage: tools/docker_isaacsim.sh build [DOCKER BUILD OPTIONS]' >&2
  exit 2
fi
shift

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
exec docker build -f "$repo_dir/Dockerfile.isaac" \
  -t "${OPEN_SKILL_ISAAC_IMAGE:-open-skill:isaac-5.1}" "$@" "$repo_dir"
