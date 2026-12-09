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
mod window_state;

use std::env;
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};

use tauri::{AppHandle, Manager, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent};

const APP_USER_MODEL_ID: &str = "Anemo.Editor";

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

    // Read the saved window geometry before any window exists, so the first
    // frame is already in the right place (no visible jump).
    let settings_path = settings::settings_path();
    let initial_window_state =
        window_state::WindowState::from_settings(&settings::load_settings_at(&settings_path));

    let single_instance_queue = Arc::clone(&open_queue);
    tauri::Builder::default()
        // Must be the first plugin: it has to own the instance lock before any
        // other initialization can create a window or open a server.
        .plugin(tauri_plugin_single_instance::init(move |app, argv, cwd| {
            handle_second_instance(app, &argv, &cwd, &single_instance_queue);
        }))
        .setup(move |app| {
            let window =
                WebviewWindowBuilder::new(app, "main", WebviewUrl::External(parsed_url.clone()))
                    .title(title.clone())
                    .inner_size(initial_window_state.width, initial_window_state.height)
                    .min_inner_size(window_state::MIN_WIDTH, window_state::MIN_HEIGHT)
                    // Stay hidden until the saved position/size (and maximized state)
                    // are applied, so the window never flashes at the wrong spot.
                    .visible(false)
                    .icon(tauri::include_image!("icons/128x128.png"))?
                    .build()?;

            install_window_state_handlers(&window, initial_window_state.clone(), settings_path);
            window_state::place_window(&window, &initial_window_state)?;
            window.show()?;
            Ok(())
        })
        .run(tauri::generate_context!())?;

    Ok(())
}

/// Persist the real window geometry on close and remember the last *normal*
/// rectangle while the window is not maximized/minimized.
///
/// Keeping the normal rectangle separately means closing a maximized window
/// stores `maximized: true` without losing the size/position to restore to
/// when the user unmaximizes after the next start.
fn install_window_state_handlers(
    window: &WebviewWindow,
    initial_state: window_state::WindowState,
    settings_path: PathBuf,
) {
    let normal_geometry = Arc::new(Mutex::new(initial_state));
    let event_window = window.clone();
    let event_normal = Arc::clone(&normal_geometry);

    window.on_window_event(move |event| match event {
        WindowEvent::Resized(_) | WindowEvent::Moved(_) => {
            remember_normal_geometry(&event_window, &event_normal);
        }
        WindowEvent::CloseRequested { .. } => {
            let state = closing_state(&event_window, &event_normal);
            // Read-modify-write: the frontend may have changed `theme` (or
            // anything else) after startup, and those keys must survive.
            let _ = settings::update_setting_at(&settings_path, "window", state.to_json());
        }
        _ => {}
    });
}

/// Record the current geometry only while it represents the normal window
/// (Windows reports placeholder geometry while minimized or maximized).
fn remember_normal_geometry(window: &WebviewWindow, normal: &Mutex<window_state::WindowState>) {
    if window.is_minimized().unwrap_or(false) || window_is_maximized(window) {
        return;
    }
    let Some(current) = window_state::geometry_of(window) else {
        return;
    };
    *normal
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner()) = current;
}

/// True when Windows considers the window maximized.
///
/// Tauri's `is_maximized` can still report the pre-maximize state while the
/// `Resized` event that triggered it is being delivered, which would record
/// the maximized rectangle as the "normal" one and lose the restore size.
#[cfg(windows)]
fn window_is_maximized(window: &WebviewWindow) -> bool {
    #[link(name = "user32")]
    extern "system" {
        fn IsZoomed(hwnd: *mut std::ffi::c_void) -> i32;
    }
    match window.hwnd() {
        Ok(hwnd) => unsafe { IsZoomed(hwnd.0 as *mut _) != 0 },
        Err(_) => window.is_maximized().unwrap_or(false),
    }
}

#[cfg(not(windows))]
fn window_is_maximized(window: &WebviewWindow) -> bool {
    window.is_maximized().unwrap_or(false)
}

/// Build the state to save when the window closes.
fn closing_state(
    window: &WebviewWindow,
    normal: &Mutex<window_state::WindowState>,
) -> window_state::WindowState {
    let maximized = window_is_maximized(window);
    let minimized = window.is_minimized().unwrap_or(false);

    // A visible, non-maximized window can be read directly; this also catches
    // a move/resize that did not emit an event we saw.
    if !maximized && !minimized {
        if let Some(current) = window_state::geometry_of(window) {
            *normal
                .lock()
                .unwrap_or_else(|poisoned| poisoned.into_inner()) = current.clone();
            return current;
        }
    }

    // Maximized (or minimized): keep the last normal width/height/position.
    let mut state = normal
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner())
        .clone();
    state.maximized = maximized;
    state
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
        assert_eq!(
            relative.file_name().unwrap().to_string_lossy(),
            "catatan.md"
        );
        // No existence check, matching app.py.
        assert!(open_argument_path("tidak-ada-di-disk.md", &cwd).is_some());
    }
}
