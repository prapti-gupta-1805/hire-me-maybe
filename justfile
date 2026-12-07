# HireMeMaybe dev commands. Install just: `uv tool install rust-just`.
# On Windows, just needs a POSIX shell: Git Bash (comes with Git for Windows) works.
set shell := ["bash", "-cu"]
set windows-shell := ["bash", "-cu"]

compose := "docker compose --env-file .env -f infra/compose/docker-compose.yml -f infra/compose/docker-compose.override.yml"

default:
    @just --list

# Create .env from .env.example if it doesn't exist
env:
    @test -f .env || (cp .env.example .env && echo "created .env from .env.example")

# Start the full dev stack (extra args go to compose, e.g. `just dev -d` or `just dev --profile mail`)
dev *args: env
    {{compose}} up --build {{args}}

# Stop the dev stack (data volume is kept)
down: env
    {{compose}} down

# Stop the stack AND delete the Postgres volume
nuke: env
    {{compose}} down -v

logs *args: env
    {{compose}} logs -f {{args}}

ps: env
    {{compose}} ps

# Run the prod-like stack (no override, prod image targets)
prod *args: env
    docker compose --env-file .env -f infra/compose/docker-compose.yml up --build {{args}}

# Install local deps for editors and host-side tooling
install:
    uv sync
    pnpm install
    uv run pre-commit install

# Apply DB migrations
migrate: env
    {{compose}} run --rm migrate

# Create a new migration: just revision "add jobs table"
revision message: env
    {{compose}} run --rm migrate alembic -c packages/core/alembic.ini revision --autogenerate -m "{{message}}"

# Open psql in the postgres container
psql: env
    {{compose}} exec postgres sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'

# Python tests run in the api container against the compose Postgres/Redis
test-py *args: env
    {{compose}} run --rm --no-deps -w /app api pytest {{args}}

test-web:
    pnpm --filter web test

test: test-py test-web

lint:
    uv run ruff check .
    uv run ruff format --check .
    uv run pyright
    pnpm --filter web lint
    pnpm --filter web typecheck

fmt:
    uv run ruff check --fix .
    uv run ruff format .
    pnpm format

# Regenerate the typed TS client from the FastAPI OpenAPI spec (ADR-12)
gen-client:
    cd apps/api && uv run python -m app.export_openapi ../web/lib/api/openapi.json
    pnpm --filter web gen-client

# Fill the dev database with a demo user, profile, companies and preferences (re-runnable)
seed: env
    {{compose}} run --rm migrate python -m core.dev.seed

# Run LLM evals (Phase 6+)
eval:
    @echo "no evals yet (see evals/)"
