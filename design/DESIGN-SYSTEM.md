# Design System Anemo

Dasar: icon 5E (dua kelopak, krem + magenta). Semua warna turun dari tiga warna icon.

## Warna inti (dari icon)

| Nama | Hex | Peran |
|---|---|---|
| Krem | `#FFF4E6` | Latar hangat, permukaan terang |
| Magenta | `#D61F69` | Identitas merek (kelopak kiri di icon) |
| Plum | `#2B0A3D` | Teks utama mode terang, latar dasar mode gelap (kelopak kanan di icon) |

Magenta murni kurang kontras untuk teks kecil di atas krem, jadi aksen UI memakai versi yang disesuaikan per tema (tabel di bawah).

## Token tema

Sumber kebenaran: [`tokens.css`](tokens.css). Nama variabel sama dengan `style.css`.

| Token | Terang | Gelap | Dipakai untuk |
|---|---|---|---|
| `--bg` | `#FFFBF6` | `#1C0A26` | Latar editor |
| `--bg-alt` | `#FFF4E6` | `#231030` | Panel, pane preview |
| `--tabbar-bg` | `#F6E6D8` | `#2A1236` | Bilah tab |
| `--tabbar-fg` | `#6E5A7A` | `#C9B8D4` | Teks tab |
| `--fg` | `#2B0A3D` | `#F4E9F7` | Teks utama |
| `--fg-muted` | `#6E5A7A` | `#B5A3C0` | Teks sekunder |
| `--border` | `#EBD9CB` | `#3A2349` | Garis pemisah |
| `--accent` | `#C21A5C` | `#FF6FA8` | Tautan, fokus, tombol utama, tanda merek |
| `--accent-fg` | `#FFFFFF` | `#2B0A3D` | Teks di atas aksen |
| `--code-bg` | `#FBEBDA` | `#2B1638` | Blok dan kode inline |
| `--btn-hover` | `#F6E6D8` | `#33193F` | Hover tombol toolbar |
| `--alert-*` | amber | amber | Peringatan (file berubah di luar app). Tetap amber agar beda dari aksen |

## Kontras (WCAG)

Teks minimal 4,5:1, semua terpenuhi.

| Pasangan | Terang | Gelap |
|---|---|---|
| `--fg` / `--bg` | 16,8 | 15,9 |
| `--fg-muted` / `--bg` | 6,0 | 8,0 |
| `--tabbar-fg` / `--tabbar-bg` | 5,1 | 9,1 |
| `--accent` / `--bg` | 5,7 | 7,2 |
| `--accent-fg` / `--accent` | 5,8 | 6,7 |

`--border` sengaja lembut (1,3:1), hanya pemisah dekoratif.

## Penggunaan

- **Aksen = magenta, dipakai hemat**: tombol utama, fokus, tautan, tanda merek. Jangan untuk blok luas.
- **Permukaan hangat, bukan putih murni**: terang memakai krem, gelap memakai plum tua (bukan abu netral).
- **Bentuk**: sudut membulat seperti kelopak, tanpa sudut tajam. Pertahankan radius yang sudah ada di `style.css`.
- **Bayangan**: sangat tipis (`--shadow`), tanpa glow.
- **Tipografi**: tidak berubah.

## Tanda merek

- Logo di header: dua kelopak SVG (kiri `--accent`, kanan `currentColor`) agar ikut tema.
- Icon aplikasi: `icon.ico`. Sumber vektor `assets/anemo.svg`, dibuat ulang dengan `python assets/make_icon.py`.
- Di ukuran ≤32 px garis pemisah antar kelopak ditebalkan otomatis oleh skrip.
- Jangan tambahkan teks, bayangan, atau gradien ke icon.

## Cakupan penerapan

1. Ganti nilai `:root` dan `[data-theme="dark"]` di `style.css` dengan `tokens.css`.
2. Cek semua warna yang masih ditulis langsung (hex di luar variabel) di `style.css`.
3. Tema Milkdown (`--crepe-color-*`) sudah mengacu ke token, jadi ikut otomatis. Cek pilihan teks, tautan, kode, dan tabel.
4. Cek semua pasangan teks/latar di kedua tema, termasuk status "belum disimpan" dan peringatan.
5. Perbarui screenshot dan demo di README setelah tampilan final.
