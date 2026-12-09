# Baseline startup Anemo (Python)

Angka di sini dihasilkan oleh `scripts/bench_startup.ps1`, skrip yang sama yang
dipakai untuk mengukur hasil Tauri di T9. Jangan menulis angka dari perasaan:
jalankan ulang skrip, lalu ganti tabelnya.

## Mesin dan build

- Tanggal pengukuran: 2026-12-09
- Mesin: AMD Ryzen AI 5 340 w/ Radeon 840M
- RAM: 23,3 GB
- OS: Windows 11 Home Single Language, versi 10.0.26300 (build 26300)
- Shell aplikasi: Python 3.13.13, pywebview (edgechromium/WebView2), PyInstaller 6.21.0 (onedir)
- Ukuran jendela saat diukur: 1280x800 (ukuran default; state jendela tidak dikosongkan)
- Basis kode: `965180d` ("Add task plan for fast startup (Tauri shell migration)").
  Instrumentasi T1 (`app.py`, `script.js`, `scripts/bench_startup.ps1`) ada di commit
  yang memuat dokumen ini.
- Cara build:

  ```powershell
  python -m PyInstaller "Anemo.spec" --noconfirm --clean
  ```

- Cara ukur:

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bench_startup.ps1 `
      -Exe dist\Anemo\Anemo.exe -Runs 5
  ```

## Titik ukur

| Titik | Arti |
|---|---|
| `window` | Proses `Anemo.exe` sudah punya jendela native utama (`MainWindowHandle != 0`), dipoll tiap 10 ms. |
| `editor` | Dokumen pertama sudah tampil di textarea dan editor teks siap diketik (bukan DOM kosong). |
| `rich` | Editor kaya Milkdown (Crepe) sudah terpasang di pane preview dan menampilkan isi dokumen. |

`editor` dan `rich` dikirim frontend sebagai epoch milidetik absolut
(`performance.timeOrigin + performance.now()`) lewat `POST /api/bench-mark`, lalu
dikurangi waktu start yang dicatat skrip sebelum `Start-Process`. Instrumentasi
hanya aktif bila env var `ANEMO_BENCH_FILE` diset; tanpa itu `index.html` tidak
disuntik dan endpoint tidak menerima apa pun.

## Baseline Python (5 run hangat)

Run yang dihitung adalah 5 start hangat setelah satu rangkaian pemanasan.
Rangkaian pertama memang dingin: run pertamanya 4624 ms untuk `window`, jadi
tidak dipakai sebagai baseline.

| Run | window (ms) | editor (ms) | rich (ms) |
|---|---|---|---|
| 1 | 2155 | 3043 | 3132 |
| 2 | 2073 | 3006 | 3106 |
| 3 | 1868 | 2669 | 2748 |
| 4 | 1724 | 2628 | 2710 |
| 5 | 2043 | 3146 | 3263 |

### Ringkasan

| Titik | Python baseline median (ms) | min (ms) | max (ms) | Tauri (T9) median (ms) | min (ms) | max (ms) |
|---|---|---|---|---|---|---|
| window | 2043 | 1724 | 2155 | | | |
| editor | 3006 | 2628 | 3146 | | | |
| rich | 3106 | 2710 | 3263 | | | |

Selisih median: `editor - window` = 963 ms, `rich - editor` = 100 ms.
Urutan yang diharapkan terpenuhi: `window < editor <= rich`.

`editor` pada baseline ini masih memuat parse `rich-editor.js` (2,7 MB) yang
dimuat sinkron sebelum `script.js`; itu sebabnya `editor` jauh di atas `window`.
T2 yang menurunkan angka ini.

## Setelah T2: bundle rich dimuat setelah editor teks siap

T2 memindahkan `rich-editor.js` (2,7 MB) dan `rich-editor.css` keluar dari
`index.html`. Keduanya dimuat lewat satu promise bersama setelah dokumen pertama
tampil, jadi pane preview memakai preview biasa sampai Milkdown benar-benar
terpasang. Skrip benchmark tidak berubah.

- Tanggal pengukuran: 2026-12-09
- Basis kode: T2 (commit yang memuat dokumen ini)
- Metode: sama seperti baseline, 5 start hangat. Seperti baseline, rangkaian
  pertama setelah build dingin (run pertama 4111 ms `editor`), jadi angka di
  bawah diambil dari rangkaian hangat setelah tiga rangkaian pemanasan.

| Run | window (ms) | editor (ms) | rich (ms) |
|---|---|---|---|
| 1 | 1528 | 2085 | 2300 |
| 2 | 1295 | 1905 | 2156 |
| 3 | 1419 | 2012 | 2350 |
| 4 | 1504 | 2121 | 2346 |
| 5 | 1536 | 2180 | 2492 |

### Ringkasan setelah T2

| Titik | Median (ms) | min (ms) | max (ms) | Baseline median (ms) | Selisih median |
|---|---|---|---|---|---|
| window | 1504 | 1295 | 1536 | 2043 | -539 |
| editor | 2085 | 1905 | 2180 | 3006 | -921 |
| rich | 2346 | 2156 | 2492 | 3106 | -760 |

`editor` turun dari **3006 ms menjadi 2085 ms** (-921 ms, -30,6%), dan
`editor - window` turun dari 963 ms menjadi 581 ms. Parse 2,7 MB tidak lagi
menghalangi editor teks; biayanya pindah ke antara `editor` dan `rich`
(261 ms untuk unduh + parse + mount Milkdown), yang sebelumnya hanya 100 ms
karena bundle sudah di-parse sebelum editor siap.

Semua `test_*.py` lulus pada build ini, termasuk `test_rich_preview.py` dan
`test_packaged_exe.py`.

## T3 kerangka Tauri (belum /api penuh)

T3 memasang shell Tauri 2 di `src-tauri/`. Frontend tidak diubah dan tidak lewat
bundler: `index.html`, `script.js`, `style.css`, `rich-editor.js`, dan
`rich-editor.css` di-embed dari root repo dengan `include_bytes!`, lalu disajikan
server HTTP sementara (`tiny_http`, `127.0.0.1`, port acak). Server T3 baru
menyediakan halaman/aset, `POST /api/bench-mark`, `GET /api/settings` (`{}`), dan
`GET /api/open-events` (`{"paths":[]}`). Endpoint `/api` lain masih 404; port
penuh ada di T4. Karena `/api/file` belum ada, isi file contoh tidak termuat,
tetapi editor dan rich preview tetap siap dan mengirim tanda benchmark.

- Tanggal pengukuran: 2026-12-09
- Basis kode: T3 (commit yang memuat dokumen ini)
- Exe: `src-tauri/target/release/Anemo.exe`
- Cara build (toolchain Rust di `C:\Users\LENOVO\.cargo\bin`):

  ```powershell
  npx --yes @tauri-apps/cli@^2 build --no-bundle
  ```

- Cara ukur:

  ```powershell
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\bench_startup.ps1 `
      -Exe src-tauri\target\release\Anemo.exe -Runs 5
  ```

- Metadata exe (dicek lewat `VersionInfo`): ProductName `Anemo`,
  FileDescription `Anemo`, FileVersion/ProductVersion `1.0.0`,
  OriginalFilename `Anemo.exe`.
- Ukuran `Anemo.exe`: 6.382.592 byte (6,38 MB). Folder `src-tauri/target/release`
  berisi 1.283.823.690 byte dalam 3.463 file, tetapi itu pohon build (dependency,
  PDB, objek), bukan ukuran app terpasang; ukuran terpasang diukur di T8/T9.

Satu run pemanasan sebelum lima run terukur menghasilkan window 101 ms,
editor 696 ms, rich 881 ms.

| Run | window (ms) | editor (ms) | rich (ms) |
|---|---|---|---|
| 1 | 109 | 700 | 874 |
| 2 | 46 | 618 | 827 |
| 3 | 46 | 612 | 806 |
| 4 | 39 | 659 | 858 |
| 5 | 63 | 640 | 826 |

### Ringkasan T3

| Titik | Median (ms) | min (ms) | max (ms) |
|---|---|---|---|
| window | 46 | 39 | 109 |
| editor | 640 | 612 | 700 |
| rich | 827 | 806 | 874 |

Untuk perbandingan sementara, median Python setelah T2 adalah window 1504 ms,
editor 2085 ms, rich 2346 ms. Angka T3 belum final: T4 menambahkan `/api` penuh
(muat/simpan file sungguhan), T6 menambah pemulihan posisi/ukuran jendela, dan T9
mengukur app terpasang. Kolom Tauri (T9) di tabel baseline sengaja belum diisi.

## Ukuran paket

| Bagian | Python baseline | Tauri (T9) |
|---|---|---|
| Total `dist\Anemo` | 31.241.915 byte (31,24 MB) | |
| Isi `_internal` | 25.920.003 byte (25,92 MB) | |
| Jumlah file | 201 | |
| Installer | belum diukur (T8) | |

Ukuran memakai 1 MB = 1.000.000 byte.

## Target akhir proyek (untuk dibandingkan di T9)

| Titik | Target |
|---|---|
| window | <= 600 ms |
| editor | <= 800 ms |
| rich | <= 1300 ms |
| Folder app terpasang | <= 12 MB |
