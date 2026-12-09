# Task: Anemo ringan dan cepat saat startup

Dokumen kerja untuk agent AI dan kontributor. Kerjakan task **berurutan sesuai dependensi**.
Setiap task selesai = di-commit dan di-push (lihat `AGENTS.md`), lalu centang status di file ini
dalam commit yang sama.

## Tujuan

App yang **benar-benar** ringan dan cepat. **Splash screen dilarang**, termasuk trik lain yang hanya
membuat app *terasa* cepat padahal tidak.

## Kondisi awal (diukur 2026-12-09, laptop dev, start hangat)

| Bagian | Waktu |
|---|---|
| Interpreter Python (PyInstaller onedir) | ~0,3 s |
| `pythonnet` + .NET WinForms (dipakai pywebview) | **~1,2 s** |
| WebView2 menyala | ~0,5 s |
| Parse `rich-editor.js` (2,7 MB) sebelum editor siap | ~0,3–0,5 s |
| **Jendela pertama muncul** | **1,7–2,2 s** |

Ukuran `dist/Anemo`: ~31 MB (`_internal` 26 MB).

## Keputusan arsitektur

- **Shell Python (pywebview + PyInstaller) diganti Tauri 2 (Rust).** Penyebab utama lambatnya adalah
  .NET di dalam pywebview, bukan bahasanya. Mengoptimalkan bundle PyInstaller tidak dikerjakan
  karena akan dibuang.
- **Frontend tidak ditulis ulang.** `index.html`, `script.js`, `style.css`, `rich-editor.*` tetap dipakai.
- **Kontrak HTTP `/api/*` dipertahankan persis sama** (server lokal di `127.0.0.1`, port acak), supaya
  `script.js` dan test end-to-end yang ada tetap berlaku. Mengganti ke IPC Tauri boleh dipertimbangkan
  nanti, **bukan** bagian dari pekerjaan ini.
- Exe tetap bernama `Anemo.exe`, AppUserModelID tetap `Anemo.Editor`, pengaturan tetap di
  `%APPDATA%\Anemo\settings.json` (format sama).
- Installer tetap Inno Setup `installer/Anemo.iss`. **`AppId` jangan diganti.** Aturan registry di
  `AGENTS.md` tetap berlaku: Rust juga **tidak boleh** menulis registry.

## Target akhir (acceptance proyek)

Diukur dengan skrip dari T1, median 5 kali start hangat di laptop dev:

- Jendela muncul: **≤ 0,6 s**
- Editor teks siap diketik: **≤ 0,8 s**
- Rich preview siap: **≤ 1,3 s**
- Ukuran folder app terpasang: **≤ 12 MB** (di luar WebView2 runtime)
- Semua test `test_*.py` lulus.

## Ringkasan dan urutan

| ID | Judul | Bergantung pada | Status |
|---|---|---|---|
| T1 | Skrip benchmark startup + baseline | – | [x] |
| T2 | Muat `rich-editor.js` setelah editor teks siap | T1 | [x] |
| T3 | Kerangka Tauri 2 yang menampilkan frontend | T1 | [x] |
| T4 | Port server `/api/*` ke Rust (kontrak identik) | T3 | [x] |
| T5 | Satu instance + buka file dari Explorer | T4 | [x] |
| T6 | Simpan/pulihkan posisi dan ukuran jendela | T3 | [x] |
| T7 | Test berjalan terhadap backend Rust | T4, T5 | [x] |
| T8 | Build, installer, dan pembersihan Python | T5, T6, T7 | [x] |
| T9 | Pengukuran akhir dan laporan | T2, T8 | [x] |

T2 dan T3 bisa dikerjakan paralel. T6 bisa paralel dengan T4/T5.

---

## T1. Skrip benchmark startup + baseline

**Tujuan:** angka yang bisa diulang, bukan perasaan. Semua task lain diukur dengan skrip ini.

**Kerjakan:**
- Buat `scripts/bench_startup.ps1 -Exe <path> [-Runs 5]`. Untuk tiap run: tutup Anemo yang berjalan,
  start exe dengan file `.md` contoh (buat di folder temp), catat tiga titik waktu:
  1. **window** — `MainWindowHandle` proses tidak nol.
  2. **editor** — editor teks siap diketik.
  3. **rich** — rich preview (Milkdown) sudah terpasang.
- Untuk titik 2 dan 3, frontend memberi sinyal **hanya jika** env var `ANEMO_BENCH_FILE` diset:
  tulis baris `editor <ms>` / `rich <ms>` ke file itu (lewat endpoint khusus bench atau cara lain yang
  aman). Tanpa env var, tidak ada perilaku tambahan sama sekali.
- Keluarkan median dan min/max per titik.
- Catat baseline versi Python saat ini di `docs/perf/startup.md` (tanggal, spesifikasi mesin, angka,
  ukuran `dist/Anemo`).

**Selesai jika:** skrip jalan terhadap `dist\Anemo\Anemo.exe`, hasil baseline ter-commit.

---

## T2. Muat `rich-editor.js` setelah editor teks siap

**Konteks:** `index.html` memuat `rich-editor.js` (2,7 MB) secara sinkron sebelum `script.js`. Editor
teks baru bisa dipakai setelah bundle itu selesai di-parse. `initRichEditor()` di `script.js` dipanggil
saat startup dan `RICH_AVAILABLE` mengandalkan bundle sudah ada.

**Kerjakan:**
- Hapus `<script src="rich-editor.js">` dan `<link rel="stylesheet" href="rich-editor.css">` yang
  memblokir. Muat keduanya secara dinamis **setelah** editor teks dan file pertama tampil.
- Ubah `RICH_AVAILABLE` / `initRichEditor()` agar menunggu bundle termuat (satu promise, tidak boleh
  memuat dua kali, tidak boleh membuat dua editor).
- Sampai bundle siap, pane preview menampilkan preview biasa (`preview`). Teks yang diketik selama
  bundle dimuat **tidak boleh hilang** dan harus ikut masuk ke rich editor (`pushToRich`).
- Kalau bundle gagal dimuat, app tetap jalan dengan preview biasa.
- Ini **bukan** splash: konten asli tampil dan bisa diedit lebih awal.

**Selesai jika:** angka **editor** di T1 turun dibanding baseline, semua `test_*.py` lulus, termasuk
`test_rich_preview.py`.

---

## T3. Kerangka Tauri 2 yang menampilkan frontend

**Kerjakan:**
- Buat proyek Tauri 2 di `src-tauri/`. Frontend dibaca dari root repo (tanpa bundler, tanpa npm build).
- Satu jendela, judul `Anemo` atau `<nama file> - Anemo`, `min_size` 760×480, ukuran default 1280×800,
  ikon `icon.ico`.
- Nama exe hasil build: `Anemo.exe`. Isi metadata versi Windows mengikuti `version_info.txt`.
- Set AppUserModelID `Anemo.Editor` sedini mungkin di `main`.
- Profil release: `opt-level = "s"` atau `"z"`, `lto = true`, `codegen-units = 1`, `strip = true`,
  `panic = "abort"`. Jangan memasang plugin Tauri yang tidak dipakai.
- Untuk task ini frontend boleh dimuat dari server sementara; server sungguhan ada di T4.

**Selesai jika:** `cargo tauri build` menghasilkan `Anemo.exe` yang membuka jendela dengan UI Anemo.
Catat angka **window** dari T1.

---

## T4. Port server `/api/*` ke Rust (kontrak identik)

**Sumber kebenaran:** `app.py` (kelas `Handler`, `ReusableServer`, fungsi `settings_path`,
`migrate_legacy_settings`, `file_revision`). Baca seluruhnya sebelum mulai.

**Kerjakan:** server HTTP kecil di `127.0.0.1`, port acak (pakai crate ringan, misalnya `tiny_http`;
hindari runtime async besar kalau tidak perlu). Jendela Tauri memuat `http://127.0.0.1:<port>/`
(+ `?path=<file>` bila dibuka dengan file). Endpoint dan perilaku yang **harus sama**:

| Endpoint | Perilaku |
|---|---|
| `GET /`, file statis | Sajikan `index.html`, `script.js`, `style.css`, `rich-editor.*`. Boleh di-embed ke exe. |
| `GET /api/file?path=` | Hanya ekstensi `.md .markdown .mdown .txt`. Baca UTF-8 (byte tak valid diganti). Balas `name, path, content, revision, mtime`. Ulangi baca bila revisi berubah saat dibaca (maks 3 kali). |
| `POST /api/save?path=&base_rev=` | 409 `{"error":"conflict","message":"File sudah berubah di luar Anemo.","revision":...}` bila `base_rev` bukan `-` dan berbeda dari revisi di disk. Tulis apa adanya, tanpa mengubah newline. Balas `ok, revision, mtime`. |
| `GET /api/settings` | Isi `settings.json`, atau `{}` bila tidak ada/rusak. |
| `POST /api/settings` | Gabungkan (shallow merge) dengan isi lama, lalu simpan. |
| `GET /api/image?path=` | Hanya ekstensi gambar di `ALLOWED_IMAGE_EXT` dengan MIME yang sama. `Cache-Control: no-store`. |
| `POST /api/upload-image?name=&dir=` | Bersihkan nama (alnum, `-`, `_`), ekstensi tak dikenal → `.png`, nama bentrok → `-1`, `-2`, .... Tanpa `dir` → `%APPDATA%\Anemo\pasted-images`. |
| `GET /api/open-events` | Kembalikan lalu kosongkan antrian path yang menunggu (lihat T5). Wajib lolos cek `is_local_request`. |

- **Format revisi sama persis:** `"{mtime_ns:x}-{size:x}"`.
- Semua respons JSON memakai `Content-Type: application/json; charset=utf-8` dan `Cache-Control: no-store`.
- Cek keamanan `is_local_request` (Host, Origin, `Sec-Fetch-Site`, Referer) dipindahkan persis.
- `GET /api/instance` dan `POST /api/open-events` (handoff antar-proses) **tidak** di-port bila T5
  memakai plugin single-instance. Tulis keputusan itu di commit.
- Migrasi `%APPDATA%\MD Editor` → `%APPDATA%\Anemo` tetap ada.
- Tambah unit test Rust untuk: format revisi, filter ekstensi, konflik 409, penamaan upload, merge settings.

**Selesai jika:** frontend berjalan penuh di Tauri (buka, edit, simpan, konflik, gambar, tema, tab),
unit test Rust lulus.

---

## T5. Satu instance + buka file dari Explorer

**Konteks:** sekarang `app.py` memakai mutex kernel + handoff HTTP dengan HMAC agar membuka file kedua
dari Explorer masuk sebagai tab baru di jendela yang sudah ada.

**Kerjakan:**
- Pakai `tauri-plugin-single-instance`. Proses kedua mengirim argv ke proses pertama lalu keluar.
- Proses pertama: validasi path (absolut, ekstensi diizinkan), masukkan ke antrian yang dibaca
  `GET /api/open-events`, lalu pulihkan jendela bila diminimize dan bawa ke depan.
- Buka tanpa argumen saat app sudah berjalan → cukup fokus ke jendela.
- Jangan menjalankan JS dari Rust untuk membuka file; tetap lewat antrian yang di-poll frontend.
- Hapus logika `runtime.json`, karena tidak diperlukan lagi.

**Selesai jika:** dua kali buka `.md` berbeda dari Explorer/command line → satu jendela, dua tab,
jendela ke depan. Membuka lima file cepat berturut-turut tidak menghasilkan jendela kedua maupun tab ganda.

---

## T6. Simpan/pulihkan posisi dan ukuran jendela

**Kerjakan:**
- Simpan ke key `window` di `settings.json` dengan format sama seperti sekarang:
  `{"maximized", "width", "height", "x", "y"}`. Simpan saat jendela ditutup.
- Saat start, terapkan sebelum jendela ditampilkan (tidak ada kedipan pindah posisi).
- Posisi di luar layar mana pun (monitor dicabut) → kembali ke tengah layar utama.
- Jangan menimpa key lain di `settings.json`.

**Selesai jika:** buka → pindah/resize/maximize → tutup → buka lagi, kondisinya sama. Pengaturan lama
dari versi Python terbaca.

---

## T7. Test berjalan terhadap backend Rust

**Konteks:** `test_multi_tab.py` dan `test_open_and_theme.py` meng-`import app`.
`test_packaged_exe.py` mencari port exe yang berjalan. Test lain menjalankan Edge headless.

**Kerjakan:**
- Ubah semua test agar menjalankan `Anemo.exe` hasil build Tauri (path lewat env `ANEMO_EXE`, default
  ke lokasi output build) dan menemukan port server-nya, tanpa `import app`.
- Cara menemukan port hanya aktif untuk test (misalnya env var `ANEMO_TEST_PORT_FILE`); tanpa env var
  itu, tidak ada file tambahan yang ditulis.
- Tambah test single instance (T5) dan window state (T6) bila memungkinkan.
- Jangan mendaftarkan folder build ke Open with (aturan `AGENTS.md`).

**Selesai jika:** semua `test_*.py` lulus terhadap exe Tauri, dari mesin bersih mengikuti README.

---

## T8. Build, installer, dan pembersihan Python

**Kerjakan:**
- `installer/Anemo.iss`: ambil file dari output Tauri. **`AppId` tidak berubah.** Bagian `[Registry]`
  tidak berubah. Upgrade dari versi Python harus membersihkan file lama (`_internal\` dsb.) lewat
  `[InstallDelete]`.
- Installer memeriksa WebView2 runtime; bila tidak ada, pasang bootstrapper Evergreen (jangan
  membundel runtime penuh).
- Hapus `app.py`, `Anemo.spec`, dan `version_info.txt` bila sudah tidak dipakai, serta referensinya.
- Perbarui bagian **Proyek** dan **Build** di `AGENTS.md`, `README.md`, dan `vendor/README.md` (yang
  menyebut PyInstaller).
- Uji: install bersih, upgrade dari installer versi Python, uninstall → tidak ada sisa registry atau
  folder di Program Files.

**Selesai jika:** `ISCC.exe installer\Anemo.iss` menghasilkan installer baru dan ketiga skenario uji lolos.

---

## T9. Pengukuran akhir dan laporan

**Kerjakan:**
- Jalankan T1 terhadap app terpasang hasil T8. Tambahkan hasilnya di `docs/perf/startup.md` di
  sebelah baseline: window, editor, rich, ukuran folder, ukuran installer, memori saat idle.
- Bandingkan dengan **Target akhir** di atas. Bila ada target yang tidak tercapai, tulis penyebab hasil
  pengukuran dan usulan langkah berikutnya. Jangan mengubah target agar terlihat lolos.

**Selesai jika:** laporan ter-commit dan status semua task di file ini sudah diperbarui.

---

## Hasil akhir

Semua task T1–T9 selesai. App terpasang (`%LOCALAPPDATA%\Programs\Anemo\Anemo.exe`,
commit `1a5aba5`) diukur dengan `scripts/bench_startup.ps1`, 5 start hangat setelah
satu rangkaian pemanasan (2026-12-09):

| Titik | Target | Hasil median | Status |
|---|---|---|---|
| window | <= 600 ms | 47 ms | PASS |
| editor | <= 800 ms | 765 ms | PASS |
| rich | <= 1300 ms | 979 ms | PASS |
| Folder terpasang | <= 12 MB | 10,86 MB | PASS |
| Semua test | lulus | 8 test, 186 check PASS | PASS |

Dibanding baseline Python: window 2043 → 47 ms (-97,7%), editor 3006 → 765 ms
(-74,6%), rich 3106 → 979 ms (-68,5%), folder 31,24 → 10,86 MB (-65,2%),
installer 13,8 → 3,90 MB (-71,7%). Memori idle: `Anemo.exe` ~30 MB + WebView2
~507 MB working set. Rincian angka, per run, metode ukur, dan catatan (satu run
`editor` 933 ms di atas target meski median lolos) ada di
[`docs/perf/startup.md`](../perf/startup.md).
