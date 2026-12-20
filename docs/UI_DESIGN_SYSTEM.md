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
- **Top Bar Ringkas (`52px`):** Hanya memuat logo teks **Kumido**, *project switcher*, tombol `+ New Card`, dan status autentikasi/logout. Tanpa *hero banner*, ucapan *"Welcome back!"*, atau statistik KPI palsu di atas papan.
- **Kartu Padat & Jelas (Maks. 3 Baris Informasi):**
  1. Baris atas: Kode `KMD-12` (monospace) di kiri + indikator status ringkas di kanan (`RUNNING`, `BLOCKED`, `READY`).
  2. Baris tengah: Judul kartu maksimal 2 baris (`line-clamp-2`).
  3. Baris bawah: Metadata tenang (role agent aktif seperti `coder`/`qa`, hitungan *retry* hanya muncul jika `retry_count > 0`).
- **Tanpa Aksi Mengganggu di Kartu:** Jangan menaruh 4–5 tombol ikon di tiap kartu. Klik kartu untuk membuka *Wide Side Drawer*.

### Wide Side Drawer (`680px–780px` pada Desktop)
- **Sticky Header:** Menampilkan kode `KMD-12`, nama branch (klik untuk copy), judul kartu, dan 1 aksi kontekstual utama sesuai status (misalnya tombol **Stop Run** berwarna `--status-fail-fg` saat `RUNNING`, atau **Approve & Merge** berwarna `--accent-primary` saat `ready_to_approve`).
- **Tab Bar Berbasis Garis Bawah:** 4 tab sejajar (`Brief`, `Live Log`, `Git Diff`, `Handoff`) dengan garis bawah `2px solid var(--accent-primary)` pada tab aktif—bukan tombol kotak berlatar warna-warni.
- **Live Log Terminal:** Gunakan permukaan gelap `--term-bg` penuh di dalam tab, tampilkan nomor baris atau timestamp redup, auto-scroll jika user berada di paling bawah, dan tampilkan tombol mengambang kecil `Jump to latest` jika user menggulir ke atas.

### Ikon & Gerakan (*Motion*)
- **Satu Keluarga Ikon:** Gunakan hanya `lucide-react` (ukuran konsisten `15px`–`16px`, `strokeWidth={1.75}`). **Dilarang keras** menggunakan emoji (`🚀`, `✨`, `🤖`, `🔥`) sebagai ikon UI di tombol, tab, atau header.
- **Transisi Fungsional:** Durasi cepat `120ms–160ms ease-out`. Dilarang animasi *bounce*, *scale-105* pada hover kartu, atau efek *shimmer* berlebihan. Untuk indikator `RUNNING`, cukup titik status `6px` berwarna `--status-running-fg` dengan *opacity pulse* pelan.

---

## 4. Hard Anti-Slop Audit (Wajib Dicek Saat M5)
Sebelum menyelesaikan task UI apa pun, pastikan:
- [ ] Tidak ada warna ungu/indigo/neon/gradasi AI di seluruh `frontend/src/`.
- [ ] Tidak ada emoji di label UI, heading, atau tombol.
- [ ] Tidak ada teks generik ala AI (*"Supercharge your workflow"*, *"AI-powered magic"*, *"Let our agents handle it"*). Gunakan microcopy operasional singkat (*"No active runs"*, *"Waiting for QA verdict"*, *"2 files changed"*).
- [ ] Semua angka, kode `KMD-*`, timestamp, dan log memakai font monospace + `tabular-nums`.
- [ ] Tampilan tetap rapi di layar desktop lebar tanpa *horizontal overflow* di luar area scroll Kanban.