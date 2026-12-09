; Installer Anemo (Inno Setup 6).
; Build: lihat README bagian "Membuat installer". Input: ..\src-tauri\target\release\Anemo.exe
; (hasil `cargo tauri build` atau `npx --yes @tauri-apps/cli@^2 build --no-bundle`).
;
; Prinsip: install per user (tanpa admin), semua jejak di registry dicatat di sini
; dan dihapus lagi saat uninstall. Jangan menulis registry dari backend Rust.
;
; WebView2 Evergreen Runtime dibutuhkan untuk menjalankan app. Installer memeriksa
; runtime yang sudah ada; bila tidak ada, bootstrapper resmi diunduh saat install
; (runtime penuh tidak dibundel).

#define AppName "Anemo"
#define AppVersion "1.0.0"
#define AppExe "Anemo.exe"
#define ProgId "Anemo.Markdown"
#define AumId "Anemo.Editor"

[Setup]
; AppId jangan pernah diganti: dipakai Windows untuk mengenali instalasi yang sama.
AppId={{84E02EC2-460D-47FB-8F34-97445C1DD243}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppName}
VersionInfoVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=Output
OutputBaseFilename=Anemo-Setup-{#AppVersion}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Beri tahu Explorer bahwa asosiasi file berubah, agar "Open with" langsung ter-update.
ChangesAssociations=yes
; Tutup Anemo yang sedang berjalan sebelum file ditimpa / dihapus.
CloseApplications=force
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "defaultmd"; Description: "Jadikan Anemo pembuka default file .md"; GroupDescription: "Asosiasi file:"; Flags: unchecked

[InstallDelete]
; Bersihkan sisa instalasi Python (PyInstaller onedir) sebelum menyalin, agar
; _internal\ tidak tertinggal setelah upgrade ke build Tauri (single exe).
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\src-tauri\target\release\Anemo.exe"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AumId}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; AppUserModelID: "{#AumId}"; Tasks: desktopicon

[Registry]
; --- Sisa registrasi nama lama (MD-Editor) dari build portable dulu: hapus saat install.
Root: HKA; Subkey: "Software\Classes\Applications\MD Editor.exe"; Flags: deletekey dontcreatekey
Root: HKA; Subkey: "Software\Classes\MD-Editor.md"; Flags: deletekey dontcreatekey
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\MD Editor.exe"; Flags: deletekey dontcreatekey
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\.md\OpenWithProgids"; ValueType: none; ValueName: "MD-Editor.md"; Flags: deletevalue dontcreatekey

; --- ProgID: jenis file "Markdown (Anemo)".
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: ""; ValueData: "Markdown Document"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\{#ProgId}"; ValueType: string; ValueName: "AppUserModelID"; ValueData: "{#AumId}"
Root: HKA; Subkey: "Software\Classes\{#ProgId}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"
Root: HKA; Subkey: "Software\Classes\{#ProgId}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""

; --- Muncul di "Open with" untuk tiap ekstensi Markdown.
Root: HKA; Subkey: "Software\Classes\.md\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.markdown\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.mdown\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.mkd\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Classes\.mdtxt\OpenWithProgids"; ValueType: string; ValueName: "{#ProgId}"; ValueData: ""; Flags: uninsdeletevalue

; --- Opsional: jadikan default untuk .md (Windows tetap bisa meminta konfirmasi sekali).
Root: HKA; Subkey: "Software\Classes\.md"; ValueType: string; ValueName: ""; ValueData: "{#ProgId}"; Flags: uninsdeletevalue; Tasks: defaultmd
Root: HKA; Subkey: "Software\Classes\.markdown"; ValueType: string; ValueName: ""; ValueData: "{#ProgId}"; Flags: uninsdeletevalue; Tasks: defaultmd

; --- Nama & ikon app yang ditampilkan Windows.
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "{#AppName}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"",0"
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExe}"" ""%1"""
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".md"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".markdown"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mdown"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mkd"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Applications\{#AppExe}\SupportedTypes"; ValueType: string; ValueName: ".mdtxt"; ValueData: ""

; --- Muncul di Settings > Apps > Default apps.
Root: HKA; Subkey: "Software\{#AppName}"; Flags: uninsdeletekeyifempty
Root: HKA; Subkey: "Software\{#AppName}\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "{#AppName}"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\{#AppName}\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Editor Markdown dengan preview yang bisa diedit."
Root: HKA; Subkey: "Software\{#AppName}\Capabilities\FileAssociations"; ValueType: string; ValueName: ".md"; ValueData: "{#ProgId}"
Root: HKA; Subkey: "Software\{#AppName}\Capabilities\FileAssociations"; ValueType: string; ValueName: ".markdown"; ValueData: "{#ProgId}"
Root: HKA; Subkey: "Software\{#AppName}\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mdown"; ValueData: "{#ProgId}"
Root: HKA; Subkey: "Software\{#AppName}\Capabilities\FileAssociations"; ValueType: string; ValueName: ".mkd"; ValueData: "{#ProgId}"
Root: HKA; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "{#AppName}"; ValueData: "Software\{#AppName}\Capabilities"; Flags: uninsdeletevalue

; --- Supaya "Anemo" bisa dijalankan dari Win+R.
Root: HKA; Subkey: "Software\Microsoft\Windows\CurrentVersion\App Paths\{#AppExe}"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExe}"; Flags: uninsdeletekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; runtime.json hanya ditinggalkan versi Python (sudah tidak dipakai); bersihkan saat upgrade/uninstall.
Type: files; Name: "{userappdata}\{#AppName}\runtime.json"
Type: dirifempty; Name: "{app}"

[Code]
const
  WebView2ClientKey = 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WebView2BootstrapperUrl = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703';

// Versi WebView2 Evergreen Runtime yang terpasang, atau '' bila tidak ada.
// Dibaca dari HKCU (per-user) dan HKLM 64/32-bit (per-machine), nilai "pv".
function WebView2RuntimeVersion(): String;
var
  Version: String;
begin
  Result := '';
  if RegQueryStringValue(HKCU, WebView2ClientKey, 'pv', Version) and (Version <> '') then
    Result := Version;
  if (Result = '') and RegQueryStringValue(HKLM64, WebView2ClientKey, 'pv', Version) and (Version <> '') then
    Result := Version;
  if (Result = '') and RegQueryStringValue(HKLM32, WebView2ClientKey, 'pv', Version) and (Version <> '') then
    Result := Version;
  // Nilai sisa/rusak: anggap runtime tidak terpasang.
  if Result = '0.0.0.0' then
    Result := '';
end;

function IsWebView2Installed(): Boolean;
var
  Version: String;
begin
  Version := WebView2RuntimeVersion();
  Result := Version <> '';
  Log('WebView2 runtime terdeteksi: "' + Version + '"');
end;

// Unduh bootstrapper Evergreen resmi ke folder temp lalu jalankan silent.
// Runtime penuh tidak dibundel ke installer.
function InstallWebView2Runtime(): Boolean;
var
  Bootstrapper: String;
  ResultCode: Integer;
begin
  Result := False;
  Bootstrapper := ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe');
  Log('WebView2 tidak ditemukan; mengunduh ' + WebView2BootstrapperUrl);
  if DownloadTemporaryFile(WebView2BootstrapperUrl, Bootstrapper, '', nil) <> 200 then
  begin
    Log('Gagal mengunduh bootstrapper WebView2.');
    Exit;
  end;
  if not FileExists(Bootstrapper) then
  begin
    Log('Bootstrapper WebView2 tidak ada setelah diunduh.');
    Exit;
  end;
  if not Exec(Bootstrapper, '/silent /install', '', SW_SHOW, ewWaitUntilTerminated, ResultCode) then
  begin
    Log('Bootstrapper WebView2 gagal dijalankan.');
    Exit;
  end;
  Log('Kode keluar bootstrapper WebView2: ' + IntToStr(ResultCode));
  Result := ResultCode = 0;
end;

// Dipanggil tepat sebelum file disalin. Bila WebView2 belum ada, pasang dulu;
// bila pemasangan gagal, batalkan install dengan pesan yang jelas.
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if IsWebView2Installed() then
    Exit;
  if not WizardSilent then
    WizardForm.StatusLabel.Caption :=
      'Memasang Microsoft Edge WebView2 Runtime (dibutuhkan Anemo)...';
  if InstallWebView2Runtime() and IsWebView2Installed() then
    Exit;
  Result :=
    'Anemo membutuhkan Microsoft Edge WebView2 Runtime, tetapi runtime itu belum ada ' +
    'dan tidak bisa dipasang otomatis.' + #13#10#13#10 +
    'Periksa koneksi internet lalu jalankan installer lagi, atau pasang WebView2 ' +
    'Evergreen Runtime secara manual dari ' + WebView2BootstrapperUrl + '.';
end;

// Saat uninstall: tanya apakah pengaturan (tema, tab terakhir, ukuran jendela) ikut dihapus.
// Mode silent (/SILENT, /VERYSILENT) tidak bertanya dan menyimpan pengaturan.
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Dir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    // Cache tile Start Menu yang dibuat Windows untuk folder app.
    RegDeleteKeyIncludingSubkeys(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Start\TileProperties\W~' + ExpandConstant('{app}'));
    Dir := ExpandConstant('{userappdata}\{#AppName}');
    if DirExists(Dir) and not UninstallSilent then
      if MsgBox('Hapus juga pengaturan Anemo (tema, tab terakhir, ukuran jendela)?',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Dir, True, True, True);
  end;
end;
