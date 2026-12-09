// Anemo desktop shell (Tauri 2).
//
// One native window pointed at the local HTTP server from `server.rs`, which
// serves the existing frontend embedded in the exe and implements the full
// `/api/*` contract ported from `app.py`. Nothing here writes registry keys or
// extra runtime files.
//
// A second `Anemo.exe` never opens another window: `tauri-plugin-single-instance`
// forwards its command line to the running process, which validates the file
// arguments, appends them to the server's open-events queue (polled by the
// frontend), and brings the existing window to the front.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod api;
mod server;
mod settings;

use std::env;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindowBuilder};

const APP_USER_MODEL_ID: &str = "Anemo.Editor";
const DEFAULT_WIDTH: f64 = 1280.0;
const DEFAULT_HEIGHT: f64 = 800.0;
const MIN_WIDTH: f64 = 760.0;
const MIN_HEIGHT: f64 = 480.0;

#[cfg(windows)]
fn set_app_user_model_id() {
    #[link(name = "shell32")]
    extern "system" {
        fn SetCurrentProcessExplicitAppUserModelID(app_id: *const u16) -> i32;
    }
    let wide: Vec<u16> = APP_USER_MODEL_ID
        .encode_utf16()
        .chain(std::iter::once(0))
        .collect();
    // Failure is not fatal: the app still runs, it just loses taskbar grouping.
    unsafe {
        SetCurrentProcessExplicitAppUserModelID(wide.as_ptr());
    }
}

#[cfg(not(windows))]
fn set_app_user_model_id() {}

fn main() {
    // Must happen before any window (and therefore any taskbar entry) exists.
    set_app_user_model_id();

    if let Err(err) = run() {
        eprintln!("Anemo failed to start: {err}");
        std::process::exit(1);
    }
}

fn run() -> Result<(), Box<dyn std::error::Error>> {
    let file_path = first_file_argument();
    let server = server::start_server()?;
    let port = server.port;
    let open_queue = server.open_queue;

    let mut url = format!("http://127.0.0.1:{port}/");
    let title = match &file_path {
        Some(path) => {
            let name = path
                .file_name()
                .map(|n| n.to_string_lossy().into_owned())
                .unwrap_or_else(|| path.to_string_lossy().into_owned());
            url.push_str("?path=");
            url.push_str(&url_encode(&path.to_string_lossy()));
            format!("{name} - Anemo")
        }
        None => "Anemo".to_string(),
    };

    let parsed_url = tauri::Url::parse(&url)?;
    let single_instance_queue = Arc::clone(&open_queue);
    tauri::Builder::default()
        // Must be the first plugin: it has to own the instance lock before any
        // other initialization can create a window or open a server.
        .plugin(tauri_plugin_single_instance::init(
            move |app, argv, cwd| {
                handle_second_instance(app, &argv, &cwd, &single_instance_queue);
            },
        ))
        .setup(move |app| {
            WebviewWindowBuilder::new(app, "main", WebviewUrl::External(parsed_url.clone()))
                .title(title.clone())
                .inner_size(DEFAULT_WIDTH, DEFAULT_HEIGHT)
                .min_inner_size(MIN_WIDTH, MIN_HEIGHT)
                .icon(tauri::include_image!("icons/128x128.png"))?
                .build()?;
            Ok(())
        })
        .run(tauri::generate_context!())?;

    Ok(())
}

/// Runs in the already-running instance when another `Anemo.exe` starts.
///
/// Valid document paths join the same queue read by `GET /api/open-events`
/// (the frontend polls it and opens the tabs); no JavaScript is executed from
/// here. The window is always restored and focused, including for a launch
/// without file arguments.
fn handle_second_instance(
    app: &AppHandle,
    argv: &[String],
    cwd: &str,
    open_queue: &server::OpenQueue,
) {
    let paths: Vec<String> = argv
        .iter()
        .skip(1) // argv[0] is the executable path.
        .filter_map(|raw| open_argument_path(raw, cwd))
        .map(|path| path.to_string_lossy().into_owned())
        .collect();
    if !paths.is_empty() {
        let mut pending = open_queue
            .lock()
            .unwrap_or_else(|poisoned| poisoned.into_inner());
        pending.extend(paths);
    }

    // The window may not exist yet during a startup race; in that case the
    // starting process is already creating it and will show the queue.
    if let Some(window) = app.get_webview_window("main") {
        if window.is_minimized().unwrap_or(false) {
            let _ = window.unminimize();
        }
        let _ = window.show();
        let _ = window.set_focus();
    }
}

/// Validate one command-line argument as a document Anemo can open.
///
/// Mirrors the `/api/file` rule: absolute path with one of the allowed
/// document extensions, no embedded NUL. The file does not need to exist yet.
/// Relative paths are resolved against the second process's working directory.
fn open_argument_path(raw: &str, cwd: &str) -> Option<PathBuf> {
    if raw.is_empty() || raw.contains('\0') {
        return None;
    }
    let candidate = Path::new(raw);
    let candidate = if candidate.is_absolute() {
        candidate.to_path_buf()
    } else {
        Path::new(cwd).join(candidate)
    };
    let path = std::path::absolute(&candidate).ok()?;
    if !path.is_absolute() || !api::is_allowed_document(&path) {
        return None;
    }
    Some(path)
}

fn first_file_argument() -> Option<PathBuf> {
    let mut args = env::args_os();
    args.next()?;
    let value = args.next()?.to_str()?.to_string();
    let cwd = env::current_dir().ok()?;
    open_argument_path(&value, &cwd.to_string_lossy())
}

// Python's urllib.parse.quote with the default safe set: "/" stays readable,
// everything else outside the unreserved set is percent-encoded.
fn url_encode(value: &str) -> String {
    let mut out = String::with_capacity(value.len());
    for byte in value.bytes() {
        match byte {
            b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' | b'/' => {
                out.push(byte as char);
            }
            _ => out.push_str(&format!("%{byte:02X}")),
        }
    }
    out
}

#[cfg(test)]
mod tests {
    use super::*;

    fn cwd() -> String {
        env::current_dir()
            .expect("current dir")
            .to_string_lossy()
            .into_owned()
    }

    #[test]
    fn open_arguments_accept_document_extensions_case_insensitively() {
        let cwd = cwd();
        for name in [
            "catatan.md",
            "catatan.MD",
            "catatan.markdown",
            "catatan.MARKDOWN",
            "catatan.mdown",
            "catatan.txt",
        ] {
            assert!(open_argument_path(name, &cwd).is_some(), "{name}");
        }
    }

    #[test]
    fn open_arguments_reject_everything_else() {
        let cwd = cwd();
        for name in [
            "foto.png",
            "catatan.md.bak",
            "catatan.html",
            "--flag",
            "-",
            "",
            "catatan\u{0}.md",
        ] {
            assert!(open_argument_path(name, &cwd).is_none(), "{name:?}");
        }
    }

    #[test]
    fn open_arguments_are_absolute_and_need_not_exist() {
        let cwd = cwd();
        let relative = open_argument_path("sub/catatan.md", &cwd).expect("relative");
        assert!(relative.is_absolute());
        assert_eq!(relative.file_name().unwrap().to_string_lossy(), "catatan.md");
        // No existence check, matching app.py.
        assert!(open_argument_path("tidak-ada-di-disk.md", &cwd).is_some());
    }
}
