# AGENTS.md — Kumido Engineering Rules

## 1. Project Identity
**Kumido** adalah platform orkestrasi kerja berbasis Kanban (ala Jira) yang menjalankan delegasi tugas secara otomatis menggunakan OpenCode CLI di balik layar.
Sistem dibangun dengan prinsip **Dev/Prod Parity**: berjalan lokal via Docker Compose hari ini, dan siap deploy ke VPS Linux tanpa perubahan arsitektur maupun migrasi database.

Konvensi penamaan internal:
- **Card Code Prefix:** `KMD-<sequential_number>` (contoh: `KMD-1`, `KMD-12`)
- **Workspace Metadata Folder:** `.kumido/` di dalam setiap *git worktree* (contoh: `.kumido/handoff.json`)
- **Redis Channel Namespace:** `kumido:*`

## 2. Locked Tech Stack
Dilarang mengganti stack inti berikut tanpa persetujuan eksplisit user:
- **Runtime & Packaging:** Python 3.12+, `uv` (`pyproject.toml` + `uv.lock`)
- **API & Streaming:** FastAPI, Pydantic v2, `pydantic-settings`, `sse-starlette`
- **Database:** PostgreSQL 16, SQLAlchemy 2.0 (async + `asyncpg`), Alembic
- **Queue & Pub/Sub:** Redis 7, ARQ (async worker)
- **Process & Logging:** `asyncio.subprocess`, `psutil`, `structlog` (JSON stdout)
- **Proxy & Infra:** Docker Compose (`compose.yaml`, `compose.override.yaml`, `compose.prod.yaml`), Caddy 2
- **Testing & Linting:** `pytest`, `pytest-asyncio`, `ruff`, `mypy`
- **Frontend:** SPA terpisah di folder `frontend/` (Vite + TypeScript + Tailwind CSS, shadcn/ui di atas Radix UI, sonner, `@dnd-kit/core`)

## 3. Clean Architecture Boundaries (STRICT)
Patuhi arah dependensi berikut secara ketat:
- `src/domain/`: **Pure Python only.** Dilarang keras mengimpor `fastapi`, `sqlalchemy`, `redis`, `arq`, `subprocess`, atau library infrastruktur apa pun. Berisi entitas, state machine, error domain, dan interface (`Protocol`/`ABC`) di `src/domain/ports/`.
- `src/application/`: Use-case bisnis (`move_card`, `dispatch_job`, `approve_merge`, `cancel_run`). Hanya bergantung pada `src/domain/`.
- `src/infrastructure/`: Implementasi konkret (PostgreSQL repos, Redis/ARQ queue, `WorktreeManager`, `OpenCodeCliRunner`).
- `src/interfaces/`: FastAPI routers, request/response schemas, SSE streaming, middleware auth.

## 4. Non-Negotiable Enterprise Rules
1. **Config-Driven Workflow:** Dilarang hardcode logika peran seperti `if role == "coder"` di state machine atau worker. Semua role, model, timeout, dan transisi kolom dibaca dari `configs/agents.yaml` dan `configs/workflows/*.yaml` agar peran masa depan (`product_researcher`, `marketing`) bisa ditambah tanpa ubah kode inti.
2. **Isolasi API vs Worker:** Proses FastAPI **tidak boleh** menjalankan `opencode run` atau operasi `git` berat secara langsung. Semua eksekusi wajib lewat antrean ARQ di container `worker`.
3. **Process Lifecycle & Guardrails:**
   - Wajib gunakan `asyncio.Semaphore(MAX_CONCURRENCY)` di worker untuk mencegah rate-limit model.
   - Wajib gunakan `psutil` untuk mematikan seluruh *process tree* saat job di-cancel atau timeout.
   - Wajib terapkan *loop breaker* (`max_retries`) agar revisi QA <-> Coder tidak menjadi infinite loop.
4. **Git & Sandbox Safety:**
   - Setiap card dijalankan pada `git worktree` terisolasi di dalam Docker volume Linux (`/workspaces`), bukan path host Windows/Mac.
   - Worker **dilarang** melakukan `git push` atau `git merge` otomatis ke branch utama. Merge hanya boleh terjadi melalui aksi eksplisit human approval.
   - Pastikan `.kumido/` tidak ikut ter-commit ke branch target secara tidak sengaja (tambahkan ke `.git/info/exclude` saat worktree dibuat).
5. **Security & Secrets:**
   - Jangan pernah menaruh API key, token Git, atau password di kode maupun `Dockerfile`. Semua konfigurasi wajib via `.env` dan divalidasi oleh `pydantic-settings`.
   - Seluruh endpoint API (kecuali `/health` dan `/api/auth/login`) wajib dilindungi autentikasi JWT `HttpOnly` cookie sejak Fase 1.
6. **Observability & Audit:**
   - Gunakan `structlog` dalam format JSON (dilarang memakai `print()`).
   - Setiap eksekusi agent wajib meninggalkan jejak audit di database (prompt snapshot, agent role, model, status, exit code, durasi, commit hash).
7. **Frontend Component, DnD & Scaffolding Policy (STRICT):**
   - Seluruh kontrol interaktif dan overlay (`Button`, `Badge`, `Input`, `Textarea`, `Label`, `Dialog`, `Sheet`, `Select`, `DropdownMenu`, `Tabs`, `ScrollArea`, `Separator`, `Tooltip`, `Alert`, `Toast`) wajib memakai primitif **shadcn/ui (Radix UI)** di `frontend/src/components/ui/` dengan proporsi padat gaya **Origin UI**, plus `sonner` untuk toast. Dilarang keras membuat modal, drawer, select, atau dropdown interaktif hand-rolled; dilarang memasang library berbayar atau runtime animasi berat (`framer-motion`, `motion`, GSAP). Komponen hasil salin registry eksternal wajib langsung dibersihkan dari warna hardcoded, gradasi, `shadow-lg/xl`, `rounded-2xl/3xl`, dan impor Next.js, lalu diikat 100% ke variabel CSS di `frontend/src/styles/tokens.css`.
   - Interaksi drag-and-drop Kanban wajib memakai `@dnd-kit/core` dengan `DragOverlay`, `PointerSensor` (`activationConstraint.distance: 6`), `KeyboardSensor` beserta pengumuman aksesibilitas, dan validasi target drop berdasarkan `transitions.manual` workflow. Dilarang memakai HTML5 drag-and-drop bawaan (`draggable`, `onDrop`, `onDragStart`, `onDragOver`, `onDragLeave`, `dataTransfer`) dan dilarang menambah `@dnd-kit/sortable` sebelum backend menyimpan urutan intra-kolom.
   - Scaffolding frontend wajib memakai `frontend/components.json`, path alias `@/`, dan utilitas `cn(...)` (`clsx` + `tailwind-merge`) di `frontend/src/lib/utils.ts`.

## 5. Development Workflow Protocol
Saat mengerjakan tugas dari `docs/TASKS.md`:
1. Sebelum menulis atau mengubah kode, wajib baca dokumen yang relevan:
   - Selalu baca: `docs/SPEC.md`, `docs/TASKS.md`, `docs/COMMIT_CONVENTION.md`, dan `docs/CODING_STANDARDS.md`.
   - Untuk seluruh pekerjaan di `frontend/`: wajib baca `docs/UI_DESIGN_SYSTEM.md` dan patuhi seluruh aturan palet warna serta larangan anti-slop.
2. Kerjakan **maksimal 1–2 task ID** per sesi sesuai arahan user. Jangan melompat ke milestone berikutnya tanpa konfirmasi.
3. Setiap perubahan skema DB wajib dibuatkan file migrasi Alembic; dilarang mengandalkan `Base.metadata.create_all()` di produksi.
4. Sebelum menyatakan task selesai, wajib jalankan dan pastikan lulus:
   - `uv run ruff check .`
   - `uv run mypy src`
   - `uv run pytest`
5. Setelah semua cek lulus, perbarui status checkbox `[x]` pada task terkait di `docs/TASKS.md` beserta catatan singkat perubahan yang dibuat.
6. **Git Commit Rule:** Setiap kali membuat commit, wajib mematuhi `docs/COMMIT_CONVENTION.md` (Conventional Commits dalam bahasa Inggris, *imperative mood*, dan **dilarang keras** menyertakan ID task seperti `M0-T1`, nama milestone, kode kartu `KMD-*`, atau atribusi AI pada pesan commit).