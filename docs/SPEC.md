# SPEC.md — Kumido Technical Specification (Phase 1: Engineering Core)

## 1. Repository Layout
```text
kumido/
├── AGENTS.md
├── compose.yaml
├── compose.override.yaml         # Local dev: bind-mount, hot-reload, expose DB/Redis ports
├── compose.prod.yaml             # VPS prod: restart policies, TLS Caddy, internal-only DB/Redis
├── .env.example
├── pyproject.toml
├── alembic.ini
├── configs/
│   ├── agents.yaml               # Registry role (coder, qa, future: product_researcher, marketing)
│   └── workflows/
│       └── engineering.yaml      # Kolom Kanban, transisi on_pass/on_fail, max_retries
├── deploy/
│   ├── Dockerfile.api
│   ├── Dockerfile.worker         # Python 3.12 + uv + git + Node/OpenCode CLI
│   └── Caddyfile
├── docs/
│   ├── SPEC.md
│   └── TASKS.md
├── migrations/                   # Alembic async migrations
├── src/
│   ├── config.py                 # pydantic-settings
│   ├── logging.py                # structlog JSON setup
│   ├── domain/
│   │   ├── entities/
│   │   ├── ports/
│   │   ├── state_machine.py
│   │   └── handoff.py
│   ├── application/
│   ├── infrastructure/
│   │   ├── db/
│   │   ├── queue/
│   │   ├── git/
│   │   ├── runners/
│   │   └── config_loader.py
│   └── interfaces/
│       └── api/
├── tests/
│   ├── unit/
│   └── integration/
└── frontend/
```

## 2. Core Data Model (PostgreSQL)
1. **`projects`**
   - `id (UUID PK)`, `name`, `slug (unique)`, `card_prefix (VARCHAR default 'KMD')`, `next_card_seq (INT default 1)`, `repo_url`, `default_branch (default: main)`, `workflow_name (default: engineering)`, `created_at`, `updated_at`
2. **`cards`**
   - `id (UUID PK)`, `project_id (FK)`, `code (VARCHAR unique per project, e.g. KMD-12)`, `title`, `brief (TEXT)`, `acceptance_criteria (JSONB list[str])`, `column_id (VARCHAR)`, `branch_name (nullable, e.g. kumido/kmd-12)`, `worktree_path (nullable, e.g. /workspaces/<slug>/worktrees/kmd-12)`, `retry_count (INT default 0)`, `is_blocked (BOOL default false)`, `created_at`, `updated_at`
3. **`agent_runs`**
   - `id (UUID PK)`, `card_id (FK)`, `role_id (VARCHAR)`, `model_used (VARCHAR)`, `status (PENDING|RUNNING|COMPLETED|FAILED|CANCELLED)`, `prompt_snapshot (TEXT)`, `log_text (TEXT)`, `exit_code (INT nullable)`, `commit_sha (VARCHAR nullable)`, `started_at`, `finished_at`, `created_at`
4. **`handoff_reports`**
   - `id (UUID PK)`, `run_id (FK unique)`, `card_id (FK)`, `role_id (VARCHAR)`, `verdict (PASS|FAIL|NEEDS_HUMAN)`, `payload (JSONB — tervalidasi HandoffPayload)`, `created_at`
5. **`audit_events`**
   - `id (UUID PK)`, `card_id (FK nullable)`, `actor (human|system|agent:<role>)`, `event_type (VARCHAR)`, `metadata (JSONB)`, `created_at`

## 3. Workflow State Machine (Default: `configs/workflows/engineering.yaml`)
- `backlog` (manual) -> digeser user ke `coding`
- `coding` (agent: `coder`) -> jika `PASS` pindah ke `qa_review`; jika error teknis pindah ke `blocked`
- `qa_review` (agent: `qa`) ->
  - jika `PASS` pindah ke `ready_to_approve`
  - jika `FAIL` dan `retry_count < max_retries` (default `2`): increment `retry_count`, kembali ke `coding` dengan konteks temuan QA
  - jika `FAIL` dan `retry_count >= max_retries`: tandai `is_blocked = true`, pindah ke `blocked`
- `ready_to_approve` (manual) -> user review diff & handoff, lalu klik **Approve** -> `done`
- **Extensibility:** Kolom `research` (`product_researcher`) atau `marketing` (`marketing`) cukup ditambahkan di YAML tanpa mengubah kode `state_machine.py`.

## 4. Handoff Contract (`.kumido/handoff.json`)
Setiap eksekusi agent diarahkan untuk menulis ringkasan akhir ke `.kumido/handoff.json` di dalam worktree. Worker memvalidasinya dengan Pydantic:
```json
{
  "role": "qa",
  "verdict": "FAIL",
  "summary": "Ringkasan hasil eksekusi singkat dan padat.",
  "changed_files": ["src/api/export.py"],
  "commands_run": ["pytest tests/test_export.py"],
  "findings": [
    {
      "file": "src/api/export.py",
      "line": 42,
      "severity": "high",
      "message": "Unhandled empty dataset menyebabkan division by zero."
    }
  ],
  "artifacts": []
}
```
*(Field `artifacts` disiapkan untuk dokumen non-kode di Fase 2 seperti path PRD riset produk atau draft konten marketing.)*

## 5. Live Log & Cancellation Architecture
- **Streaming:** Worker menulis setiap baris output `opencode run` ke Redis Pub/Sub channel `kumido:logs:{run_id}` sekaligus mem-buffer dan menyimpannya ke `agent_runs.log_text` secara periodik (tiap 2 detik atau saat selesai).
- **SSE Endpoint:** `GET /api/runs/{run_id}/stream` mengirim log historis dari DB lalu melanjutkan live stream dari Redis Pub/Sub.
- **Cancellation:** `POST /api/runs/{run_id}/cancel` mengirim sinyal ke Redis channel `kumido:control:{run_id}`; worker menangkap sinyal lalu mematikan seluruh process tree via `psutil`.
- **Crash Recovery:** Saat worker startup, semua `agent_runs` dengan status `RUNNING` yang tidak lagi aktif ditandai `FAILED` (reason: `worker_restarted`) dan dicatat ke `audit_events`.