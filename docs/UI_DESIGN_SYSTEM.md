# UI_DESIGN_SYSTEM.md — Kumido Taste & Anti-Slop UI Rules

**Kumido** adalah perangkat kendali operasional harian untuk insinyur dan pimpinan tim—bukan *landing page* startup AI. Antarmuka harus terasa seperti **meja kerja bengkel presisi Jepang (*craft tool*)**: tenang, padat informasi namun lega secara optik, tajam, cepat, dan bebas gimmik visual.

---

## 1. Palet Warna Resmi: *Washi, Sumi & Tokiwa* (Zero AI Colors)

### Warna yang DILARANG KERAS (Banned AI-Slop Palette)
Dilarang menggunakan warna atau efek berikut di mana pun dalam aplikasi:
- Tailwind `indigo-*`, `violet-*`, `purple-*`, `fuchsia-*`, atau gradasi biru-ungu / cyan-ungu.
- Biru SaaS generik (`#3B82F6`, `#2563EB`) sebagai warna utama merek.
- Efek *neon glow*, `backdrop-blur` glassmorphism berlebihan di atas latar bergradasi, atau *mesh gradient* latar belakang.
- Hitam murni (`#000000`) untuk teks/background dan abu-abu dingin default (`slate-*`) yang terasa generik.

### Design Tokens (`frontend/src/styles/tokens.css`)
Gunakan token CSS berikut sebagai satu-satunya sumber warna (diikat ke konfigurasi Tailwind):

```css
:root {
  /* Surfaces — Warm Washi Paper & Architectural Stone */
  --bg-canvas: #F5F2EB;        /* Latar utama board */
  --bg-surface: #FCFBF8;       /* Kartu Kanban, drawer, modal */
  --bg-column: #ECE8DF;        /* Jalur kolom Kanban & area sekunder */
  --bg-hover: #E4DFD4;         /* Interaksi hover halus */
  --border-hairline: #DCD6CA;  /* Garis batas utama 1px */
  --border-strong: #C2BBAE;    /* Fokus input / pemisah tegas */

  /* Typography — Sumi Charcoal Ink */
  --ink-primary: #1A1916;      /* Judul, teks utama */
  --ink-secondary: #57534A;    /* Label, deskripsi, tab non-aktif */
  --ink-muted: #878277;        /* Timestamp, metadata sekunder */

  /* Primary Brand Accent — Tokiwa Pine (Tenang & Berwibawa) */
  --accent-primary: #1F4E3D;   /* Tombol aksi utama, indikator tab aktif */
  --accent-hover: #173C2F;
  --accent-tint: #E4EFEA;      /* Highlight halus item terpilih */
  --accent-ink: #FCFBF8;

  /* Semantic Pigments — Muted Earthy Status (Bukan Neon) */
  --status-running-fg: #945D0E;
  --status-running-bg: #FBF1DF;
  --status-pass-fg: #215940;
  --status-pass-bg: #E5F1EA;
  --status-fail-fg: #B33A27;   /* Vermilion Seal (Shu-iro) untuk error/blocked/stop */
  --status-fail-bg: #FAEAE6;
  --status-idle-fg: #57534A;
  --status-idle-bg: #E8E3D9;

  /* Terminal & Git Diff — Dark Sumi Ink (Kontras tinggi untuk pembacaan kode) */
  --term-bg: #161614;
  --term-surface: #1F1F1B;
  --term-border: #2E2D28;
  --term-text: #EAE6DC;
  --term-muted: #8E8A7E;
  --diff-add-bg: #1B3025;
  --diff-add-fg: #7ED4A8;
  --diff-del-bg: #361D19;
  --diff-del-fg: #F29B8E;
}
```

---

## 2. Tipografi & Kedisiplinan Optik
- **UI Sans:** `Plus Jakarta Sans` atau `IBM Plex Sans` (fallback: `system-ui, sans-serif`). Gunakan *negative letter-spacing* ringan (`-0.015em`) pada judul halaman/drawer agar terlihat rapi.
- **Technical Monospace:** `JetBrains Mono` atau `IBM Plex Mono` wajib diterapkan pada:
  - Kode kartu (`KMD-12`), nama *branch* (`kumido/kmd-12`), *commit SHA*, *exit code*, durasi eksekusi, timestamp, *live log*, dan *git diff*.
  - Wajib mengaktifkan `font-variant-numeric: tabular-nums` pada angka dan kode agar kolom sejajar secara vertikal.
- **Hierarki Ketat (4 Ukuran Utama):**
  - Page / Drawer Title: `18px` (`font-semibold`)
  - Column Header / Section Title: `13px` (`font-semibold`, uppercase tracking `0.04em` untuk label kolom)
  - Card Title & Body: `14px` (`leading-snug`)
  - Metadata / Badge / Monospace ID: `12px`

---

## 3. Aturan Taste-Driven (Anti-Slop Craft Rules)

### Permukaan, Radius & Bayangan
- **Flat Tonal Layering:** Bangun kedalaman lewat perbedaan warna permukaan (`--bg-canvas` -> `--bg-column` -> `--bg-surface`) dan garis `1px solid var(--border-hairline)`.
- **Minimal Shadow:** Dilarang menggunakan `shadow-lg` atau `shadow-xl` pada kartu diam. Shadow tipis (`0 1px 2px rgba(26, 25, 22, 0.06)`) hanya dipakai saat kartu di-drag, pada dropdown, atau sisi tepi Side Drawer.
- **Radius Industrial:**
  - Badge / status pill kecil: `4px` (`rounded`)
  - Button & Input: `6px` (`rounded-md`)
  - Card & Column container: `8px` (`rounded-lg`)
  - Dilarang `rounded-2xl` / `rounded-3xl` untuk elemen kerja atau tombol berbentuk kapsul besar (`rounded-full`) untuk aksi utama.

### Anatomi Kanban Board & Kartu
- **Top Bar Ringkas (`56px`):** Hanya memuat logo teks **Kumido**, *project switcher* (`Select` Radix), tombol `+ New Card`, tombol `Plan Feature`, dan status autentikasi/logout. Tanpa *hero banner*, ucapan *"Welcome back!"*, atau statistik KPI palsu di atas papan.
- **Kolom Konsisten:** Lebar kolom `310px–320px`, header memuat label kolom, counter monospace `tabular-nums`, dan indikator mode/agent yang halus. Empty state kolom tenang tanpa ilustrasi dekoratif.
- **Kartu Padat & Jelas (Maks. 3 Baris Informasi):**
  1. Baris atas: Kode `KMD-12` (monospace) di kiri + indikator status ringkas di kanan (`RUNNING`, `BLOCKED`, `READY`).
  2. Baris tengah: Judul kartu maksimal 2 baris (`line-clamp-2`).
  3. Baris bawah: Metadata tenang (role agent aktif seperti `coder`/`qa`, hitungan *retry* hanya muncul jika `retry_count > 0`).
- **Tanpa Aksi Mengganggu di Kartu:** Jangan menaruh 4–5 tombol ikon di tiap kartu. Klik kartu untuk membuka *Wide Side Drawer*.

### Wide Side Drawer (`680px–780px` pada Desktop)
- **Sticky Header:** Menampilkan kode `KMD-12`, badge status, chip branch monospace yang dapat diklik untuk menyalin nama branch (dengan Tooltip dan toast `sonner`), judul kartu, serta aksi kontekstual sesuai status. Saat `RUNNING`, tampil **Stop Run** (`--status-fail-fg`). Pada kolom approval manual, tampil dua aksi berdampingan: **Approve (Keep Branch)** (`variant="secondary"`) dan **Approve & Merge** (`variant="default"` / `--accent-primary`), masing-masing menampilkan indikator pending hanya pada mode yang sedang diproses. Error `409` (misalnya working tree `default_branch` kotor) wajib ditampilkan di `Alert` dalam drawer sekaligus toast, dengan teks dari `detail` API.
- **Tab Bar Berbasis Garis Bawah:** 4 tab sejajar (`Brief`, `Live Log`, `Git Diff`, `Handoff`) dengan garis bawah `2px solid var(--accent-primary)` pada tab aktif—bukan tombol kotak berlatar warna-warni. Toolbar `Git Diff` juga menampilkan chip branch click-to-copy dengan kontras token terminal (`--term-muted` / `--term-text`).

### AI Planner Dialog (`Plan Feature`)
- Tombol **Plan Feature** di Top Bar membuka `Dialog` shadcn/Radix dengan dua area: daftar plan project (status badge, ringkasan prompt, plan terpilih disimpan di query `?plan=<id>`) dan workspace detail plan.
- Form prompt memakai `Textarea` + `Label`; plan `DRAFTING` menampilkan live log terminal `PlanLogView` yang mengikuti SSE dan berhenti saat status terminal. Plan `FAILED` menampilkan pesan error, log tersimpan, dan tombol **Retry**.
- Saat `READY_FOR_REVIEW`, draft cards ditampilkan padat dan dapat diedit judul/brief/acceptance criteria/target files, diurutkan, dipilih, ditambah, atau dihapus memakai primitif `Input`, `Textarea`, `Checkbox`, `Button`, dan `Label`; area gulir memakai kontainer `scroll-slim` yang sudah ada. Semua edit draft yang belum tersimpan di-PATCH otomatis sebelum approve atau revise.
- Aksi utama: **Add N Cards** (`variant="default"`, hanya aktif bila minimal satu draft terpilih) menginvalidasi query kartu board dan daftar plan setelah sukses; **Revise** mengirim feedback; **Discard** membuang plan tanpa membuat kartu (tombol nonaktif saat aksi berjalan).
- Badge status dan seluruh angka/ID plan memakai token semantik muted serta font monospace `tabular-nums`; dilarang menambah overlay, select, atau dropdown di luar `components/ui/`.

### Create Project Modal — Local Folder Picker
- Modal memakai `Dialog` shadcn/Radix dengan daftar folder di dalam `ScrollArea` (tinggi tetap, baris padat) dan tombol ikon refresh (`RefreshCw`) di kanan label **Project folder**.
- Tiap baris menampilkan nama folder, path relatif monospace (`tabular-nums`), dan badge status: `Git: <branch>` (nada `ready`), `No Git` (nada `neutral`), `No commits` (nada `neutral`), serta `Dirty` (nada `blocked`).
- Bila `!is_git_repo || !has_commits`, tampilkan tombol satu klik **Init Git** (belum repo) atau **Init Commit** (repo tanpa commit) langsung di baris tersebut; selama proses tampilkan spinner dan nonaktifkan tombol. Setelah sukses, status folder diperbarui tanpa menutup modal.
- Empty state saat `PROJECTS_ROOT` tidak berisi folder wajib informatif: jelaskan bahwa folder harus dibuat langsung di bawah `PROJECTS_ROOT` (di-mount ke `/projects` di Docker) lalu tekan refresh.
- Memilih folder otomatis mengisi **Name**, **Slug**, dan **Default Branch** (dapat diedit); tombol **Create project** nonaktif sampai folder terpilih adalah repo Git yang memiliki minimal satu commit dan field wajib terisi. Error `400`/`422` dari API ditampilkan lewat `Alert`.
- Dilarang membuat daftar folder atau pemilih modal hand-rolled di luar primitif `components/ui/`.
- **Live Log Terminal:** Gunakan permukaan gelap `--term-bg` penuh di dalam tab, tampilkan nomor baris atau timestamp redup, auto-scroll jika user berada di paling bawah, dan tampilkan tombol mengambang kecil `Jump to latest` jika user menggulir ke atas.

### Ikon & Gerakan (*Motion*)
- **Satu Keluarga Ikon:** Gunakan hanya `lucide-react` (ukuran konsisten `15px`–`16px`, `strokeWidth={1.75}`). **Dilarang keras** menggunakan emoji (`🚀`, `✨`, `🤖`, `🔥`) sebagai ikon UI di tombol, tab, atau header.
- **Transisi Fungsional:** Durasi cepat `120ms–160ms ease-out`. Dilarang animasi *bounce*, *scale-105* pada hover kartu, atau efek *shimmer* berlebihan. Untuk indikator `RUNNING`, cukup titik status `6px` berwarna `--status-running-fg` dengan *opacity pulse* pelan.

---

## 4. Component Library Policy — 100% Gratis & Ringan (STRICT)
- Seluruh kontrol interaktif dan overlay (`Button`, `Badge`, `Input`, `Textarea`, `Label`, `Dialog`, `Sheet`, `Select`, `DropdownMenu`, `Tabs`, `ScrollArea`, `Separator`, `Tooltip`, `Alert`, `Toast`) **WAJIB** dibangun memakai primitif **shadcn/ui (Radix UI)** di `frontend/src/components/ui/` dengan proporsi padat bergaya **Origin UI**, dan `sonner` untuk toast.
- **Dilarang keras** membuat modal, drawer, select, atau dropdown interaktif *hand-rolled* dari nol.
- **Dilarang** memasang library berbayar maupun runtime animasi berat (`framer-motion`, `motion`, GSAP).
- Setiap komponen yang diambil dari registry eksternal (shadcn / Origin UI) wajib langsung dibersihkan dari:
  - warna hardcoded, gradasi, `shadow-lg`/`shadow-xl`, `rounded-2xl`/`rounded-3xl`,
  - impor Next.js (`next/link`, `next/image`),
  lalu diikat **100%** ke variabel CSS di `frontend/src/styles/tokens.css` (termasuk pemetaan token tema shadcn: `--background`, `--foreground`, `--card`, `--popover`, `--primary`, `--secondary`, `--muted`, `--accent`, `--destructive`, `--border`, `--input`, `--ring`, `--radius`).
- Gunakan `<Toaster />` dari `sonner` di root aplikasi untuk notifikasi tenang (copy branch, create/approve card, stop run, atau error `409`).

## 5. Kanban Drag-and-Drop Policy (STRICT)
- Interaksi papan Kanban wajib memakai **`@dnd-kit/core`** dengan:
  - `DragOverlay` untuk pratinjau kartu saat di-drag,
  - `PointerSensor` dengan `activationConstraint: { distance: 6 }` agar klik kartu tetap membuka Side Drawer (`?card=<uuid>`),
  - `KeyboardSensor` lengkap dengan pengumuman aksesibilitas (`accessibility.announcements`) sehingga kartu dapat diangkat, dipindah antar kolom dengan tombol panah, dijatuhkan, atau dibatalkan (`Escape`),
  - validasi target drop berbasis `transitions.manual` dari kolom asal workflow.
- **Dilarang** memakai HTML5 drag-and-drop bawaan (`draggable`, `onDrop`, `onDragStart`, `onDragOver`, `onDragLeave`, `dataTransfer`).
- **Dilarang** menambah `@dnd-kit/sortable` sebelum backend menyimpan urutan intra-kolom.
- Hanya kolom target valid yang mendapat highlight tenang saat hover (`--accent-primary` border + `--accent-tint` background). Kartu pada kolom tanpa transisi manual wajib `disabled: true` pada `useDraggable`.
- Pratinjau `DragOverlay` memakai elevasi tipis khusus drag (tanpa `shadow-xl`/`shadow-2xl`, tanpa rotasi berlebihan, tanpa `scale-105`) dengan `dropAnimation` cepat (`140ms ease-out`); kartu sumber meredup (`opacity-40`) selama di-drag. Tombol pemicu `MoveMenu` wajib menghentikan propagasi pointer (`onPointerDown` `stopPropagation`).

## 6. Frontend Scaffolding Rule (STRICT)
- Wajib memakai `frontend/components.json`, path alias `@/` di `tsconfig.json` dan `vite.config.ts`, serta utilitas `cn(...)` (`clsx` + `tailwind-merge`) di `frontend/src/lib/utils.ts`.
- Jangan menggandakan helper class-name di file lain; seluruh penggabungan className komponen memakai `cn(...)`.

---

## 7. Hard Anti-Slop Audit (Wajib Dicek Setiap Perubahan UI)
Sebelum menyelesaikan task UI apa pun, pastikan:
- [ ] Tidak ada warna ungu/indigo/neon/gradasi AI di seluruh `frontend/src/`.
- [ ] Tidak ada emoji di label UI, heading, atau tombol.
- [ ] Tidak ada `shadow-lg`/`shadow-xl` pada kartu diam, `rounded-2xl`/`rounded-3xl`, maupun `framer-motion`.
- [ ] Tidak ada teks generik ala AI (*"Supercharge your workflow"*, *"AI-powered magic"*, *"Let our agents handle it"*). Gunakan microcopy operasional singkat (*"No active runs"*, *"Waiting for QA verdict"*, *"2 files changed"*).
- [ ] Semua angka, kode `KMD-*`, timestamp, log, diff, path folder, dan nama branch memakai font monospace (`JetBrains Mono`) + `tabular-nums`.
- [ ] Seluruh kontrol interaktif/overlay berasal dari primitif shadcn/Radix di `frontend/src/components/ui/`; tidak ada modal/drawer/select/dropdown hand-rolled.
- [ ] Folder picker menampilkan badge status Git yang benar, aksi `Init Git`/`Init Commit` satu klik, empty state `PROJECTS_ROOT`, dan header drawer menampilkan branch click-to-copy serta dua aksi approval yang jelas.
- [ ] Drag-and-drop Kanban memakai `@dnd-kit/core` tanpa atribut HTML5 drag bawaan dan tanpa `@dnd-kit/sortable`.
- [ ] AI Planner memakai `Dialog`/`Checkbox`/`Input`/`Textarea` Radix, auto-PATCH draft sebelum approve/revise, dan menutup SSE saat status terminal.
- [ ] Tampilan tetap rapi di layar desktop lebar tanpa *horizontal overflow* di luar area scroll Kanban.