# AGENTS.md

Panduan untuk semua agent AI dan kontributor di repo ini.

## Proyek

Anemo: aplikasi desktop Windows untuk mengedit file Markdown.

- `src-tauri/`: backend Rust + shell Tauri 2 (WebView2). Server HTTP lokal dan API `/api/*` ada di `src-tauri/src/` (`main.rs`, `server.rs`, `api.rs`, `settings.rs`, `window_state.rs`).
- `index.html`, `script.js`, `style.css`: tampilan dan logika editor (multi tab). File frontend di root di-embed ke exe saat compile (`include_bytes!`), jadi tidak perlu dibundel terpisah.
- `rich-editor.js`, `rich-editor.css`: bundle Milkdown untuk preview yang bisa diedit. File hasil generate, sengaja di-commit. Cara membuat ulang ada di `vendor/README.md`.
- `test_*.py`: test end-to-end yang menjalankan `src-tauri/target/release/Anemo.exe` (lihat `test_support.py`).

## Build

```powershell
npx --yes @tauri-apps/cli@^2 build --no-bundle
```

Atau, bila Tauri CLI sudah terpasang: `cargo tauri build --no-bundle`.

Hasil ada di `src-tauri/target/release/Anemo.exe` (satu exe; aset dan frontend sudah di-embed). Tutup `Anemo.exe` yang sedang berjalan sebelum build, karena file-nya terkunci.

Installer (Inno Setup 6), dijalankan setelah build di atas:

```powershell
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer\Anemo.iss
```

Hasil: `installer/Output/Anemo-Setup-<versi>.exe`.

## Aturan instalasi (jaga agar install/uninstall tetap bersih)

- Semua jejak di registry (Open with, ProgID, Default apps, App Paths) **hanya** ditulis oleh `installer/Anemo.iss`, dengan flag `uninsdelete*` supaya hilang saat uninstall. Jangan menulis registry dari backend Rust.
- Jangan pernah mengganti `AppId` di `installer/Anemo.iss`.
- Pengaturan user ada di `%APPDATA%\Anemo`. Folder lama `%APPDATA%\MD Editor` dimigrasikan otomatis oleh backend Rust saat start.
- Saat test, jangan mendaftarkan `dist/`, `src-tauri/target/`, atau folder dev lain ke Open with. Itulah asal sampah "MD-Editor" dulu.

## Wajib: commit dan push

Setiap pekerjaan **wajib di-commit dan di-push** ke `origin` sebelum dianggap selesai.

- Jangan menyudahi sesi dengan perubahan yang masih lokal atau belum di-commit.
- Commit kecil dengan pesan yang jelas.
- Pastikan `git status` bersih dan `main` sama dengan `origin/main` di akhir pekerjaan.
- Alasannya: pekerjaan pernah hilang karena kodenya hanya ada di satu laptop.

## Pekerjaan berjalan

- Startup cepat (migrasi shell ke Tauri): **selesai, T1–T9 `[x]`**. Riwayat task ada di
  `docs/tasks/startup-cepat.md`; hasil akhir (waktu startup, ukuran, memori, perbandingan
  target dan baseline Python) ada di `docs/perf/startup.md`.
