//! The local HTTP server that backs the existing frontend.
//!
//! This is a port of `Handler`/`ReusableServer` from `app.py` with an
//! identical `/api/*` contract. It binds `127.0.0.1:0` (random port), serves
//! the embedded frontend, and handles each request on its own thread so the
//! frontend's parallel fetches (assets, settings, open-events polling, images)
//! never block one another.
//!
//! Deliberately not ported: `GET /api/instance` and `POST /api/open-events`.
//! They exist only for the Python process-to-process handoff, which T5
//! replaces with `tauri-plugin-single-instance`. `GET /api/open-events` is
//! still served because the frontend polls it; its queue is filled by the
//! single-instance callback in `main.rs` through [`ServerHandle::open_queue`].

use std::collections::HashMap;
use std::env;
use std::fs::{self, OpenOptions};
use std::io::{self, Cursor, Read, Write};
use std::net::{IpAddr, Ipv4Addr};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex};
use std::thread;

use serde_json::{json, Value};
use tiny_http::{Header, Method, Request, Response, Server};

use crate::api;
use crate::settings;

const INDEX_HTML: &[u8] = include_bytes!("../../index.html");
const SCRIPT_JS: &[u8] = include_bytes!("../../script.js");
const STYLE_CSS: &[u8] = include_bytes!("../../style.css");
const RICH_EDITOR_JS: &[u8] = include_bytes!("../../rich-editor.js");
const RICH_EDITOR_CSS: &[u8] = include_bytes!("../../rich-editor.css");

const BENCH_MARK_MAX_BYTES: usize = 4096;
const BENCH_POINTS: [&str; 2] = ["editor", "rich"];

type Body = Cursor<Vec<u8>>;

/// Documents waiting to be opened as tabs. The single-instance callback in
/// `main.rs` pushes into this queue and `GET /api/open-events` drains it.
pub type OpenQueue = Arc<Mutex<Vec<String>>>;

/// What the caller needs after starting the server: the port for the webview
/// URL and the queue shared with the single-instance callback.
pub struct ServerHandle {
    pub port: u16,
    pub open_queue: OpenQueue,
}

pub struct AppState {
    port: u16,
    bench_file: Option<PathBuf>,
    bench_lock: Mutex<()>,
    settings_path: PathBuf,
    pasted_images_dir: PathBuf,
    /// Paths waiting to be opened as tabs, filled by the single-instance
    /// callback and drained by `GET /api/open-events`.
    pending_open_files: OpenQueue,
}

impl AppState {
    fn new(port: u16, pending_open_files: OpenQueue) -> Self {
        let settings_path = settings::settings_path();
        let pasted_images_dir = settings_path
            .parent()
            .map(|dir| dir.join("pasted-images"))
            .unwrap_or_else(|| PathBuf::from("pasted-images"));
        let bench_file = env::var_os("ANEMO_BENCH_FILE")
            .filter(|value| !value.is_empty())
            .map(PathBuf::from);
        AppState {
            port,
            bench_file,
            bench_lock: Mutex::new(()),
            settings_path,
            pasted_images_dir,
            pending_open_files,
        }
    }
}

/// Start the server on a random loopback port.
///
/// The accept loop runs on its own thread for the lifetime of the process;
/// each request is handled on a short-lived thread so slow file/image reads
/// cannot block the open-events poll or the startup benchmark marks.
pub fn start_server() -> Result<ServerHandle, Box<dyn std::error::Error>> {
    let server = Server::http("127.0.0.1:0").map_err(|err| err.to_string())?;
    let port = server
        .server_addr()
        .to_ip()
        .ok_or("The Anemo server did not bind to an IP address")?
        .port();

    // Test-only hook (T7): the end-to-end tests cannot guess a random port,
    // so they point `ANEMO_TEST_PORT_FILE` at a file and read the port from
    // it. Without that variable nothing is written and the app behaves
    // exactly as it normally does. This runs after the socket is listening
    // and before any window (or frontend request) exists.
    if let Some(path) = test_port_file() {
        write_port_file(&path, port)?;
    }

    let open_queue: OpenQueue = Arc::new(Mutex::new(Vec::new()));
    let state = Arc::new(AppState::new(port, Arc::clone(&open_queue)));

    thread::spawn(move || {
        for request in server.incoming_requests() {
            let state = Arc::clone(&state);
            thread::spawn(move || handle_request(request, &state));
        }
    });

    Ok(ServerHandle { port, open_queue })
}

/// `ANEMO_TEST_PORT_FILE`, when set to a non-empty value.
fn test_port_file() -> Option<PathBuf> {
    env::var_os("ANEMO_TEST_PORT_FILE")
        .filter(|value| !value.is_empty())
        .map(PathBuf::from)
}

/// Write the bound port as plain text (`"51714\n"`).
///
/// The file is written to a sibling temporary path first and then renamed, so
/// a test that polls for it never reads a half-written port. Missing parent
/// directories are created.
fn write_port_file(path: &Path, port: u16) -> io::Result<()> {
    if let Some(dir) = path.parent().filter(|dir| !dir.as_os_str().is_empty()) {
        fs::create_dir_all(dir)?;
    }
    let name = path
        .file_name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_else(|| "anemo-port".to_string());
    let temporary = path.with_file_name(format!(".{name}.{}.tmp", std::process::id()));
    let result = fs::write(&temporary, format!("{port}\n"))
        .and_then(|()| fs::rename(&temporary, path));
    if result.is_err() {
        let _ = fs::remove_file(&temporary);
    }
    result
}

fn handle_request(request: Request, state: &AppState) {
    let url = request.url().to_string();
    let path = request_path(&url).to_string();
    let method = request.method().clone();

    match method {
        Method::Get => handle_get(request, &path, &url, state),
        Method::Post => handle_post(request, &path, &url, state),
        _ => {
            let _ = respond_empty(request, 404);
        }
    }
}

fn handle_get(request: Request, path: &str, url: &str, state: &AppState) {
    match path {
        "/api/open-events" => return handle_open_events(request, state),
        "/api/file" => return handle_read_file(request, url),
        "/api/settings" => return handle_get_settings(request, state),
        "/api/image" => return handle_get_image(request, url),
        "/" | "/index.html" => {
            let data = if state.bench_file.is_some() {
                index_with_bench()
            } else {
                INDEX_HTML.to_vec()
            };
            let _ = respond_bytes(request, 200, data, "text/html; charset=utf-8");
            return;
        }
        "/script.js" => {
            let _ = respond_bytes(
                request,
                200,
                SCRIPT_JS.to_vec(),
                "text/javascript; charset=utf-8",
            );
            return;
        }
        "/style.css" => {
            let _ = respond_bytes(request, 200, STYLE_CSS.to_vec(), "text/css; charset=utf-8");
            return;
        }
        "/rich-editor.js" => {
            let _ = respond_bytes(
                request,
                200,
                RICH_EDITOR_JS.to_vec(),
                "text/javascript; charset=utf-8",
            );
            return;
        }
        "/rich-editor.css" => {
            let _ = respond_bytes(
                request,
                200,
                RICH_EDITOR_CSS.to_vec(),
                "text/css; charset=utf-8",
            );
            return;
        }
        _ => {}
    }
    let _ = respond_empty(request, 404);
}

fn handle_post(request: Request, path: &str, url: &str, state: &AppState) {
    match path {
        "/api/bench-mark" => return handle_bench_mark(request, state),
        "/api/save" => return handle_save(request, url),
        "/api/settings" => return handle_post_settings(request, state),
        "/api/upload-image" => return handle_upload_image(request, url, state),
        _ => {}
    }
    // POST /api/open-events (the Python handoff) is intentionally not ported.
    let _ = respond_empty(request, 404);
}

fn request_path(url: &str) -> &str {
    url.split(['?', '#']).next().unwrap_or("/")
}

// ---------------------------------------------------------------------------
// Query string parsing (urllib.parse.parse_qs semantics)
// ---------------------------------------------------------------------------

/// Keys and values with `+`/percent decoding. Blank values are dropped, only
/// the first value for a key is kept, and fields without `=` are ignored.
fn parse_query(url: &str) -> HashMap<String, String> {
    let Some((_, query)) = url.split_once('?') else {
        return HashMap::new();
    };
    let query = query.split('#').next().unwrap_or(query);
    let mut values = HashMap::new();
    for field in query.split('&') {
        let Some((key, value)) = field.split_once('=') else {
            continue;
        };
        let key = percent_decode(key);
        let value = percent_decode(value);
        if value.is_empty() {
            continue;
        }
        values.entry(key).or_insert(value);
    }
    values
}

fn percent_decode(input: &str) -> String {
    let bytes = input.as_bytes();
    let mut out = Vec::with_capacity(bytes.len());
    let mut index = 0;
    while index < bytes.len() {
        match bytes[index] {
            b'+' => {
                out.push(b' ');
                index += 1;
            }
            b'%' if index + 2 < bytes.len()
                && is_hex_digit(bytes[index + 1])
                && is_hex_digit(bytes[index + 2]) =>
            {
                out.push(hex_value(bytes[index + 1]) * 16 + hex_value(bytes[index + 2]));
                index += 3;
            }
            byte => {
                out.push(byte);
                index += 1;
            }
        }
    }
    String::from_utf8_lossy(&out).into_owned()
}

fn is_hex_digit(byte: u8) -> bool {
    byte.is_ascii_hexdigit()
}

fn hex_value(byte: u8) -> u8 {
    match byte {
        b'0'..=b'9' => byte - b'0',
        b'a'..=b'f' => byte - b'a' + 10,
        b'A'..=b'F' => byte - b'A' + 10,
        _ => 0,
    }
}

fn absolute_path(raw: &str) -> PathBuf {
    std::path::absolute(Path::new(raw)).unwrap_or_else(|_| PathBuf::from(raw))
}

// ---------------------------------------------------------------------------
// GET /api/file
// ---------------------------------------------------------------------------

fn handle_read_file(request: Request, url: &str) {
    let query = parse_query(url);
    let Some(raw) = query.get("path") else {
        let _ = respond_json(
            request,
            400,
            json!({"error": "missing path"}),
        );
        return;
    };
    let path = absolute_path(raw);
    if !api::is_allowed_document(&path) {
        let _ = respond_json(
            request,
            403,
            json!({"error": "unsupported file type"}),
        );
        return;
    }
    if !path.is_file() {
        let _ = respond_json(request, 404, json!({"error": "file not found"}));
        return;
    }

    let mut content = match read_text_lossy(&path) {
        Ok(content) => content,
        Err(err) => {
            let _ = respond_json(request, 500, json!({"error": err.to_string()}));
            return;
        }
    };
    // If the file changed between our read and our stat, re-read so the
    // content and the revision describe one state (at most 3 retries).
    let mut revision = api::file_revision(&path);
    for _ in 0..3 {
        let after = api::file_revision(&path);
        if after == revision {
            break;
        }
        content = match read_text_lossy(&path) {
            Ok(content) => content,
            Err(err) => {
                let _ = respond_json(request, 500, json!({"error": err.to_string()}));
                return;
            }
        };
        revision = after;
    }
    let Some(mtime) = api::file_mtime(&path) else {
        let _ = respond_json(request, 500, json!({"error": "file not found"}));
        return;
    };
    let name = path
        .file_name()
        .map(|name| name.to_string_lossy().into_owned())
        .unwrap_or_default();
    let _ = respond_json(
        request,
        200,
        json!({
            "name": name,
            "path": path.to_string_lossy(),
            "content": content,
            "revision": revision,
            "mtime": mtime,
        }),
    );
}

fn read_text_lossy(path: &Path) -> io::Result<String> {
    Ok(String::from_utf8_lossy(&fs::read(path)?).into_owned())
}

// ---------------------------------------------------------------------------
// POST /api/save
// ---------------------------------------------------------------------------

fn handle_save(mut request: Request, url: &str) {
    let query = parse_query(url);
    let Some(raw) = query.get("path") else {
        let _ = respond_json(request, 400, json!({"error": "missing path"}));
        return;
    };
    let path = absolute_path(raw);
    if !api::is_allowed_document(&path) {
        let _ = respond_json(request, 403, json!({"error": "unsupported file type"}));
        return;
    }

    let base_rev = query.get("base_rev").map(String::as_str);
    let disk_revision = api::file_revision(&path);
    if let api::ConflictCheck::Conflict { revision } =
        api::check_conflict(base_rev, disk_revision.as_deref())
    {
        let _ = respond_json(
            request,
            409,
            json!({
                "error": "conflict",
                "message": "File sudah berubah di luar Anemo.",
                "revision": revision,
            }),
        );
        return;
    }

    let body = match read_body(&mut request) {
        Ok(body) => body,
        Err(err) => {
            let _ = respond_json(request, 500, json!({"error": err.to_string()}));
            return;
        }
    };
    if let Err(err) = fs::write(&path, &body) {
        let _ = respond_json(request, 500, json!({"error": err.to_string()}));
        return;
    }
    let Some(mtime) = api::file_mtime(&path) else {
        let _ = respond_json(request, 500, json!({"error": "file not found"}));
        return;
    };
    let _ = respond_json(
        request,
        200,
        json!({"ok": true, "revision": api::file_revision(&path), "mtime": mtime}),
    );
}

// ---------------------------------------------------------------------------
// /api/settings
// ---------------------------------------------------------------------------

fn handle_get_settings(request: Request, state: &AppState) {
    let settings = settings::load_settings_at(&state.settings_path);
    let _ = respond_json(request, 200, settings);
}

fn handle_post_settings(mut request: Request, state: &AppState) {
    let body = match read_body(&mut request) {
        Ok(body) => body,
        Err(err) => {
            let _ = respond_json(request, 500, json!({"error": err.to_string()}));
            return;
        }
    };
    let incoming = if body.is_empty() {
        json!({})
    } else {
        match serde_json::from_slice::<Value>(&body) {
            Ok(value) => value,
            Err(_) => {
                let _ = respond_json(request, 400, json!({"error": "invalid json"}));
                return;
            }
        }
    };
    let Value::Object(incoming) = incoming else {
        let _ = respond_json(request, 400, json!({"error": "invalid json"}));
        return;
    };

    let old = settings::load_settings_at(&state.settings_path);
    let merged = api::merge_settings(old, &incoming);
    if let Err(err) = settings::save_settings_at(&state.settings_path, &merged) {
        let _ = respond_json(request, 500, json!({"error": err.to_string()}));
        return;
    }
    let _ = respond_json(request, 200, json!({"ok": true}));
}

// ---------------------------------------------------------------------------
// GET /api/image
// ---------------------------------------------------------------------------

fn handle_get_image(request: Request, url: &str) {
    let query = parse_query(url);
    let Some(raw) = query.get("path") else {
        let _ = respond_json(request, 400, json!({"error": "missing path"}));
        return;
    };
    let path = absolute_path(raw);
    let Some(mime) = api::image_mime(&path) else {
        let _ = respond_json(request, 403, json!({"error": "unsupported image type"}));
        return;
    };
    if !path.is_file() {
        let _ = respond_json(request, 404, json!({"error": "file not found"}));
        return;
    }
    match fs::read(&path) {
        Ok(data) => {
            let _ = respond_bytes(request, 200, data, mime);
        }
        Err(err) => {
            let _ = respond_json(request, 500, json!({"error": err.to_string()}));
        }
    }
}

// ---------------------------------------------------------------------------
// POST /api/upload-image
// ---------------------------------------------------------------------------

fn handle_upload_image(mut request: Request, url: &str, state: &AppState) {
    let query = parse_query(url);
    let name_raw = query
        .get("name")
        .map(String::as_str)
        .unwrap_or("pasted-image.png");
    let (base, ext) = api::sanitize_upload_name(name_raw);

    let target_dir = match query.get("dir") {
        Some(dir) => {
            let candidate = PathBuf::from(dir);
            if !candidate.is_absolute() || !candidate.is_dir() {
                let _ = respond_json(request, 400, json!({"error": "target folder not found"}));
                return;
            }
            candidate
        }
        None => {
            if let Err(err) = fs::create_dir_all(&state.pasted_images_dir) {
                let _ = respond_json(request, 500, json!({"error": err.to_string()}));
                return;
            }
            state.pasted_images_dir.clone()
        }
    };

    let filename = api::unique_upload_filename(&base, &ext, |candidate| {
        target_dir.join(candidate).exists()
    });
    let target_path = target_dir.join(&filename);

    let body = match read_body(&mut request) {
        Ok(body) => body,
        Err(err) => {
            let _ = respond_json(request, 500, json!({"error": err.to_string()}));
            return;
        }
    };
    if let Err(err) = fs::write(&target_path, &body) {
        let _ = respond_json(request, 500, json!({"error": err.to_string()}));
        return;
    }
    let _ = respond_json(
        request,
        200,
        json!({
            "ok": true,
            "path": target_path.to_string_lossy(),
            "filename": filename,
        }),
    );
}

// ---------------------------------------------------------------------------
// GET /api/open-events
// ---------------------------------------------------------------------------

fn handle_open_events(request: Request, state: &AppState) {
    if !is_local_request(&request, state.port) {
        let _ = respond_json(request, 403, json!({"error": "local requests only"}));
        return;
    }
    let mut pending = state
        .pending_open_files
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
    let paths = pending.clone();
    // Only drop the queue once the response was actually written; a failed
    // HTTP write must not lose events (same rule as app.py).
    if respond_json(request, 200, json!({"paths": paths})).is_ok() {
        pending.clear();
    }
}

// ---------------------------------------------------------------------------
// POST /api/bench-mark (T1/T3 instrumentation)
// ---------------------------------------------------------------------------

fn handle_bench_mark(mut request: Request, state: &AppState) {
    let Some(bench_file) = state.bench_file.as_deref() else {
        let _ = respond_empty(request, 404);
        return;
    };
    if !is_local_request(&request, state.port) {
        let _ = respond_json(request, 403, json!({"error": "local requests only"}));
        return;
    }

    let mut body = Vec::new();
    let read = request
        .as_reader()
        .take(BENCH_MARK_MAX_BYTES as u64 + 1)
        .read_to_end(&mut body);
    if read.is_err() || body.is_empty() || body.len() > BENCH_MARK_MAX_BYTES {
        let _ = respond_json(request, 400, json!({"error": "invalid bench mark"}));
        return;
    }
    let parsed: Option<Value> = serde_json::from_slice(&body).ok();
    let Some(Value::Object(payload)) = parsed else {
        let _ = respond_json(request, 400, json!({"error": "invalid bench mark"}));
        return;
    };
    let point = payload
        .get("point")
        .and_then(Value::as_str)
        .filter(|point| BENCH_POINTS.contains(point))
        .map(str::to_string);
    // `as_f64` rejects JSON booleans, matching Python's bool check.
    let stamp = payload
        .get("t")
        .and_then(Value::as_f64)
        .filter(|stamp| stamp.is_finite());
    let (Some(point), Some(stamp)) = (point, stamp) else {
        let _ = respond_json(request, 400, json!({"error": "invalid bench mark"}));
        return;
    };

    // Python's round() rounds halves to even; keep that so the written epoch
    // milliseconds are identical for the benchmark script.
    let line = format!("{point} {}\n", stamp.round_ties_even() as i64);
    let _guard = state
        .bench_lock
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner());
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
        Ok(()) => {
            let _ = respond_json(request, 200, json!({"ok": true}));
        }
        Err(err) => {
            let _ = respond_json(request, 500, json!({"error": err.to_string()}));
        }
    }
}

// ---------------------------------------------------------------------------
// Local-request security check (same rules as app.py)
// ---------------------------------------------------------------------------

fn is_local_request(request: &Request, port: u16) -> bool {
    let expected = format!("127.0.0.1:{port}");
    let remote_is_loopback = matches!(
        request.remote_addr().map(|addr| addr.ip()),
        Some(IpAddr::V4(ip)) if ip == Ipv4Addr::LOCALHOST
    );
    if !remote_is_loopback {
        return false;
    }
    if header(request, "Host") != Some(expected.as_str()) {
        return false;
    }
    if let Some(origin) = header(request, "Origin").filter(|value| !value.is_empty()) {
        if origin != format!("http://{expected}") {
            return false;
        }
    }
    if let Some(site) = header(request, "Sec-Fetch-Site") {
        if site == "cross-site" || site == "same-site" {
            return false;
        }
    }
    if let Some(referer) = header(request, "Referer").filter(|value| !value.is_empty()) {
        if !referer_matches(referer, &expected) {
            return false;
        }
    }
    true
}

fn referer_matches(referer: &str, expected: &str) -> bool {
    let Some((scheme, rest)) = referer.split_once("://") else {
        return false;
    };
    if !scheme.eq_ignore_ascii_case("http") {
        return false;
    }
    let end = rest
        .find(|c| c == '/' || c == '?' || c == '#')
        .unwrap_or(rest.len());
    &rest[..end] == expected
}

fn header<'a>(request: &'a Request, name: &'static str) -> Option<&'a str> {
    request
        .headers()
        .iter()
        .find(|header| header.field.equiv(name))
        .map(|header| header.value.as_str())
}

// ---------------------------------------------------------------------------
// Responses
// ---------------------------------------------------------------------------

fn read_body(request: &mut Request) -> io::Result<Vec<u8>> {
    let mut body = Vec::new();
    request.as_reader().read_to_end(&mut body)?;
    Ok(body)
}

fn respond_json(request: Request, status: u16, value: Value) -> io::Result<()> {
    let data = serde_json::to_vec(&value)
        .expect("serde_json::Value always serializes");
    respond_bytes(request, status, data, "application/json; charset=utf-8")
}

fn respond_bytes(
    request: Request,
    status: u16,
    data: Vec<u8>,
    content_type: &str,
) -> io::Result<()> {
    let response = Response::from_data(data).with_status_code(status);
    let response = with_header(response, "Content-Type", content_type);
    let response = with_header(response, "Cache-Control", "no-store");
    request.respond(response)
}

fn respond_empty(request: Request, status: u16) -> io::Result<()> {
    let response = Response::from_data(Vec::new()).with_status_code(status);
    request.respond(response)
}

fn with_header(mut response: Response<Body>, name: &str, value: &str) -> Response<Body> {
    if let Ok(header) = Header::from_bytes(name.as_bytes(), value.as_bytes()) {
        response.add_header(header);
    }
    response
}

fn index_with_bench() -> Vec<u8> {
    let html = String::from_utf8_lossy(INDEX_HTML);
    let injection = "\n<script>window.__ANEMO_BENCH__ = true;</script>";
    match html.find("<head>") {
        Some(index) => {
            let split = index + "<head>".len();
            format!("{}{}{}", &html[..split], injection, &html[split..]).into_bytes()
        }
        None => format!("<head>{injection}{html}").into_bytes(),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn query_parsing_matches_parse_qs() {
        let query = parse_query("/api/file?path=C%3A%5Cd%5Ca.md&base_rev=12-34");
        assert_eq!(query.get("path").map(String::as_str), Some("C:\\d\\a.md"));
        assert_eq!(query.get("base_rev").map(String::as_str), Some("12-34"));

        // Blank values are dropped, so a missing `?path=` behaves as absent.
        assert!(parse_query("/api/file?path=").get("path").is_none());
        assert!(parse_query("/api/file").get("path").is_none());
        assert!(parse_query("/api/file?path").get("path").is_none());

        // '+' is a space; a literal plus must be percent-encoded.
        assert_eq!(
            parse_query("/x?name=a+b%2Bc").get("name").map(String::as_str),
            Some("a b+c")
        );
        // The first value wins, matching qs.get(key)[0].
        assert_eq!(
            parse_query("/x?a=1&a=2").get("a").map(String::as_str),
            Some("1")
        );
    }

    #[test]
    fn percent_decoding_leaves_invalid_escapes_alone() {
        assert_eq!(percent_decode("%41%42"), "AB");
        assert_eq!(percent_decode("%e2%82%ac"), "€");
        assert_eq!(percent_decode("%G1"), "%G1");
        assert_eq!(percent_decode("%4"), "%4");
    }

    #[test]
    fn referer_check_matches_urlparse() {
        assert!(referer_matches("http://127.0.0.1:1234/", "127.0.0.1:1234"));
        assert!(referer_matches("http://127.0.0.1:1234", "127.0.0.1:1234"));
        assert!(referer_matches("HTTP://127.0.0.1:1234/x", "127.0.0.1:1234"));
        assert!(!referer_matches("https://127.0.0.1:1234/", "127.0.0.1:1234"));
        assert!(!referer_matches("http://evil.test:1234/", "127.0.0.1:1234"));
        assert!(!referer_matches("not a url", "127.0.0.1:1234"));
    }

    #[test]
    fn port_file_is_written_atomically_and_creates_directories() {
        let root = env::temp_dir().join(format!("anemo-port-test-{}", std::process::id()));
        let _ = fs::remove_dir_all(&root);
        let path = root.join("nested").join("port.txt");

        write_port_file(&path, 51714).expect("port file");
        assert_eq!(fs::read_to_string(&path).unwrap(), "51714\n");

        // A second write replaces the file instead of appending to it, and no
        // temporary sibling is left behind.
        write_port_file(&path, 40000).expect("port file");
        assert_eq!(fs::read_to_string(&path).unwrap(), "40000\n");
        let leftovers: Vec<_> = fs::read_dir(path.parent().unwrap())
            .unwrap()
            .map(|entry| entry.unwrap().file_name())
            .filter(|name| name.to_string_lossy().contains(".tmp"))
            .collect();
        assert!(leftovers.is_empty(), "temporary file left: {leftovers:?}");

        let _ = fs::remove_dir_all(&root);
    }
}
