// Anemo desktop shell (Tauri 2).
//
// One native window pointed at the local HTTP server from `server.rs`, which
// serves the existing frontend embedded in the exe and implements the full
// `/api/*` contract ported from `app.py`. Nothing here writes registry keys or
// extra runtime files.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod api;
mod server;
mod settings;

use std::env;
use std::ffi::OsString;
use std::path::PathBuf;

use tauri::{WebviewUrl, WebviewWindowBuilder};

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
    let port = server::start_server()?;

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
    tauri::Builder::default()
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

fn first_file_argument() -> Option<PathBuf> {
    let mut args: Vec<OsString> = env::args_os().collect();
    if args.len() < 2 {
        return None;
    }
    let value = args.swap_remove(1);
    if value.is_empty() {
        return None;
    }
    Some(PathBuf::from(value))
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
