
# syntax=docker/dockerfile:1

# ---------------------------------------------------------
# Pinned build tool
# ---------------------------------------------------------
FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv-bin

# ---------------------------------------------------------
# Shared operating system
# ---------------------------------------------------------
FROM debian:13.8-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0 AS os-base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# ---------------------------------------------------------
# Python build environment
# ---------------------------------------------------------
FROM os-base AS builder

COPY --from=uv-bin /uv /usr/local/bin/uv

ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/root/.cache/uv

WORKDIR /app

RUN uv python install 3.12.16

COPY pyproject.toml uv.lock .python-version ./

# ---------------------------------------------------------
# Prepare Python for runtime-only execution
# ---------------------------------------------------------
FROM builder AS python-runtime

RUN /opt/python/cpython-3.12.16-linux-x86_64-gnu/bin/python3.12 \
        -m pip uninstall --break-system-packages -y pip \
    && /opt/python/cpython-3.12.16-linux-x86_64-gnu/bin/python3.12 \
        -I -c "import importlib.util; assert importlib.util.find_spec('pip') is None"

# ---------------------------------------------------------
# API dependency build
# ---------------------------------------------------------
FROM builder AS api-builder

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync \
        --locked \
        --no-default-groups \
        --extra cpu \
        --no-install-project \
        --no-editable

COPY README.md ./
COPY src/ ./src/

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync \
        --locked \
        --no-default-groups \
        --extra cpu \
        --no-editable

# ---------------------------------------------------------
# Frontend dependency build
# ---------------------------------------------------------
FROM builder AS frontend-builder

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync \
        --locked \
        --no-default-groups \
        --group demo \
        --no-install-project \
        --no-editable

COPY README.md ./
COPY src/ ./src/

RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync \
        --locked \
        --no-default-groups \
        --group demo \
        --no-editable

# ---------------------------------------------------------
# Minimal shared runtime
# ---------------------------------------------------------
FROM os-base AS runtime

COPY --from=python-runtime /opt/python /opt/python

RUN groupadd --gid 10001 payvision \
    && useradd \
        --uid 10001 \
        --gid 10001 \
        --create-home \
        --shell /usr/sbin/nologin \
        payvision

WORKDIR /app

ENV PATH="/app/.venv/bin:$PATH" \
    HOME=/home/payvision

# ---------------------------------------------------------
# API runtime
# ---------------------------------------------------------
FROM runtime AS api

COPY --from=api-builder /app/.venv /app/.venv
COPY config/logging.json ./config/logging.json

ENV PAYVISION_DEVICE=cpu \
    PAYVISION_ADAPTER_DIR=/models/adapter \
    HF_HOME=/home/payvision/.cache/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1 \
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2

RUN mkdir -p /models/adapter "$HF_HOME" \
    && chown -R payvision:payvision /home/payvision /models

USER payvision

EXPOSE 8000

CMD ["uvicorn", "payvision.api:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--log-config", "config/logging.json", "--no-access-log"]


# Self-contained, verified model deployment image.
# Model artifacts are supplied through named build contexts.
FROM api AS api-release

COPY --from=model_bundle --chown=0:0 \
    / /opt/payvision-release/

COPY --from=release_notices --chown=0:0 \
    /THIRD_PARTY_NOTICES.md /opt/payvision-notices/

COPY --from=release_notices --chown=0:0 \
    /licences/ /opt/payvision-notices/licences/

ENV PAYVISION_RELEASE_DIR=/opt/payvision-release \
    HF_HUB_OFFLINE=1 \
    TRANSFORMERS_OFFLINE=1

# Verify the packaged model using the non-root runtime user,
# without permitting network access during verification.
RUN --network=none python -c \
    "from pathlib import Path; from payvision.model_integrity import verify_model_release; verify_model_release(Path('/opt/payvision-release')); print('PASS: Packaged model release verified')"

# ---------------------------------------------------------
# Frontend runtime
# ---------------------------------------------------------
FROM runtime AS frontend

COPY --from=frontend-builder /app/.venv /app/.venv
COPY frontend/ ./frontend/

USER payvision

EXPOSE 8501

CMD ["streamlit", "run", "frontend/app.py", "--server.address", "0.0.0.0", "--server.port", "8501", "--server.maxUploadSize", "5", "--server.headless", "true", "--browser.gatherUsageStats", "false"]
