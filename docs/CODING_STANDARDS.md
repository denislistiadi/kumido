# CODING_STANDARDS.md — Kumido Code & Architecture Guardrails

Dokumen ini mengunci gaya penulisan kode **Kumido** agar seluruh modul tetap konsisten, mudah dibaca, dan tidak mengalami *over-engineering*. Berpikirlah seperti *Staff/Senior Engineer* yang pragmatis: kode terbaik adalah kode yang paling sederhana yang memenuhi batas arsitektur, bukan yang paling banyak *design pattern*.

---

## 1. Prinsip Anti-Overengineering (Senior Pragmatism)
1. **YAGNI & Rule of Three:** Jangan membuat abstraksi, *base class*, atau *generic helper* untuk sesuatu yang baru dipakai di 1–2 tempat. Duplikasi kecil lebih sehat daripada abstraksi prematur yang salah bentuk.
2. **Flat & Linear Control Flow:** Gunakan *early return* (*guard clause*) alih-alih `if/else` bersarang lebih dari 2 tingkat. Satu fungsi fokus pada satu tanggung jawab dan idealnya selesai dalam 20–40 baris.
3. **Explicit Over Magic:** Dilarang menggunakan metaclass, monkey-patching, dynamic attribute injection, atau *framework* DI container rumit. Gunakan *constructor injection* biasa di Python dan `Depends()` standar di FastAPI.
4. **Zero Speculative Layers:** Hanya ada 4 lapisan sesuai `AGENTS.md` (`domain`, `application`, `infrastructure`, `interfaces`). Dilarang mengarang lapisan tambahan seperti `managers/`, `helpers/`, `common/`, `utils/`, `facades/`, atau `services/` yang hanya meneruskan pemanggilan 1 baris ke repository.
5. **No Mega-BaseRepository:** Jangan membuat `GenericBaseRepository[T]` dengan 15 method yang tidak terpakai. Setiap repository hanya mengimplementasikan method spesifik yang benar-benar ada di `src/domain/ports/`.
6. **Fail Fast with Typed Errors:** Dilarang menulis `except Exception: pass` atau mengembalikan `None` untuk menyembunyikan kegagalan. Lempar *domain exception* yang jelas (`InvalidTransitionError`, `CardBlockedError`, `WorktreeError`) lalu petakan ke HTTP status di lapisan `interfaces`.
7. **Pythonic & Strict Typing:** Seluruh fungsi wajib memiliki *type annotation* lengkap (`mypy --strict` friendly). Gunakan `pathlib.Path` (bukan `os.path`), `StrEnum` (bukan magic string), dan `dataclass(frozen=True, slots=True)` untuk entitas/value object murni.

---

## 2. Pola Kanonik Backend (Wajib Diikuti — Jangan Mengarang Pola Baru)

### A. Domain Entity (`src/domain/entities/`)
Pure Python. Tanpa impor SQLAlchemy atau FastAPI.
```python
from dataclasses import dataclass, field
from datetime import datetime
from uuid import UUID

@dataclass(slots=True)
class Card:
    id: UUID
    project_id: UUID
    code: str
    title: str
    brief: str
    column_id: str
    acceptance_criteria: list[str] = field(default_factory=list)
    branch_name: str | None = None
    worktree_path: str | None = None
    retry_count: int = 0
    is_blocked: bool = False
    created_at: datetime | None = None
```

### B. Domain Port (`src/domain/ports/`)
Gunakan `typing.Protocol` agar kontrak tipis dan mudah di-mock di unit test tanpa pewarisan kelas.
```python
from typing import Protocol
from uuid import UUID
from src.domain.entities.card import Card

class CardRepository(Protocol):
    async def get_by_id(self, card_id: UUID) -> Card | None: ...
    async def save(self, card: Card) -> Card: ...
    async def list_by_project(self, project_id: UUID) -> list[Card]: ...
```

### C. Application Use Case (`src/application/`)
Satu file = satu aksi bisnis. Setiap use case menerima `Port` lewat `__init__` dan hanya mengekspos satu method utama `execute(...)`.
```python
from uuid import UUID
from src.domain.errors import CardNotFoundError
from src.domain.ports.repositories import CardRepository
from src.domain.ports.queue import JobQueue
from src.domain.state_machine import WorkflowStateMachine

class MoveCardUseCase:
    def __init__(
        self,
        cards: CardRepository,
        queue: JobQueue,
        state_machine: WorkflowStateMachine,
    ) -> None:
        self._cards = cards
        self._queue = queue
        self._state_machine = state_machine

    async def execute(self, card_id: UUID, target_column: str) -> None:
        card = await self._cards.get_by_id(card_id)
        if card is None:
            raise CardNotFoundError(card_id)

        decision = self._state_machine.transition(card, target_column)
        card.column_id = decision.next_column
        await self._cards.save(card)

        if decision.trigger_agent is not None:
            await self._queue.enqueue_agent_run(card.id, decision.trigger_agent)
```

### D. FastAPI Router (`src/interfaces/api/`)
Router hanya berperan sebagai *thin HTTP adapter*: validasi input Pydantic -> panggil Use Case -> kembalikan response DTO. **Dilarang keras** menulis query SQLAlchemy atau logika transisi kolom di dalam router.

---

## 3. Pola Kanonik Frontend (`frontend/src/`)

Struktur folder berbasis fitur agar tidak menjadi tumpukan komponen acak:
```text
frontend/src/
├── app/                # Entrypoint, router, query client, auth guard
├── features/
│   ├── auth/           # Login view & auth hooks
│   ├── board/          # KanbanBoard, KanbanColumn, CardTile, CreateCardModal
│   └── drawer/         # CardDrawer, BriefTab, LiveLogTab, DiffTab, HandoffTab
├── components/ui/      # Primitif shadcn/ui (Radix UI) padat gaya Origin UI — jangan hand-rolled
├── lib/                # apiClient.ts, sseClient.ts, formatters.ts, utils.ts (cn)
└── styles/             # tokens.css (CSS variables Washi/Sumi/Tokiwa + token tema shadcn) & globals.css
```

Aturan ketat TypeScript & UI logic:
- **Strict TypeScript:** Dilarang menggunakan `any` atau `@ts-ignore`. Tipe API response didefinisikan eksplisit sesuai kontrak OpenAPI backend.
- **State Discipline:** Server state (projects, cards, runs, diff) dikelola oleh `@tanstack/react-query`. Hindari Redux/global store berat untuk state yang sebenarnya cukup hidup lokal di komponen atau URL (`?card=KMD-12`).
- **Component Size:** Pisahkan komponen jika melewati ~150 baris, tetapi jangan memecah komponen kecil menjadi puluhan file 10 baris yang sulit ditelusuri.
- **Component Library Discipline:** Kontrol interaktif/overlay wajib memakai primitif shadcn/ui (Radix UI) di `components/ui/` + `sonner` untuk toast. Dilarang membuat modal/drawer/select/dropdown hand-rolled dan dilarang memakai `framer-motion`/GSAP. Scafolding wajib `components.json`, alias `@/`, dan `cn(...)` dari `@/lib/utils`.
- **Kanban DnD Discipline:** Wajib `@dnd-kit/core` (`DragOverlay`, `PointerSensor` distance 6, `KeyboardSensor` + announcements, validasi `transitions.manual`). Dilarang HTML5 drag-and-drop bawaan dan dilarang `@dnd-kit/sortable` sebelum backend mendukung urutan intra-kolom.
- **Kontrak API/SSE/Diff:** Refaktor UI tidak boleh mengubah kontrak `apiClient.ts`, hooks React Query, `sseClient.ts`, maupun `diffParser.ts`.

---

## 4. Checklist Self-Audit Sebelum Commit
- [ ] Tidak ada file `utils.py` / `helpers.py` generik yang jadi tempat sampah fungsi acak.
- [ ] Tidak ada abstraksi yang hanya punya 1 implementasi kecuali memang `Port` di batas Clean Architecture (`db`, `queue`, `git`, `runner`).
- [ ] Seluruh error domain ditangani eksplisit dan tercatat di `structlog` dengan konteks `card_id` / `run_id`.
- [ ] Frontend memakai primitif shadcn/ui (Radix UI) di `components/ui/`, `sonner` untuk toast, `@dnd-kit/core` untuk Kanban DnD, dan `cn(...)` dari `@/lib/utils`.
- [ ] Kode lulus `uv run ruff check .`, `uv run mypy src`, dan `uv run pytest`; frontend lulus `npx tsc --noEmit` dan `npm run build`.