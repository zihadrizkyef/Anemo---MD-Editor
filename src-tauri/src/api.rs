//! Pure helpers behind the `/api/*` contract.
//!
//! `app.py` is the source of truth. Everything in this module is deterministic
//! and takes its inputs explicitly (paths, revision strings, JSON values), so
//! the unit tests can exercise it without reading the real `%APPDATA%` or
//! writing outside a caller-provided temporary directory.

use std::fs;
use std::path::Path;
use std::time::{SystemTime, UNIX_EPOCH};

pub const ALLOWED_EXT: [&str; 4] = [".md", ".markdown", ".mdown", ".txt"];

pub const ALLOWED_IMAGE_EXT: [(&str, &str); 7] = [
    (".png", "image/png"),
    (".jpg", "image/jpeg"),
    (".jpeg", "image/jpeg"),
    (".gif", "image/gif"),
    (".webp", "image/webp"),
    (".svg", "image/svg+xml"),
    (".bmp", "image/bmp"),
];

/// Python's `os.path.splitext`.
///
/// The extension is the last dot in the final path component, unless that dot
/// is the first character or the component is made of dots only. Both `/` and
/// `\` count as separators on Windows (`ntpath`).
pub fn split_extension(name: &str) -> (&str, &str) {
    let filename_index = name
        .rfind(['/', '\\'])
        .map(|index| index + 1)
        .unwrap_or(0);
    let Some(dot_index) = name.rfind('.') else {
        return (name, "");
    };
    if dot_index > filename_index
        && name.as_bytes()[filename_index..dot_index]
            .iter()
            .any(|&byte| byte != b'.')
    {
        (&name[..dot_index], &name[dot_index..])
    } else {
        (name, "")
    }
}

/// `os.path.splitext(path)[1].lower()`, or `None` when there is no extension.
pub fn extension_lower(name: &str) -> Option<String> {
    let (_, ext) = split_extension(name);
    if ext.is_empty() {
        None
    } else {
        Some(ext.to_lowercase())
    }
}

/// The document extensions `/api/file` and `/api/save` accept.
pub fn is_allowed_document(path: &Path) -> bool {
    match extension_lower(&path.to_string_lossy()) {
        Some(ext) => ALLOWED_EXT.contains(&ext.as_str()),
        None => false,
    }
}

/// MIME type for a path whose extension is in `ALLOWED_IMAGE_EXT`.
pub fn image_mime(path: &Path) -> Option<&'static str> {
    image_mime_for_extension(&extension_lower(&path.to_string_lossy())?)
}

pub fn image_mime_for_extension(ext_lower: &str) -> Option<&'static str> {
    ALLOWED_IMAGE_EXT
        .iter()
        .find(|(ext, _)| *ext == ext_lower)
        .map(|(_, mime)| *mime)
}

/// `"{mtime_ns:x}-{size:x}"`, the opaque token the frontend compares.
pub fn revision_from_parts(mtime_ns: i128, size: u64) -> String {
    if mtime_ns < 0 {
        // Python formats a negative int as a leading '-' plus magnitude.
        format!("-{:x}-{:x}", -mtime_ns, size)
    } else {
        format!("{:x}-{:x}", mtime_ns, size)
    }
}

pub fn system_time_nanos(time: SystemTime) -> i128 {
    match time.duration_since(UNIX_EPOCH) {
        Ok(duration) => duration.as_nanos() as i128,
        Err(err) => -(err.duration().as_nanos() as i128),
    }
}

pub fn system_time_seconds(time: SystemTime) -> f64 {
    match time.duration_since(UNIX_EPOCH) {
        Ok(duration) => duration.as_secs_f64(),
        Err(err) => -(err.duration().as_secs_f64()),
    }
}

/// Revision of a file on disk, or `None` when it cannot be stat'ed.
pub fn file_revision(path: &Path) -> Option<String> {
    let metadata = fs::metadata(path).ok()?;
    let modified = metadata.modified().ok()?;
    Some(revision_from_parts(
        system_time_nanos(modified),
        metadata.len(),
    ))
}

pub fn file_mtime(path: &Path) -> Option<f64> {
    fs::metadata(path)
        .ok()?
        .modified()
        .ok()
        .map(system_time_seconds)
}

pub enum ConflictCheck {
    Proceed,
    Conflict { revision: Option<String> },
}

/// Refuse a blind overwrite when the client's `base_rev` no longer matches the
/// file on disk. An absent/empty revision, or `"-"` (a file that did not exist
/// when opened), is always writable.
pub fn check_conflict(base_rev: Option<&str>, disk_revision: Option<&str>) -> ConflictCheck {
    match base_rev {
        None => ConflictCheck::Proceed,
        Some("") | Some("-") => ConflictCheck::Proceed,
        Some(revision) if Some(revision) == disk_revision => ConflictCheck::Proceed,
        Some(_) => ConflictCheck::Conflict {
            revision: disk_revision.map(str::to_string),
        },
    }
}

/// Clean an uploaded image name the same way `handle_upload_image` does:
/// extension must be a known image type (otherwise `.png`), and the base keeps
/// only Unicode alphanumerics, `-`, and `_` (empty becomes `image`).
pub fn sanitize_upload_name(name_raw: &str) -> (String, String) {
    let (base, ext) = split_extension(name_raw);
    let ext_lower = ext.to_lowercase();
    let ext = if image_mime_for_extension(&ext_lower).is_some() {
        ext_lower
    } else {
        ".png".to_string()
    };
    let base: String = base
        .chars()
        .filter(|c| c.is_alphanumeric() || *c == '-' || *c == '_')
        .collect();
    let base = if base.is_empty() {
        "image".to_string()
    } else {
        base
    };
    (base, ext)
}

/// First free `{base}{ext}`, then `{base}-1{ext}`, `{base}-2{ext}`, ...
pub fn unique_upload_filename<F>(base: &str, ext: &str, mut exists: F) -> String
where
    F: FnMut(&str) -> bool,
{
    let first = format!("{base}{ext}");
    if !exists(&first) {
        return first;
    }
    let mut counter = 1u64;
    loop {
        let candidate = format!("{base}-{counter}{ext}");
        if !exists(&candidate) {
            return candidate;
        }
        counter += 1;
    }
}

/// Shallow-merge `incoming` onto `old`. A non-object `old` (corrupt settings)
/// is treated as `{}`; other keys are preserved.
pub fn merge_settings(old: serde_json::Value, incoming: &serde_json::Map<String, serde_json::Value>) -> serde_json::Value {
    let mut merged = if old.is_object() {
        old
    } else {
        serde_json::Value::Object(serde_json::Map::new())
    };
    if let serde_json::Value::Object(map) = &mut merged {
        for (key, value) in incoming {
            map.insert(key.clone(), value.clone());
        }
    }
    merged
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn revision_matches_python_format() {
        assert_eq!(revision_from_parts(0x1234_5678, 0x9abc), "12345678-9abc");
        assert_eq!(revision_from_parts(0, 0), "0-0");
        assert_eq!(revision_from_parts(-255, 16), "-ff-10");
    }

    #[test]
    fn splitext_matches_python_edge_cases() {
        assert_eq!(split_extension("a.md"), ("a", ".md"));
        assert_eq!(split_extension("a.tar.gz"), ("a.tar", ".gz"));
        assert_eq!(split_extension("C:\\dir.x\\file"), ("C:\\dir.x\\file", ""));
        assert_eq!(split_extension("dir.x\\file.MD"), ("dir.x\\file", ".MD"));
        assert_eq!(split_extension(".md"), (".md", ""));
        assert_eq!(split_extension("..."), ("...", ""));
        assert_eq!(split_extension("a."), ("a", "."));
        assert_eq!(split_extension("nodot"), ("nodot", ""));
    }

    #[test]
    fn document_extension_filter_is_exact() {
        for path in ["a.md", "a.MD", "b.markdown", "c.mdown", "d.txt"] {
            assert!(is_allowed_document(Path::new(path)), "{path}");
        }
        for path in ["a.md.bak", "a", ".md", "a.md ", "a.html", "a.png"] {
            assert!(!is_allowed_document(Path::new(path)), "{path}");
        }
    }

    #[test]
    fn image_mime_table() {
        assert_eq!(image_mime(Path::new("a.PNG")), Some("image/png"));
        assert_eq!(image_mime(Path::new("a.JpEg")), Some("image/jpeg"));
        assert_eq!(image_mime(Path::new("a.svg")), Some("image/svg+xml"));
        assert_eq!(image_mime(Path::new("a.webp")), Some("image/webp"));
        assert_eq!(image_mime(Path::new("a.bmp")), Some("image/bmp"));
        assert_eq!(image_mime(Path::new("a.gif")), Some("image/gif"));
        assert_eq!(image_mime(Path::new("a.txt")), None);
        assert_eq!(image_mime(Path::new("noext")), None);
    }

    #[test]
    fn conflict_rules() {
        assert!(matches!(
            check_conflict(None, Some("r1")),
            ConflictCheck::Proceed
        ));
        assert!(matches!(
            check_conflict(Some(""), Some("r1")),
            ConflictCheck::Proceed
        ));
        assert!(matches!(
            check_conflict(Some("-"), None),
            ConflictCheck::Proceed
        ));
        assert!(matches!(
            check_conflict(Some("r1"), Some("r1")),
            ConflictCheck::Proceed
        ));
        match check_conflict(Some("old"), Some("new")) {
            ConflictCheck::Conflict { revision } => assert_eq!(revision.as_deref(), Some("new")),
            ConflictCheck::Proceed => panic!("expected a conflict"),
        }
        match check_conflict(Some("old"), None) {
            ConflictCheck::Conflict { revision } => assert!(revision.is_none()),
            ConflictCheck::Proceed => panic!("expected a conflict when the file is gone"),
        }
    }

    #[test]
    fn upload_name_sanitizing() {
        assert_eq!(
            sanitize_upload_name("My Photo (1).PNG"),
            ("MyPhoto1".to_string(), ".png".to_string())
        );
        assert_eq!(
            sanitize_upload_name("naïve.jpeg"),
            ("naïve".to_string(), ".jpeg".to_string())
        );
        assert_eq!(
            sanitize_upload_name("!!!"),
            ("image".to_string(), ".png".to_string())
        );
        assert_eq!(
            sanitize_upload_name("photo.exe"),
            ("photo".to_string(), ".png".to_string())
        );
        assert_eq!(
            sanitize_upload_name("photo"),
            ("photo".to_string(), ".png".to_string())
        );
        assert_eq!(
            sanitize_upload_name("foo.bar/baz.WEBP"),
            ("foobarbaz".to_string(), ".webp".to_string())
        );
    }

    #[test]
    fn upload_name_collision_suffixes() {
        let taken = ["a.png".to_string(), "a-1.png".to_string()];
        let name = unique_upload_filename("a", ".png", |candidate| {
            taken.contains(&candidate.to_string())
        });
        assert_eq!(name, "a-2.png");

        let name = unique_upload_filename("a", ".png", |_| false);
        assert_eq!(name, "a.png");
    }

    #[test]
    fn settings_merge_is_shallow_and_keeps_other_keys() {
        let old = json!({"theme": "dark", "window": {"width": 1}, "keep": true});
        let incoming = json!({"theme": "light", "new": 2});
        let incoming = incoming.as_object().unwrap().clone();
        let merged = merge_settings(old, &incoming);
        assert_eq!(merged["theme"], "light");
        assert_eq!(merged["keep"], true);
        assert_eq!(merged["window"]["width"], 1);
        assert_eq!(merged["new"], 2);
    }

    #[test]
    fn settings_merge_treats_corrupt_old_value_as_empty_object() {
        let incoming = json!({"theme": "light"}).as_object().unwrap().clone();
        let merged = merge_settings(json!(["not", "an", "object"]), &incoming);
        assert_eq!(merged, json!({"theme": "light"}));
    }
}
