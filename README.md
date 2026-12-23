# Kumido

Kumido is a Kanban-based task orchestration platform that delegates cards to AI agents running OpenCode CLI in isolated Git worktrees.

## How It Works

1. Register a local folder from `PROJECTS_ROOT` (use the one-click **Init Git** / **Init Commit** actions when needed).
2. Moving a card to an agent column creates an isolated worktree in `/workspaces/<slug>/worktrees/<card-key>` on local branch `kumido/<card-key>` (for example `kumido/kmd-1`).
3. The worker runs the configured agent roles (coder and QA) through `opencode run`, records logs, diffs, handoffs, and audit events, and loops QA failures up to `max_retries`.
4. A human approves a card from `ready_to_approve` to `done` either with **Approve (Keep Branch)** (worktree removed, branch kept) or **Approve & Merge** (branch merged into `default_branch`; dirty or conflicting merges return HTTP `409`).

## Stack

- Python 3.12, `uv`, FastAPI, Pydantic v2, `sse-starlette`
- PostgreSQL 16, SQLAlchemy 2.0 async, `asyncpg`, Alembic
- Redis 7, ARQ worker, `psutil`, `structlog`
- Git worktrees, OpenCode CLI
- React, Vite, TypeScript, Tailwind CSS, Radix/shadcn UI, `@dnd-kit/core`
- Docker Compose, Caddy 2

## Quick Start

Requirements: Docker Engine with Compose v2, plus `uv` for the helper commands below (or generate the hash and secret with equivalent local tools).

```bash
cp .env.example .env
```

Set at minimum in `.env`:

- `ADMIN_EMAIL` — admin login email
- `ADMIN_PASSWORD_HASH` — Argon2id hash, single-quoted in `.env`
- `JWT_SECRET` — random secret of at least 32 characters
- `PROJECTS_ROOT` — host folder mounted to `/projects` in the `api` and `worker` containers (default `./.kumido-projects`; Windows example: `PROJECTS_ROOT=D:/exercise`; on Linux ensure the folder is writable by container UID `1001`)
- `OPENCODE_API_KEY` — OpenCode Zen key; may be left empty only when reusing an existing `opencode auth login` session inside the worker

Generate the admin hash and JWT secret with:

```bash
uv run python -c "from argon2 import PasswordHasher; print(PasswordHasher().hash('your-password'))"
uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Start the stack and apply database migrations (the API does not run migrations automatically):

```bash
docker compose up -d --build
docker compose exec api alembic upgrade head
```

Open `http://localhost`, log in with `ADMIN_EMAIL`, and create a project from a folder under `PROJECTS_ROOT`.

## Configuration

- `configs/workflows/engineering.yaml` — columns, manual/agent modes, `on_pass`/`on_fail`/`on_needs_human`/`on_error` transitions, and `max_retries`.
- `configs/agents.yaml` — agent role registry (roles, models, timeouts, prompt settings) used by the workflow and worker.

Both files are loaded at runtime from `CONFIGS_DIR` (default `configs`); adding columns or roles does not require core code changes.

## Local Development

Backend:

```bash
uv sync
uv run ruff check .
uv run mypy src
uv run pytest -q
```

Integration tests use PostgreSQL and Redis from `DATABASE_URL` and `REDIS_URL` in `.env`; they are skipped when those services are unreachable.

Frontend:

```bash
cd frontend
npm install
npx tsc --noEmit
npm run build
```

## Documentation

- `docs/SPEC.md` — architecture, data model, workflow, handoff contract, local project and approval behavior
- `docs/TASKS.md` — implementation checklist and notes
- `docs/CODING_STANDARDS.md` — backend/frontend architecture and coding rules
- `docs/UI_DESIGN_SYSTEM.md` — palette tokens, typography, drawer, folder picker, and component rules
- `docs/COMMIT_CONVENTION.md` — Conventional Commits format and allowed scopes
