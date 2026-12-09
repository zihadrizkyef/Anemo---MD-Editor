// Anemo desktop shell (Tauri 2).
//
// This is the T3 skeleton: one native window pointed at a small temporary
// local HTTP server that serves the existing frontend embedded in the exe.
// The full /api contract (files, save, images, settings, handoff) arrives in
// T4; nothing here writes registry keys or extra runtime files.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use std::env;
use std::ffi::OsString;
use std::fs::OpenOptions;
use std::io::{Read, Write};
use std::path::{Path, PathBuf};
use std::thread;

use serde_json::Value;
use tiny_http::{Header, Method, Request, Response, Server};
use tauri::{WebviewUrl, WebviewWindowBuilder};

// The real frontend lives at the repository root and is embedded as-is: no
// asset bundler, no npm build step. `frontendDist` only points at a stub so
// Tauri's build-time validation has a directory to look at.
const INDEX_HTML: &[u8] = include_bytes!("../../index.html");
const SCRIPT_JS: &[u8] = include_bytes!("../../script.js");
const STYLE_CSS: &[u8] = include_bytes!("../../style.css");
const RICH_EDITOR_JS: &[u8] = include_bytes!("../../rich-editor.js");
const RICH_EDITOR_CSS: &[u8] = include_bytes!("../../rich-editor.css");

const APP_USER_MODEL_ID: &str = "Anemo.Editor";
const BENCH_MARK_MAX_BYTES: usize = 4096;
const DEFAULT_WIDTH: f64 = 1280.0;
const DEFAULT_HEIGHT: f64 = 800.0;
const MIN_WIDTH: f64 = 760.0;
const MIN_HEIGHT: f64 = 480.0;

type Body = std::io::Cursor<Vec<u8>>;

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
    let port = start_server()?;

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

fn start_server() -> Result<u16, Box<dyn std::error::Error>> {
    let server = Server::http("127.0.0.1:0").map_err(|err| err.to_string())?;
    let port = server
        .server_addr()
        .to_ip()
        .ok_or("The Anemo server did not bind to an IP address")?
        .port();
    let bench_file = env::var_os("ANEMO_BENCH_FILE")
        .filter(|value| !value.is_empty())
        .map(PathBuf::from);

    thread::spawn(move || {
        for request in server.incoming_requests() {
            handle_request(request, bench_file.as_deref());
        }
    });

    Ok(port)
}

fn handle_request(request: Request, bench_file: Option<&Path>) {
    let path = request.url().split('?').next().unwrap_or("/").to_string();
    let method = request.method().clone();

    if method == Method::Get {
        match path.as_str() {
            "/" | "/index.html" => {
                let data = if bench_file.is_some() {
                    index_with_bench()
                } else {
                    INDEX_HTML.to_vec()
                };
                respond(request, data, "text/html; charset=utf-8");
            }
            "/script.js" => respond(request, SCRIPT_JS.to_vec(), "text/javascript; charset=utf-8"),
            "/style.css" => respond(request, STYLE_CSS.to_vec(), "text/css; charset=utf-8"),
            "/rich-editor.js" => {
                respond(request, RICH_EDITOR_JS.to_vec(), "text/javascript; charset=utf-8")
            }
            "/rich-editor.css" => {
                respond(request, RICH_EDITOR_CSS.to_vec(), "text/css; charset=utf-8")
            }
            "/api/settings" => respond_json(request, 200, "{}"),
            "/api/open-events" => respond_json(request, 200, "{\"paths\":[]}"),
            _ => respond_empty(request, 404),
        }
        return;
    }

    if method == Method::Post && path == "/api/bench-mark" {
        handle_bench_mark(request, bench_file);
        return;
    }

    respond_empty(request, 404);
}

fn handle_bench_mark(mut request: Request, bench_file: Option<&Path>) {
    let Some(bench_file) = bench_file else {
        respond_empty(request, 404);
        return;
    };

    let mut body = Vec::new();
    let read = request
        .as_reader()
        .take(BENCH_MARK_MAX_BYTES as u64 + 1)
        .read_to_end(&mut body);
    if read.is_err() || body.is_empty() || body.len() > BENCH_MARK_MAX_BYTES {
        respond_json(request, 400, "{\"error\":\"invalid bench mark\"}");
        return;
    }

    let parsed: Option<Value> = std::str::from_utf8(&body)
        .ok()
        .and_then(|text| serde_json::from_str(text).ok());
    let Some(Value::Object(payload)) = parsed else {
        respond_json(request, 400, "{\"error\":\"invalid bench mark\"}");
        return;
    };

    let point = payload
        .get("point")
        .and_then(Value::as_str)
        .filter(|point| matches!(*point, "editor" | "rich"))
        .map(str::to_string);
    let stamp = payload
        .get("t")
        .and_then(Value::as_f64)
        .filter(|stamp| stamp.is_finite());
    let (Some(point), Some(stamp)) = (point, stamp) else {
        respond_json(request, 400, "{\"error\":\"invalid bench mark\"}");
        return;
    };

    let line = format!("{point} {}\n", stamp.round() as i64);
    let written = OpenOptions::new()
        .create(true)
        .append(true)
        .open(bench_file)
        .and_then(|mut file| {
            file.write_all(line.as_bytes())?;
            file.flush()?;
            file.sync_all()
        });
    match written {
        Ok(()) => respond_json(request, 200, "{\"ok\":true}"),
        Err(err) => respond_json(
            request,
            500,
            &format!(
                "{{\"error\":{}}}",
                Value::String(err.to_string())
            ),
        ),
    }
}

fn index_with_bench() -> Vec<u8> {
    let html = String::from_utf8_lossy(INDEX_HTML);
    let injection = "\n<script>window.__ANEMO_BENCH__ = true;</script>";
    let out = match html.find("<head>") {
        Some(index) => {
            let split = index + "<head>".len();
            format!("{}{}{}", &html[..split], injection, &html[split..])
        }
        None => format!("<head>{injection}{html}"),
    };
    out.into_bytes()
}

fn respond(request: Request, data: Vec<u8>, content_type: &str) {
    let response = Response::from_data(data);
    let _ = request.respond(with_common_headers(response, content_type));
}

fn respond_json(request: Request, status: u16, body: &str) {
    let response = Response::from_data(body.as_bytes().to_vec()).with_status_code(status);
    let _ = request.respond(with_common_headers(
        response,
        "application/json; charset=utf-8",
    ));
}

fn respond_empty(request: Request, status: u16) {
    let response = Response::from_data(Vec::new()).with_status_code(status);
    let _ = request.respond(response);
}

fn with_common_headers(mut response: Response<Body>, content_type: &str) -> Response<Body> {
    if let Ok(header) = Header::from_bytes(&b"Content-Type"[..], content_type.as_bytes()) {
        response.add_header(header);
    }
    if let Ok(header) = Header::from_bytes(&b"Cache-Control"[..], &b"no-store"[..]) {
        response.add_header(header);
    }
    response
}
