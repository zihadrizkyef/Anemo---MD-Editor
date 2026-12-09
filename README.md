# Anemo

**Editor Markdown desktop untuk Windows — preview-nya bisa langsung diketik.**

![Anemo, promo animasi](docs/promo.gif)

[![Tonton promo 36 detik](https://img.shields.io/badge/%E2%96%B6%20tonton-promo%2036%20detik-d61f69)](docs/promo.mp4)
![Platform](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D6?logo=windows&logoColor=white)
![Rust + Tauri 2](https://img.shields.io/badge/Rust%20%2B%20Tauri%202-WebView2-000000?logo=tauri&logoColor=24C8D8)
![Offline](https://img.shields.io/badge/100%25-offline-2ea44f)
![Installer](https://img.shields.io/badge/instalasi-installer%20%C2%B7%20tanpa%20admin-blueviolet)

Satu jendela, tab sebanyak yang kamu butuh, dan hasil render yang bukan cuma
pajangan: klik di preview, ketik, dan Markdown-nya ikut berubah.

Dibuat dengan Rust + Tauri 2 (WebView2), dipasang lewat installer biasa — tanpa
hak admin, tanpa akun, tanpa koneksi.

## Fitur

| | Fitur | Detail |
|:-:|---|---|
| ✍️ | **Preview yang bisa diedit** | Pane kanan ditenagai Milkdown Crepe. Klik paragraf, ketik langsung di hasil render, atau ketik `/` untuk menu blok. |
| 🗂️ | **Multi tab** | Tiap tab punya buffer, nama file, dan target autosave sendiri. Klik tengah untuk menutup, sesi dipulihkan saat aplikasi dibuka lagi. |
| 🪟 | **Tiga tampilan** | `Edit`, `Split`, `Preview`. Pembatas split bisa digeser. |
| 🌗 | **Tema terang & gelap** | Berlaku untuk UI, preview, sampai file HTML hasil ekspor. Pilihan diingat di server lokal. |
| 💾 | **Autosave + status** | Indikator di status bar: tersimpan, menyimpan, atau draft. `Ctrl+S` untuk simpan paksa. |
| 👀 | **Deteksi perubahan dari luar** | File berubah di disk (git pull, editor lain) → banner muncul di semua mode tampilan dengan pilihan "muat ulang dari disk" atau "pertahankan versi saya". Tombol reload di toolbar tetap tersedia walau banner ditutup. |
| 🖼️ | **Gambar tanpa ribet** | Paste dari clipboard atau drag-drop ke editor; file disalin ke sebelah dokumen dan dirujuk lewat path relatif. |
| 📄 | **Ekspor HTML** | Satu file HTML mandiri, CSS-nya sudah di dalam, tema ikut. |
| 🔗 | **Satu instance** | Klik dua kali `.md` lain di Explorer → terbuka sebagai tab baru di jendela yang sudah jalan. |
| 📊 | **Statistik tulisan** | Jumlah kata, karakter, dan estimasi waktu baca, langsung di status bar. |
| ↩️ | **Undo / redo** | `Ctrl+Z` / `Ctrl+Y` bekerja sama di editor sumber maupun preview, dengan riwayat terpisah untuk tiap tab. |

Dialek Markdown yang didukung: heading, tebal/miring/coret, kutipan, daftar
(termasuk task list), tabel, blok kode, gambar, tautan, garis horizontal, dan
catatan kaki (`[^1]`).

## Tampilan

<img src="docs/screenshot-light.png" width="49%" alt="Mode split, tema terang">
<img src="docs/screenshot-dark.png" width="49%" alt="Mode preview, tema gelap">

Kiri: sumber Markdown. Kanan: hasil render yang sama, sekaligus tempat menulis.

## Mulai pakai

Jalankan `Anemo-Setup-<versi>.exe`, klik Next sampai selesai. Tidak perlu
hak admin. Installer akan:

- memasang Anemo di `%LOCALAPPDATA%\Programs\Anemo` dan menambah shortcut di Start Menu,
- mendaftarkan Anemo di menu **Open with** untuk file `.md`, `.markdown`, `.mdown`, `.mkd`,
- (opsional) menjadikan Anemo pembuka default file `.md`.

**Uninstall:** Settings → Apps → Installed apps → Anemo → Uninstall. Semua
yang dipasang installer ikut dihapus, termasuk entri Open with. Kamu akan
ditanya apakah pengaturan (`%APPDATA%\Anemo`) ikut dihapus.

Install ulang versi baru cukup dengan menjalankan installer baru di atasnya.

## Build dari sumber

Butuh Windows, [Rust](https://rustup.rs) stable (lewat rustup), dan MSVC Build
Tools (Visual Studio Build Tools dengan workload "Desktop development with C++").
Tauri CLI bisa dipanggil lewat `npx` (butuh Node.js) atau dipasang dengan
`cargo install tauri-cli`.

```powershell
npx --yes @tauri-apps/cli@^2 build --no-bundle
# atau, bila Tauri CLI terpasang:
cargo tauri build --no-bundle
```

Hasilnya `src-tauri/target/release/Anemo.exe` — satu exe, karena aset dan
frontend di root sudah di-embed saat compile. Tutup `Anemo.exe` yang sedang
berjalan sebelum build ulang, karena file-nya terkunci.

### Membuat installer

Butuh [Inno Setup 6](https://jrsoftware.org/isinfo.php)
(`winget install JRSoftware.InnoSetup`). Setelah build Tauri:

```powershell
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer\Anemo.iss
```

Hasilnya `installer/Output/Anemo-Setup-<versi>.exe`. Naikkan versi di
`src-tauri/Cargo.toml`, `src-tauri/tauri.conf.json`, dan `installer/Anemo.iss`
(`AppVersion`) saat rilis. Installer memeriksa WebView2 Evergreen Runtime dan,
bila belum ada, mengunduh bootstrapper resmi lalu memasangnya (runtime penuh
tidak ikut dibundel).

Menjalankan hasil build:

```powershell
.\src-tauri\target\release\Anemo.exe                # jendela kosong
.\src-tauri\target\release\Anemo.exe catatan.md     # langsung membuka file
```

Atau jalankan Anemo dari Start Menu setelah dipasang lewat installer.

## Pintasan

| Tombol | Fungsi |
|---|---|
| `Ctrl+B` / `Ctrl+I` | Tebal / miring |
| `Ctrl+K` | Sisipkan tautan |
| `Ctrl+Z` / `Ctrl+Y` | Undo / redo (juga `Ctrl+Shift+Z`) |
| `Ctrl+S` | Simpan |
| `Tab` | Indentasi dua spasi di editor |
| `/` di awal blok (preview) | Menu blok: heading, daftar, tabel, kode |

## Arsitektur singkat

```
src-tauri/src/    backend Rust + shell Tauri 2: server HTTP lokal, API /api/*,
                  pengaturan, window state, dan single instance
index.html        kerangka UI
style.css         tampilan aplikasi
script.js         tab, parsing & render Markdown, autosave, tema, ekspor
rich-editor.js    bundle Milkdown Crepe (preview yang bisa diedit) — hasil generate
vendor/           sumber bundle + cara membuat ulang (lihat vendor/README.md)
test_*.py         test end-to-end headless lewat DevTools protocol
motion/           promo animasi Remotion, dipakai di README (lihat di bawah)
```

Aplikasi berjalan sepenuhnya lokal: `webview` memuat halaman dari
`127.0.0.1`, dan hanya folder file yang dibuka yang disentuh.

## Test

Test end-to-end menjalankan **`Anemo.exe` hasil build Tauri**, bukan server
Python atau browser headless terpisah. Build dulu (lihat bagian Build), lalu
dari root repo:

```powershell
python test_rich_preview.py    # perintah toolbar di preview, mode tampilan, tema
python test_undo_redo.py       # undo/redo di editor sumber dan preview, per tab
python test_multi_tab.py       # tab, file kedua lewat single instance, autosave per tab
python test_external_change.py # perubahan dari luar, banner reload, keep mine
python test_open_and_theme.py  # buka via ?path= dan keterbacaan UI tema gelap
python test_single_instance.py # satu proses, handoff file, restore saat minimize
python test_window_state.py    # simpan/pulihkan posisi, ukuran, dan maximize
python test_packaged_exe.py    # aset tersaji dari exe + rich editor + bold
```

Default exe ada di `src-tauri/target/release/Anemo.exe`; set `ANEMO_EXE` untuk
memakai lokasi lain. Tidak ada `import app`: test membuka jendela sungguhan,
menemukan port server lewat `ANEMO_TEST_PORT_FILE` (hook yang hanya aktif saat
test), dan mengemudikan halaman lewat DevTools protocol. Butuh paket
`websocket-client` (`pip install websocket-client`).

Test menutup semua proses Anemo yang berjalan sebelum dan sesudahnya, dan
mengembalikan `%APPDATA%\Anemo\settings.json` persis seperti semula.

## Membuat ulang promo

`docs/promo.mp4` dibuat dengan [Remotion](https://www.remotion.dev): adegan
dibangun dengan React, bukan rekaman layar. Sumbernya ada di `motion/`.

```powershell
cd motion
npm install
npm start           # buka studio: pratinjau dan ubah adegan
npm run render      # hasilkan ../docs/promo.mp4
```

GIF di atas dibuat dari MP4 dengan ffmpeg, dijalankan dari folder utama repo:

```powershell
ffmpeg -y -i docs/promo.mp4 -vf "fps=12,scale=800:-1:flags=lanczos,split[a][b];[a]palettegen=max_colors=160:stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle" docs/promo.gif
```

Butuh Node.js. Remotion mengunduh Chromium sendiri saat render pertama.
