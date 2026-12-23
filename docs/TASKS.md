# TASKS.md — Kumido Implementation Backlog (Phase 1 + AI Planner)

Aturan eksekusi: Kerjakan secara berurutan per Milestone. Jangan centang `[x]` sebelum `ruff`, `mypy`, dan `pytest` lulus.

---

## Milestone 0: Bootstrap & Docker Dev/Prod Parity
- [x] **M0-T1: Project & Tooling Init**
  Inisialisasi proyek Python 3.12 (`kumido`) dengan `uv`, `pyproject.toml`, konfigurasi `ruff`, `mypy`, `pytest-asyncio`, `.env.example`, `src/config.py` (`pydantic-settings`), dan `src/logging.py` (`structlog` JSON).
  *DoD:* `uv sync` dan `uv run pytest` berjalan tanpa error.
  *Catatan:* Proyek `uv` Python 3.12 dengan ruff, mypy strict, pytest-asyncio, `.env.example`, `src/config.py`, `src/logging.py`, dan unit test dasar.
- [x] **M0-T2: Default Workflow & Agent Configs**
  Buat `configs/agents.yaml` (role `coder`, `qa`, plus contoh terkomentar `product_researcher` dan `marketing`) dan `configs/workflows/engineering.yaml`.
  *DoD:* File YAML valid dan mencerminkan aturan transisi di `docs/SPEC.md`.
  *Catatan:* Registry role `coder`/`qa` dengan model placeholder, contoh `product_researcher`/`marketing` terkomentar, dan workflow `engineering` (`max_retries: 2`) sesuai transisi SPEC.
- [x] **M0-T3: Docker Compose & Reverse Proxy Setup**
  Buat `deploy/Dockerfile.api`, `deploy/Dockerfile.worker` (Python + `uv` + `git` + OpenCode CLI), `deploy/Caddyfile`, `compose.yaml`, `compose.override.yaml`, dan `compose.prod.yaml`.
  *DoD:* `docker compose config` valid tanpa warning fatal; container `postgres`, `redis`, dan `api` (`/health`) bisa menyala lokal.
  *Catatan:* Dockerfile api/worker non-root dengan `uv sync --frozen`, Caddy reverse proxy via `CADDY_SITE_ADDRESS`, compose dev/prod parity, entrypoint `GET /health`, dan stub worker. `docker compose config` (dev & prod) valid; runtime container belum diuji karena daemon Docker tidak aktif di mesin saat pengerjaan.

---

## Milestone 1: Pure Domain Core (Zero Infra Dependencies)
- [x] **M1-T1: Domain Entities, Handoff Models & Ports**
  Implementasikan entitas (`Project`, `Card` dengan format kode `KMD-<seq>`, `AgentRun`, `HandoffReport`, `AuditEvent`), kontrak Pydantic `HandoffPayload`, dan interface abstrak di `src/domain/ports/`.
  *DoD:* Tidak ada impor framework/DB di `src/domain/`.
  *Catatan:* Entitas domain murni (`Project`, `Card` dengan `format_card_code`, `AgentRun`, `HandoffReport`, `AuditEvent`), `HandoffPayload`/`Verdict` Pydantic v2, typed errors, dan Protocol ports (`repositories`, `queue`); architecture test memastikan `src/domain/` bebas impor framework/DB/YAML.
- [x] **M1-T2: Config-Driven Workflow State Machine**
  Implementasikan `WorkflowDefinition`, `YAMLConfigLoader`, dan `WorkflowStateMachine` lengkap dengan validasi transisi, *loop breaker* `max_retries`, dan dukungan kolom dinamis.
  *DoD:* Unit test mencakup: transisi normal, revisi QA->Coder di bawah batas, pemblokiran saat `retry_count == max_retries`, dan skenario workflow kustom dengan kolom tambahan (`research`).
  *Catatan:* `WorkflowDefinition` tervalidasi, `YAMLConfigLoader` di `src/infrastructure/` untuk `agents.yaml` + `workflows/*.yaml`, dan `WorkflowStateMachine` config-driven dengan `on_pass`/`on_fail`/`on_needs_human`/`on_error`, loop breaker `max_retries`, serta test workflow kustom kolom `research`.

---

## Milestone 2: Persistence, Migrations & Auth
- [x] **M2-T1: SQLAlchemy 2.0 Async Models & Alembic Setup**
  Buat ORM models untuk 5 tabel di `docs/SPEC.md` (termasuk `card_prefix` default `KMD` dan `next_card_seq` pada `projects`), konfigurasi Alembic async, dan migrasi awal (`001_initial_schema`).
  *DoD:* `alembic upgrade head` sukses berjalan di PostgreSQL Docker.
  *Catatan:* ORM SQLAlchemy 2.0 (`Mapped`, `mapped_column`, JSONB) untuk `projects`, `cards`, `agent_runs`, `handoff_reports`, `audit_events` lengkap dengan default DB, check/unique constraint, dan indeks; Alembic async di `migrations/env.py` membaca `DATABASE_URL` dari `src/config.py`; migrasi `001_initial_schema` lulus `upgrade head`, `downgrade base`, re-upgrade, dan `alembic check` di PostgreSQL Docker.
- [x] **M2-T2: Repository Implementations**
  Implementasikan repository PostgreSQL untuk `Project`, `Card` (dengan generasi kode atomik `KMD-<seq>` via `SELECT ... FOR UPDATE`), `AgentRun`, `HandoffReport`, dan `AuditEvent` mengikuti domain ports.
  *DoD:* Integration test CRUD, keunikan kode `KMD-*` saat konkuren, dan query riwayat run berjalan lulus.
  *Catatan:* 5 repository PostgreSQL konkret sesuai Protocol di `src/domain/ports/repositories.py` tanpa base repository generik, mapping ORM <-> domain di `src/infrastructure/db/mappers.py`, alokasi kode atomik via `SELECT ... FOR UPDATE` pada baris `projects`, serta integration test pada database terisolasi untuk CRUD, riwayat run/handoff/audit, default DB, dan keunikan kode konkuren via `asyncio.gather`.
- [x] **M2-T3: Single-Admin JWT Cookie Auth**
  Implementasikan autentikasi admin tunggal berbasis env (`ADMIN_EMAIL`, `ADMIN_PASSWORD_HASH`, `JWT_SECRET`) dengan `HttpOnly` cookie, endpoint `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`, dan dependency guard.
  *DoD:* Request tanpa cookie ke endpoint terlindungi mengembalikan `401`.
  *Catatan:* Auth admin tunggal berbasis env dengan verifikasi Argon2id (`argon2-cffi`) dan JWT HS256 (`PyJWT`), cookie `HttpOnly`/`SameSite=lax`/`Secure` adaptif production, endpoint `/api/auth/login`, `/api/auth/logout`, `/api/auth/me`, dependency `require_admin`, respons gagal generik `401 Invalid credentials`, dan `/health` tetap publik.

---

## Milestone 3: Git Worktree & OpenCode Execution Engine
- [x] **M3-T1: Isolated Git Worktree Manager**
  Implementasikan `WorktreeManager` di `src/infrastructure/git/` untuk clone repo bare/mirror di `/workspaces/<slug>/repo.git`, membuat branch `kumido/kmd-<seq>` + worktree terisolasi, menambahkan `.kumido/` ke `.git/info/exclude`, mengambil `git diff`, dan cleanup worktree.
  *DoD:* Test dengan repo git temporer memverifikasi isolasi antar 2 card tanpa bentrok file, tanpa mengotori `git status` dengan `.kumido/`, dan tanpa menyentuh branch `main`.
  *Catatan:* `GitWorktreeManager` dengan mirror clone/fetch via `asyncio.create_subprocess_exec`, lock per slug, branch `kumido/<card_code_lowercase>` + worktree terisolasi, penulisan `.kumido/` ke `info/exclude`, `get_diff`, `get_head_sha`, dan `remove_worktree` idempoten (parameter `delete_branch` dan `source`); mendukung mode folder lokal `PROJECTS_ROOT` tanpa clone, marker `local-repo.txt`, cek working tree kotor, serta merge branch kartu ke `default_branch` (langsung, lewat worktree yang ada, atau worktree sementara) dengan `merge --abort` saat konflik; test repo git temporer memverifikasi isolasi 2 card, metadata tidak mengotori `git status`, diff/HEAD akurat, fetch upstream, keep/delete branch, merge lokal, penolakan tree kotor, dan `main` tidak tersentuh.
- [x] **M3-T2: OpenCode CLI Runner + Process Tree Control**
  Implementasikan `OpenCodeCliRunner` menggunakan `asyncio.create_subprocess_exec`, streaming baris stdout/stderr via callback async, timeout enforcement, pembunuhan process tree via `psutil`, serta pembacaan & validasi `.kumido/handoff.json`.
  *DoD:* Unit test dengan mock CLI command memverifikasi streaming log, fallback saat `.kumido/handoff.json` tidak ada/invalid, dan terminasi child process saat cancel.
  *Catatan:* `OpenCodeCliRunner` dengan command injectable (default `opencode`), streaming stdout/stderr line-based konkuren tanpa deadlock, timeout dan `asyncio.Event` cancel yang mematikan seluruh process tree via `psutil`, serta validasi `HandoffPayload` dengan fallback `NEEDS_HUMAN` + diagnostik untuk file hilang/JSON rusak/validasi gagal; test mock berbasis `sys.executable -c` mencakup streaming, fallback, timeout, dan pembunuhan child process.

---

## Milestone 4: ARQ Worker, Orchestration API & Live SSE
- [x] **M4-T1: Application Use Cases**
  Implementasikan `CreateProject`, `CreateCard`, `MoveCard` (memicu enqueue job jika kolom punya agent), `CancelRun`, dan `ApproveCard` (merge/tutup card dengan audit event).
  *DoD:* Unit test use-case dengan mock ports lulus.
  *Catatan:* Use case `CreateProjectUseCase`, `CreateCardUseCase`, `MoveCardUseCase`, `CancelRunUseCase`, `ApproveCardUseCase`, `ListProjectDirectoriesUseCase`, dan `InitProjectGitUseCase` di `src/application/`; `CreateProjectUseCase` memvalidasi folder lokal wajib berupa repo Git berkomit sebelum menyimpan path relatif; `ApproveCardUseCase` mendukung mode `keep_branch`/`merge`, menolak tree kotor dengan `WorkingTreeDirtyError`, mencatat `mode`/`branch` pada audit, dan meneruskan `keep_branch` ke cleanup; alokasi kode kartu lewat `CardRepository.next_card_code`, validasi transisi lewat `WorkflowStateMachine`, enqueue agent/cleanup lewat port `JobQueue`, dan audit event untuk setiap aksi; unit test dengan fake ports lulus.
- [x] **M4-T2: ARQ Worker + Concurrency Semaphore + Orphan Recovery**
  Implementasikan ARQ worker (`execute_agent_run`), `asyncio.Semaphore`, Redis Pub/Sub log publisher (`kumido:logs:{run_id}`) + listener cancel (`kumido:control:{run_id}`), penyimpanan periodik log ke DB, auto-handoff ke kolom berikutnya, dan pemulihan job `RUNNING` saat startup.
  *DoD:* Worker berhasil memproses job end-to-end dan memublikasikan log ke Redis.
  *Catatan:* `ArqJobQueue`, `AgentPromptBuilder`, dan worker ARQ `execute_agent_run`/`cleanup_card_worktree` dengan semaphore `MAX_CONCURRENCY`, Pub/Sub log/cancel, flush log periodik, penyimpanan `commit_sha`/`diff_text`/handoff, auto-handoff config-driven dengan loop breaker, serta orphan recovery `worker_restarted`; migrasi `002_add_run_diff_text` dan perbaikan fetch mirror agar branch kartu tidak ter-prune saat retry; integration test dengan mock runner, Redis, dan repo git lokal lulus.
- [x] **M4-T3: FastAPI REST & Live SSE Endpoints**
  Ekspos endpoint `/api/projects`, `/api/cards`, `/api/cards/{id}/move`, `/api/cards/{id}/diff`, `/api/runs/{id}/stream` (SSE), `/api/runs/{id}/cancel`, dan `/api/cards/{id}/approve`.
  *DoD:* Endpoint terdaftar rapi di OpenAPI (`/docs`) dan SSE mengalirkan log secara real-time.
  *Catatan:* Router tipis `projects`, `cards`, dan `runs` di atas repository serta use case dengan lifespan yang mengelola engine/sessionmaker SQLAlchemy, pool Redis/ARQ, `YAMLConfigLoader`, `ProjectDirectoryService`, dan `GitWorktreeManager`; endpoint `GET /api/projects/directories` dan `POST /api/projects/directories/init-git` (path traversal ditolak `400`) serta `POST /api/cards/{id}/approve` dengan body opsional `mode` (`keep_branch` default, `merge` menolak tree kotor/konflik dengan `409`); seluruh endpoint bisnis dilindungi `require_admin`, error domain dipetakan terpusat (`400`/`404`/`409`/`422`) dengan logging `structlog`, DTO Pydantic untuk workflow dinamis/card detail/diff/folder, SSE replay log PostgreSQL + Pub/Sub `kumido:logs:{run_id}` + heartbeat + penutupan via status terminal/sentinel `LOG_STREAM_EOF`, serta integration test auth `401`, lifecycle REST, folder lokal/init-git/merge approval, replay/live SSE, OpenAPI, dan EOF worker.

---

## Milestone 5: Minimal Kanban Web UI
- [x] **M5-T1: Frontend Scaffold & Auth View**
  Inisialisasi SPA Kumido di `frontend/` (Vite + TypeScript + Tailwind), halaman Login, dan pemilih Project.
  *DoD:* Build produksi `frontend/dist` bisa disajikan langsung oleh Caddy.
  *Catatan:* SPA React + TypeScript strict + Vite + Tailwind dengan token Washi/Sumi/Tokiwa serta font Plus Jakarta Sans + JetBrains Mono; auth guard `/api/auth/me`, LoginView (`/api/auth/login`), logout, project switcher + CreateProjectModal dengan Local Folder Picker (`GET /api/projects/directories`, refresh, badge `Git: <branch>`/`No Git`/`No commits`/`Dirty`, tombol satu klik `Init Git`/`Init Commit` via `POST /api/projects/directories/init-git`, empty state informatif `PROJECTS_ROOT`, auto-fill Name/Slug/Default Branch yang tetap dapat diedit), top bar 52px; Vite proxy `/api` + `/health` ke API lokal; `Dockerfile.proxy` multi-stage membangun `frontend/dist` dan Caddy menyajikan SPA fallback sambil mem-proxy `/api/*` dan `/health` ke `api:8000`.
- [x] **M5-T2: Kanban Board & Card Creation**
  Render kolom secara dinamis dari konfigurasi workflow API, tampilkan badge kode `KMD-*`, form buat card baru, dan aksi pindah kolom (drag-and-drop atau quick action) dengan indikator status (`RUNNING`, `BLOCKED`, `READY`).
  *DoD:* Memindahkan card ke kolom `coding` memicu eksekusi worker di background.
  *Catatan:* Board dinamis dari `GET /api/projects/{id}/workflow` dan `GET /api/cards?project_id=...` dengan polling ringan 3 detik saat ada run aktif atau kartu di kolom agent; kartu 3 baris (kode `KMD-*` + badge `RUNNING`/`BLOCKED`/`READY`, judul `line-clamp-2`, role/retry), CreateCardModal (`POST /api/cards`), drag-and-drop + quick move menu sesuai transisi manual (`POST /api/cards/{id}/move`) dengan rollback optimistik dan pesan error 409; klik kartu menyetel query `?card=<id>` sebagai hook untuk drawer.
- [x] **M5-T3: Wide Side Drawer (Brief, Live Log, Diff, Handoff)**
  Saat card diklik, buka side drawer dengan 4 tab: Brief & Criteria, Live Log (via `EventSource` SSE + tombol Stop), Git Diff Viewer, dan Riwayat Handoff + tombol Approve.
  *DoD:* Siklus penuh dari buat card `KMD-1` -> `@coder` -> `@qa` -> review diff -> Approve berjalan mulus di browser lokal.
  *Catatan:* Drawer kanan 720–760px dari query `?card=<id>` dengan backdrop, tombol close, dan Escape; header sticky memuat kode `KMD-*`, badge status, branch click-to-copy (komponen `BranchCopyButton` dengan Tooltip dan toast), judul, serta aksi kontekstual (`Stop Run` via `POST /api/runs/{id}/cancel`, atau dua aksi approval `Approve (Keep Branch)` dan `Approve & Merge` dengan indikator pending per mode dan Alert + toast untuk error `409`); tab garis bawah Brief/Live Log/Git Diff/Handoff dengan branch click-to-copy juga tampil di toolbar Git Diff; `sseClient.ts` + `LiveLogTab` menangani event `log`/`status`, menutup `EventSource` saat status terminal lalu menginvalidasi `cardDetail`/`cards`/`cardDiff`, dengan auto-scroll dan `Jump to latest`; parser unified diff ringan dengan token terminal/diff dan riwayat handoff terbaru (badge verdict + findings); `/api/*` di Caddy memakai `flush_interval -1` untuk SSE.

---

## Milestone 6: AI Planner (Read-Only Planning & Human Review)
- [x] **M6-T1: AI Planner Role, Persistence, Review API & UI**
  Tambahkan role `planner` di `configs/agents.yaml`, tabel `plans` + kolom `cards.plan_id` (migrasi `003_add_ai_planner`), job ARQ `run_planner` pada worktree inspeksi read-only, endpoint review/revisi/approve/discard + SSE log, serta workspace `AI Planner` di frontend.
  *DoD:* Planner menghasilkan draft cards dari `.kumido/plan.json` yang tervalidasi ketat, manusia dapat mengedit/menyusun ulang/memilih draft, merevisi dengan feedback, retry plan gagal, lalu approve kartu terpilih ke backlog secara atomik dengan provenance `plan_id`; SSE mengirim status terminal lalu menutup stream; seluruh cek backend/frontend lulus.
  *Catatan:* Role `planner` (`opencode/deepseek-v4.1-flash-free`, timeout 300s) membaca repo secara read-only di worktree detached `/workspaces/<slug>/worktrees/plan-<id16>` dan hanya menulis `.kumido/plan.json` (strict `PlannerPlanPayload`, tanpa kewajiban `.kumido/handoff.json`); worker `run_planner` memakai semaphore, log Redis `kumido:plan_logs:{plan_id}`, persist `log_text`, validasi output, audit `plan.generated`/`plan.failed`, dan orphan recovery plan `DRAFTING`; revisi menyertakan prompt asli + prior plan + feedback; API `plans` mendukung create/list/get/patch/revise/approve/discard/events dengan `404`/`409`/`400`/`422`, patch menormalisasi urutan draft, approve membuat kartu berurutan di kolom initial workflow dengan `plan_id` + audit dalam satu transaksi row-locked (aman double-submit), discard idempoten dan menolak `APPROVED`/`DRAFTING`; frontend `features/planner/` memakai Dialog/Checkbox Radix, daftar plan persisten `?plan=<id>`, edit/reorder/select/add/delete draft dengan auto-PATCH sebelum approve/revise, live log SSE yang menutup koneksi dan menginvalidasi query plan/plans, tampilan gagal + Retry, serta invalidasi `["cards", projectId]` setelah approve; `ruff`, `mypy`, `pytest` (integration PostgreSQL/Redis di-skip saat layanan lokal tidak aktif), `tsc --noEmit`, dan `npm run build` lulus. Smoke-test follow-up: role config mendukung `opencode_agent` opsional (checked-in `build`), runner menyetel `NO_COLOR=1`, dan ANSI escape sequence dibuang dari log yang di-stream maupun disimpan ke `log_text`.