# Design System Anemo

Dasar: icon 5E, dua kelopak. Dua warna icon jadi dua warna merek:

| Peran | Warna icon | Terang | Gelap | Dipakai untuk |
|---|---|---|---|---|
| **Primary** | Magenta (kelopak kiri) | `#D61F69` | `#FF6FA8` | Aksi dan status: tombol mode aktif, tautan, penanda belum-tersimpan, fokus, tombol utama peringatan |
| **Secondary** | Plum (kelopak kanan) | `#2B0A3D` | `#E2C9F5` (teks), `#43225C` (isi) | Struktur: judul, tab aktif, border kutipan, header tabel, tanda merek |

Permukaan netral dengan rona ungu tipis, supaya dua warna merek yang menonjol, bukan latarnya.

## Token

Sumber kebenaran: [`tokens.css`](tokens.css). Nama variabel sama dengan `style.css`.

| Token | Terang | Gelap | Dipakai untuk |
|---|---|---|---|
| `--bg` | `#FBFAFD` | `#15121D` | Latar editor |
| `--bg-alt` | `#F3F0F9` | `#1C1827` | Panel, kutipan |
| `--tabbar-bg` | `#EFEDF4` | `#1E1A29` | Bilah tab |
| `--fg` / `--fg-muted` | `#1F1830` / `#6B6382` | `#EDE9F5` / `#A59DBA` | Teks utama / sekunder |
| `--border` | `#E0DCEA` | `#2E2940` | Garis pemisah |
| `--code-bg`, `--btn-hover` | `#EFEAF7`, `#E8E3F1` | `#231E30`, `#2A2538` | Kode, hover |
| `--accent` / `--accent-fg` | `#D61F69` / `#FFF` | `#FF6FA8` / `#2B0A3D` | **Primary** dan teks di atasnya |
| `--secondary` | `#2B0A3D` | `#E2C9F5` | **Secondary** sebagai warna teks (judul) |
| `--secondary-bg` / `--secondary-fg` | `#2B0A3D` / `#F4E9F7` | `#43225C` / `#F4E9F7` | **Secondary** sebagai isi (tab aktif) |
| `--secondary-soft` | `#ECE6F3` | `#2D2140` | Latar lembut (header tabel) |

## Kontras (WCAG)

| Pasangan | Terang | Gelap |
|---|---|---|
| `--fg` / `--bg` | 16,4 | 15,5 |
| `--fg-muted` / `--bg` | 5,4 | 7,2 |
| `--accent` / `--bg` | 4,7 | 7,1 |
| `--accent-fg` / `--accent` | 4,9 | 6,7 |
| `--secondary` / `--bg` | 16,6 | 12,2 |
| `--secondary-fg` / `--secondary-bg` | 14,7 | 11,0 |

Catatan: magenta murni `#D61F69` di atas `--bg-alt` terang bernilai 4,4:1, sedikit di bawah 4,5. Jangan pakai untuk teks kecil di atas panel `--bg-alt`.

## Aturan

- **Primary untuk aksi dan status, secondary untuk struktur.** Keduanya selalu hadir bersama di layar.
- Jangan pakai primary untuk blok luas. Secondary boleh jadi isi (tab aktif), primary tidak.
- Sudut membulat seperti kelopak. Bayangan sangat tipis.
- Tipografi tidak berubah.

## Tanda merek

- Header: dua kelopak SVG. Kiri `--accent`, kanan `--secondary` (lewat `currentColor`).
- Icon aplikasi: `icon.ico`, dibuat dengan `python assets/make_icon.py`.
