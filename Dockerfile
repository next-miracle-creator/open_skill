# syntax=docker/dockerfile:1
FROM nvidia/cuda:12.2.2-cudnn8-runtime-ubuntu22.04@sha256:2d913b09e6be8387e1a10976933642c73c840c0b735f0bf3c28d97fc9bc422e0
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

# Keep these source versions aligned with config/sources.toml.
ARG OPENPI_REVISION=ca4c6d710db75e276bc7c866a57bd7e4aee5b6e8
ARG ROBOCASA_RELEASE=v1.0
ARG PYTHON_VERSION=3.11.18

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git git-lfs build-essential ffmpeg libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

ENV UV_PROJECT_ENVIRONMENT=/opt/openpi-venv \
    UV_PYTHON_INSTALL_DIR=/opt/uv-python \
    UV_LINK_MODE=copy \
    GIT_LFS_SKIP_SMUDGE=1
# Install the pinned dependencies and packages from a temporary checkout.
RUN --mount=type=cache,target=/root/.cache/uv \
    openpi_source="$(mktemp -d)" \
    && (cd "$openpi_source" \
        && git init \
        && git fetch --depth 1 https://github.com/robocasa-benchmark/openpi.git "$OPENPI_REVISION" \
        && git checkout --detach "$OPENPI_REVISION" \
        && uv sync --frozen --no-dev --no-editable --python "$PYTHON_VERSION") \
    && rm -rf "$openpi_source"

# The pinned OpenPI fork imports pytest from its PyTorch model module.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv pip install --python "$UV_PROJECT_ENVIRONMENT/bin/python" pytest==8.3.5

# The OpenPI fork imports RoboCasa's dataset modules in its training config.
RUN git clone --depth 1 --branch "$ROBOCASA_RELEASE" https://github.com/robocasa/robocasa.git /tmp/robocasa \
    && mkdir -p /opt/robocasa-policy-data/robocasa/utils \
    && cp /tmp/robocasa/robocasa/macros.py /opt/robocasa-policy-data/robocasa/ \
    && cp -r /tmp/robocasa/robocasa/utils/dataset_registry.py /tmp/robocasa/robocasa/utils/dataset_registry_utils.py \
        /tmp/robocasa/robocasa/utils/groot_utils /opt/robocasa-policy-data/robocasa/utils/ \
    && touch /opt/robocasa-policy-data/robocasa/__init__.py /opt/robocasa-policy-data/robocasa/macros_private.py \
    && rm -rf /tmp/robocasa

ENV PATH="/opt/openpi-venv/bin:${PATH}" \
    PYTHONPATH=/opt/robocasa-policy-data \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    XLA_PYTHON_CLIENT_PREALLOCATE=false

LABEL org.opencontainers.image.title="open_skill OpenPI" \
    org.opencontainers.image.description="Shared environment for OPEN skill training and policy inference" \
    io.conama.openpi.revision="${OPENPI_REVISION}"

WORKDIR /
CMD ["bash"]
