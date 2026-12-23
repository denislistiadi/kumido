# Kumido

Kumido adalah platform orkestrasi kerja berbasis Kanban yang menjalankan delegasi tugas secara otomatis menggunakan OpenCode CLI di balik layar. Setiap kartu dikerjakan pada `git worktree` terisolasi dan branch lokal `kumido/<card-code>`, dengan alur review serta approval manusia sebelum perubahan digabung ke branch utama.

## Fitur Utama

- **Project folder lokal:** pilih folder proyek langsung dari `PROJECTS_ROOT`, lengkap dengan deteksi status Git, refresh daftar, dan tombol satu klik **Init Git** / **Init Commit**.
- **Workflow config-driven:** role agent, model, timeout, kolom, dan transisi dibaca dari `configs/agents.yaml` serta `configs/workflows/*.yaml`.
- **Eksekusi terisolasi:** worker ARQ menjalankan `opencode run` di dalam worktree per kartu, membatasi konkurensi dengan semaphore, dan mematikan seluruh process tree saat cancel atau timeout.
- **Live observability:** log agent dialirkan real-time lewat SSE dan setiap eksekusi meninggalkan audit trail di PostgreSQL.
- **Approval dua mode:** **Approve (Keep Branch)** mempertahankan branch lokal, sedangkan **Approve & Merge** menggabungkan branch ke `default_branch` secara eksplisit (menolak dengan `409` bila working tree default branch kotor).
- **Keamanan:** autentikasi admin tunggal dengan JWT `HttpOnly` cookie; API tidak pernah `git push` atau merge otomatis tanpa approval.

## Arsitektur Singkat

| Komponen | Peran |
| :--- | :--- |
| `api` | FastAPI: auth, project/card/run REST, SSE, validasi folder lokal, merge approval |
| `worker` | ARQ worker: eksekusi OpenCode CLI, worktree lifecycle, cleanup, orphan recovery |
| `postgres` | Persistensi project, card, run, handoff, dan audit event |
| `redis` | Antrean ARQ, Pub/Sub log (`kumido:logs:*`), dan sinyal cancel (`kumido:control:*`) |
| `proxy` | Caddy: menyajikan SPA hasil build dan mem-proxy `/api/*` serta `/health` |

Project dapat memakai **folder lokal** (`repo_url` disimpan sebagai path relatif terhadap `PROJECTS_ROOT`) atau **remote URL Git** sebagai mode mirror legacy. Pada mode folder lokal, repo asli tidak dipindahkan: Kumido membuat worktree kartu di volume `/workspaces` dan branch lokal `kumido/<card-code>` di repo tersebut.

## Prasyarat

- Docker Engine + Docker Compose v2
- Untuk pengembangan di host: Python 3.12+, [`uv`](https://docs.astral.sh/uv/), dan Node.js 20+

## Menjalankan Lokal

1. Salin konfigurasi contoh lalu isi secret:

   ```powershell
   Copy-Item .env.example .env
   ```

   ```bash
   cp .env.example .env
   ```

   Wajib diisi di `.env`:
   - `ADMIN_EMAIL` dan `ADMIN_PASSWORD_HASH` (hash Argon2id; lihat komentar di `.env.example`)
   - `JWT_SECRET` minimal 32 karakter acak
   - `PROJECTS_ROOT` sesuai lokasi folder proyek di host

2. Siapkan folder proyek yang akan di-mount ke container:

   ```bash
   mkdir -p .kumido-projects
   # Linux: pastikan container UID 1001 dapat menulis
   sudo chown -R 1001:1001 .kumido-projects
   ```

   Atau arahkan `PROJECTS_ROOT` ke folder yang sudah berisi proyek, misalnya `D:/exercise` di Windows.

3. Jalankan stack:

   ```bash
   docker compose up --build
   ```

4. Buka `http://localhost`, login dengan akun admin, lalu buat project melalui **+ New Project**. Pilih folder proyek; jika folder belum berupa repo Git atau belum punya commit, gunakan tombol **Init Git** / **Init Commit** sebelum menyimpan project.

> Di dalam container, `PROJECTS_ROOT` selalu mengarah ke `/projects` (mount dari path host `${PROJECTS_ROOT}`). Proses API dan worker berjalan sebagai user non-root `kumido` dan memakai Git identity `Kumido <kumido@local>` untuk commit inisialisasi serta merge.

## Alur Kerja Kartu & Approval

1. Buat kartu di kolom `backlog`, lalu pindahkan ke `coding`.
2. Worker membuat worktree di `/workspaces/<slug>/worktrees/<card-code>` dengan branch `kumido/<card-code>` dan menjalankan role agent sesuai workflow.
3. Pantau log, diff, dan handoff di side drawer. Branch kartu ditampilkan di header drawer dan tab Git Diff, keduanya dapat disalin satu klik.
4. Saat kartu mencapai `ready_to_approve`, pilih:
   - **Approve (Keep Branch):** kartu pindah ke `done`; worktree dihapus dan branch `kumido/<card-code>` dipertahankan.
   - **Approve & Merge:** kartu pindah ke `done`; branch digabung ke `default_branch` lalu worktree dan branch dibersihkan. Jika `default_branch` sedang di-checkout dan `git status` kotor, API mengembalikan `409 Conflict` tanpa mengubah apa pun.

Folder `.kumido/` di worktree dikecualikan lewat `.git/info/exclude` agar metadata internal tidak ikut ter-commit.

## Endpoint API Utama

Semua endpoint selain `GET /health` dan `POST /api/auth/login` membutuhkan cookie sesi admin.

- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`
- `GET /api/projects`, `POST /api/projects`, `GET /api/projects/{id}`, `GET /api/projects/{id}/workflow`
- `GET /api/projects/directories` — daftar folder di bawah `PROJECTS_ROOT` beserta status Git (`name`, `path`, `is_git_repo`, `default_branch`, `has_commits`, `is_dirty`)
- `POST /api/projects/directories/init-git` — inisialisasi repo (`main`) dan/atau initial commit pada folder terpilih; path di luar `PROJECTS_ROOT` ditolak `400`
- `GET /api/cards`, `POST /api/cards`, `GET /api/cards/{id}`, `GET /api/cards/{id}/diff`
- `POST /api/cards/{id}/move`, `POST /api/cards/{id}/approve` dengan body opsional `{"mode": "keep_branch" | "merge"}`
- `GET /api/runs/{id}/stream` (SSE), `POST /api/runs/{id}/cancel`

## Pengembangan & Pengujian

Backend:

```bash
uv sync
uv run ruff check .
uv run mypy src
uv run pytest -q
```

Integration test membutuhkan PostgreSQL dan Redis yang sesuai dengan `DATABASE_URL` dan `REDIS_URL` di `.env` (test database dibuat ulang otomatis). Tanpa layanan tersebut, integration test akan di-skip. Contoh menjalankan dependensi saja:

```bash
docker compose up -d postgres redis
```

Frontend:

```bash
cd frontend
npm install
npm run dev
npx tsc --noEmit
npm run build
```

## Struktur Repositori

```text
src/domain/           # Entitas, state machine, error, dan Protocol/port murni
src/application/      # Use case: project, card, move, approve, cancel
src/infrastructure/   # SQLAlchemy, Redis/ARQ, Git worktree, OpenCode runner, config YAML
src/interfaces/api/   # Router FastAPI, schema, auth, error mapping
frontend/             # SPA Vite + React + TypeScript + Tailwind + Radix/shadcn
configs/              # Registry agent dan definisi workflow
deploy/               # Dockerfile api/worker/proxy dan Caddyfile
migrations/           # Migrasi Alembic
docs/                 # SPEC, TASKS, coding standards, commit convention, UI design system
```
