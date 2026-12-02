# syntax=docker/dockerfile:1

FROM ghcr.io/astral-sh/uv:0.13.10@sha256:a3ea1357342c1a4bf9a0c53a3deb1b55379aefa037338d8113d5771efa01774f AS uv-bin

FROM debian:bookworm-slim@sha256:e67eeead736ff7bbe258ef088bff683635c561b1fcfefad0806c1df4ab49ce0e AS base

COPY --from=uv-bin /uv /uvx /usr/local/bin/

ENV UV_PYTHON_INSTALL_DIR=/opt/python \
    UV_LINK_MODE=copy \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates \
        libgomp1 \
    && rm -rf /var/lib/apt/lists/*

RUN uv python install 3.12.16

RUN groupadd --gid 10001 payvision \
    && useradd \
        --uid 10001 \
        --gid 10001 \
        --create-home \
        --shell /usr/sbin/nologin \
        payvision

WORKDIR /app

COPY pyproject.toml uv.lock .python-version README.md ./
COPY src/ ./src/

ENV PATH="/app/.venv/bin:$PATH" \
    HOME=/home/payvision

# ----------------------------
# API image
# ----------------------------

FROM base AS api

RUN --mount=type=cache,target=/root/.cache/uv \
    UV_CACHE_DIR=/root/.cache/uv uv sync \
        --locked \
        --no-default-groups \
        --extra cpu \
        --no-editable

COPY config/logging.json ./config/logging.json

ENV PAYVISION_DEVICE=cpu \
    PAYVISION_ADAPTER_DIR=/models/adapter \
    HF_HOME=/home/payvision/.cache/huggingface \
    HF_HUB_DISABLE_TELEMETRY=1 \
    TOKENIZERS_PARALLELISM=false \
    OMP_NUM_THREADS=2 \
    MKL_NUM_THREADS=2

RUN mkdir -p /models/adapter "$HF_HOME" \
    && chown -R payvision:payvision \
        /home/payvision /models

USER payvision

EXPOSE 8000

CMD ["uvicorn", "payvision.api:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "1", \
     "--log-config", "config/logging.json", \
     "--no-access-log"]

# ----------------------------
# Frontend image
# ----------------------------

FROM base AS frontend

RUN --mount=type=cache,target=/root/.cache/uv \
    UV_CACHE_DIR=/root/.cache/uv uv sync \
        --locked \
        --no-default-groups \
        --group demo \
        --no-editable

COPY frontend/ ./frontend/

USER payvision

EXPOSE 8501

CMD ["streamlit", "run", "frontend/app.py", \
     "--server.address", "0.0.0.0", \
     "--server.port", "8501", \
     "--server.maxUploadSize", "5", \
     "--server.headless", "true", \
     "--browser.gatherUsageStats", "false"]