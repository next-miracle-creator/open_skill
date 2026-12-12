#!/usr/bin/env bash
set -euo pipefail

if [[ "${1:-}" != build ]]; then
  printf '%s\n' 'Usage: tools/docker.sh build [DOCKER BUILD OPTIONS]' >&2
  exit 2
fi
shift

repo_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
exec docker build -t "${OPEN_SKILL_IMAGE:-open-skill:openpi}" "$@" "$repo_dir"
