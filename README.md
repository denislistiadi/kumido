# Kumido

Kumido is a Kanban-based task orchestration platform that delegates cards to AI agents running OpenCode CLI in isolated Git worktrees.

## How It Works

1. Register a local folder from `PROJECTS_ROOT` (use the one-click **Init Git** / **Init Commit** actions when needed).
2. Open **Plan Feature** in the top bar and enter a feature prompt. The worker runs the `planner` role in a detached read-only worktree on `default_branch`; it inspects the repository and writes draft cards to `.kumido/plan.json`. Review and edit drafts, reorder or select them, request revisions with feedback, or retry a failed plan.
3. **Add N Cards** creates the selected drafts in the workflow's initial column as sequential `KMD-*` cards linked to the plan by `plan_id`, all in one transaction. Unwanted plans can be discarded.
4. Moving a card to an agent column creates an isolated worktree in `/workspaces/<slug>/worktrees/<card-key>` on local branch `kumido/<card-key>` (for example `kumido/kmd-1`).
5. The worker runs the configured agent roles (coder and QA) through `opencode run`, records logs, diffs, handoffs, and audit events, and loops QA failures up to `max_retries`.
6. A human approves a card from `ready_to_approve` to `done` either with **Approve (Keep Branch)** (worktree removed, branch kept) or **Approve & Merge** (branch merged into `default_branch`; dirty or conflicting merges return HTTP `409`).

## Stack

- Python 3.12, `uv`, FastAPI, Pydantic v2, `sse-starlette`
- PostgreSQL 16, SQLAlchemy 2.0 async, `asyncpg`, Alembic
- Redis 7, ARQ worker, `psutil`, `structlog`
- Git worktrees, OpenCode CLI
- React, Vite, TypeScript, Tailwind CSS, Radix/shadcn UI, `@dnd-kit/core`
- AI Planner with SSE live logs and human review/approval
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
- `configs/agents.yaml` — agent role registry (coder, qa, planner; models, optional `opencode_agent`, timeouts, prompt settings) used by the workflow and worker. Logs are captured with `NO_COLOR=1` and stripped of ANSI escape sequences before streaming and persistence.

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

- `docs/SPEC.md` — architecture, data model, workflow, handoff contract, planner, local project and approval behavior
- `docs/TASKS.md` — implementation checklist and notes
- `docs/CODING_STANDARDS.md` — backend/frontend architecture and coding rules
- `docs/UI_DESIGN_SYSTEM.md` — palette tokens, typography, drawer, planner, folder picker, and component rules
- `docs/COMMIT_CONVENTION.md` — Conventional Commits format and allowed scopes
