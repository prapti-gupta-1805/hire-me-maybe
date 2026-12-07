# syntax=docker/dockerfile:1.7
# One image for api, worker, beat and migrate. The service picks its command in compose.
# Build context: repo root.

FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /uvx /bin/
ENV PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH
WORKDIR /app

# Dependency layer: only lockfile + pyproject files, so code edits don't reinstall deps.
COPY pyproject.toml uv.lock .python-version ./
COPY apps/api/pyproject.toml apps/api/
COPY apps/worker/pyproject.toml apps/worker/
COPY packages/core/pyproject.toml packages/core/
COPY packages/connectors/pyproject.toml packages/connectors/
COPY packages/llm/pyproject.toml packages/llm/
COPY packages/agents/pyproject.toml packages/agents/

# --- dev: editable installs + dev tools; source is bind-mounted by compose ---
FROM base AS dev
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --all-packages --no-install-workspace
COPY apps/api apps/api
COPY apps/worker apps/worker
COPY packages packages
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --all-packages

# --- prod: no dev deps, non-editable, non-root ---
FROM base AS prod
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --all-packages --no-dev --no-install-workspace
COPY apps/api apps/api
COPY apps/worker apps/worker
COPY packages packages
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --all-packages --no-dev --no-editable
RUN useradd --create-home --uid 10001 app
USER app
