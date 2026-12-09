# AGENTS.md

Panduan untuk semua agent AI dan kontributor di repo ini.

## Proyek

Anemo: aplikasi desktop Windows untuk mengedit file Markdown.

- `app.py`: backend Python (pywebview + server HTTP lokal), dibungkus jadi `.exe` dengan PyInstaller.
- `index.html`, `script.js`, `style.css`: tampilan dan logika editor (multi tab).
- `rich-editor.js`, `rich-editor.css`: bundle Milkdown untuk preview yang bisa diedit. File hasil generate, sengaja di-commit. Cara membuat ulang ada di `vendor/README.md`.
- `test_*.py`: test end-to-end.

## Build

```powershell
python -m PyInstaller "Anemo.spec" --noconfirm --clean
```

Hasil ada di `dist/Anemo/`. Tutup `Anemo.exe` yang sedang berjalan sebelum build, karena file-nya terkunci.

Installer (Inno Setup 6), dijalankan setelah build di atas:

```powershell
& "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe" installer\Anemo.iss
```

Hasil: `installer/Output/Anemo-Setup-<versi>.exe`.

## Aturan instalasi (jaga agar install/uninstall tetap bersih)

- Semua jejak di registry (Open with, ProgID, Default apps, App Paths) **hanya** ditulis oleh `installer/Anemo.iss`, dengan flag `uninsdelete*` supaya hilang saat uninstall. Jangan menulis registry dari `app.py`.
- Jangan pernah mengganti `AppId` di `installer/Anemo.iss`.
- Pengaturan user ada di `%APPDATA%\Anemo`. Folder lama `%APPDATA%\MD Editor` dimigrasikan otomatis oleh `app.py`.
- Saat test, jangan mendaftarkan `dist/` atau folder dev lain ke Open with. Itulah asal sampah "MD-Editor" dulu.

## Wajib: commit dan push

Setiap pekerjaan **wajib di-commit dan di-push** ke `origin` sebelum dianggap selesai.

- Jangan menyudahi sesi dengan perubahan yang masih lokal atau belum di-commit.
- Commit kecil dengan pesan yang jelas.
- Pastikan `git status` bersih dan `main` sama dengan `origin/main` di akhir pekerjaan.
- Alasannya: pekerjaan pernah hilang karena kodenya hanya ada di satu laptop.

## Pekerjaan berjalan

- Startup cepat (migrasi shell ke Tauri): `docs/tasks/startup-cepat.md`. Kerjakan task sesuai urutan dan perbarui statusnya di file itu.
