//! Settings location, legacy-folder migration, and settings file I/O.
//!
//! The paths are passed explicitly to every helper so tests can use a
//! temporary root instead of the user's real `%APPDATA%`.

use std::env;
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::{Mutex, MutexGuard};

use serde_json::Value;

/// Serializes settings writes between the HTTP server (theme and other
/// frontend preferences) and the window-close handler.
static SETTINGS_LOCK: Mutex<()> = Mutex::new(());

fn lock_settings() -> MutexGuard<'static, ()> {
    SETTINGS_LOCK
        .lock()
        .unwrap_or_else(|poisoned| poisoned.into_inner())
}

/// `%APPDATA%` (or `$HOME` as a non-Windows fallback).
pub fn settings_root() -> PathBuf {
    env::var_os("APPDATA")
        .filter(|value| !value.is_empty())
        .map(PathBuf::from)
        .or_else(|| {
            env::var_os("HOME")
                .filter(|value| !value.is_empty())
                .map(PathBuf::from)
        })
        .unwrap_or_else(|| PathBuf::from("."))
}

/// `%APPDATA%\Anemo\settings.json`, after running the legacy migration.
pub fn settings_path() -> PathBuf {
    let root = settings_root();
    let new_dir = root.join("Anemo");
    migrate_legacy_settings(&root.join("MD Editor"), &new_dir);
    let _ = fs::create_dir_all(&new_dir);
    new_dir.join("settings.json")
}

/// Move settings out of the old `MD Editor` folder, remove the old files, and
/// drop the folder when it is empty. Every failure is ignored, exactly like
/// the Python implementation.
pub fn migrate_legacy_settings(old_dir: &Path, new_dir: &Path) {
    let old_file = old_dir.join("settings.json");
    let new_file = new_dir.join("settings.json");

    if old_file.is_file() && !new_file.exists() {
        let _ = fs::create_dir_all(new_dir);
        let _ = fs::rename(&old_file, &new_file);
    }

    if old_dir.is_dir() {
        for name in ["settings.json", "runtime.json"] {
            let path = old_dir.join(name);
            if path.is_file() {
                let _ = fs::remove_file(path);
            }
        }
        // Only succeeds when the directory is now empty.
        let _ = fs::remove_dir(old_dir);
    }
}

pub fn empty_object() -> Value {
    Value::Object(serde_json::Map::new())
}

/// Settings file contents, or `{}` when missing/unreadable/corrupt.
pub fn load_settings_at(path: &Path) -> Value {
    match fs::read_to_string(path) {
        Ok(text) => serde_json::from_str(&text).unwrap_or_else(|_| empty_object()),
        Err(_) => empty_object(),
    }
}

pub fn save_settings_at(path: &Path, settings: &Value) -> io::Result<()> {
    let _guard = lock_settings();
    write_settings_at(path, settings)
}

fn write_settings_at(path: &Path, settings: &Value) -> io::Result<()> {
    let data = serde_json::to_vec(settings)
        .map_err(|err| io::Error::new(io::ErrorKind::InvalidData, err))?;
    fs::write(path, data)
}

/// Read-modify-write one top-level key, keeping every other key untouched.
///
/// Used by the window-close handler: the frontend may have stored the theme
/// (or anything else) after startup, so the settings file must be re-read
/// instead of writing the copy loaded at launch.
pub fn update_setting_at(path: &Path, key: &str, value: Value) -> io::Result<()> {
    let _guard = lock_settings();
    let mut settings = load_settings_at(path);
    if !settings.is_object() {
        settings = empty_object();
    }
    if let Value::Object(map) = &mut settings {
        map.insert(key.to_string(), value);
    }
    write_settings_at(path, &settings)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;
    use std::sync::atomic::{AtomicU64, Ordering};

    static NEXT_ID: AtomicU64 = AtomicU64::new(0);

    struct TempDir(PathBuf);

    impl TempDir {
        fn new(label: &str) -> Self {
            let id = NEXT_ID.fetch_add(1, Ordering::Relaxed);
            let path = env::temp_dir().join(format!(
                "anemo-settings-test-{}-{}-{}",
                std::process::id(),
                label,
                id
            ));
            let _ = fs::remove_dir_all(&path);
            fs::create_dir_all(&path).expect("create temp dir");
            TempDir(path)
        }

        fn path(&self) -> &Path {
            &self.0
        }
    }

    impl Drop for TempDir {
        fn drop(&mut self) {
            let _ = fs::remove_dir_all(&self.0);
        }
    }

    #[test]
    fn migration_moves_settings_and_removes_old_folder() {
        let temp = TempDir::new("migrate");
        let old_dir = temp.path().join("MD Editor");
        let new_dir = temp.path().join("Anemo");
        fs::create_dir_all(&old_dir).unwrap();
        fs::write(old_dir.join("settings.json"), r#"{"theme":"dark"}"#).unwrap();
        fs::write(old_dir.join("runtime.json"), r#"{"port":1}"#).unwrap();

        migrate_legacy_settings(&old_dir, &new_dir);

        assert_eq!(
            load_settings_at(&new_dir.join("settings.json")),
            json!({"theme": "dark"})
        );
        assert!(!old_dir.exists(), "old folder should be gone when empty");
        assert!(!new_dir.join("runtime.json").exists());
    }

    #[test]
    fn migration_does_not_overwrite_newer_settings() {
        let temp = TempDir::new("migrate-existing");
        let old_dir = temp.path().join("MD Editor");
        let new_dir = temp.path().join("Anemo");
        fs::create_dir_all(&old_dir).unwrap();
        fs::create_dir_all(&new_dir).unwrap();
        fs::write(old_dir.join("settings.json"), r#"{"theme":"dark"}"#).unwrap();
        fs::write(old_dir.join("settings.json.bak"), "keep").unwrap();
        fs::write(new_dir.join("settings.json"), r#"{"theme":"light"}"#).unwrap();

        migrate_legacy_settings(&old_dir, &new_dir);

        assert_eq!(
            load_settings_at(&new_dir.join("settings.json")),
            json!({"theme": "light"})
        );
        // The old settings file is removed, but a non-empty folder stays.
        assert!(!old_dir.join("settings.json").exists());
        assert!(old_dir.join("settings.json.bak").exists());
        assert!(old_dir.exists());
    }

    #[test]
    fn corrupt_settings_load_as_empty_object() {
        let temp = TempDir::new("corrupt");
        let file = temp.path().join("settings.json");
        assert_eq!(load_settings_at(&file), json!({}));
        fs::write(&file, "{not json").unwrap();
        assert_eq!(load_settings_at(&file), json!({}));
    }

    #[test]
    fn save_and_load_round_trip() {
        let temp = TempDir::new("roundtrip");
        let file = temp.path().join("settings.json");
        let value = json!({"theme": "dark", "window": {"width": 1280}});
        save_settings_at(&file, &value).unwrap();
        assert_eq!(load_settings_at(&file), value);
    }

    #[test]
    fn update_setting_preserves_other_keys() {
        let temp = TempDir::new("update-key");
        let file = temp.path().join("settings.json");
        fs::write(
            &file,
            r#"{"theme":"dark","window":{"width":1},"other":{"keep":true}}"#,
        )
        .unwrap();

        let window = json!({"maximized": false, "width": 900, "height": 600, "x": 10, "y": 20});
        update_setting_at(&file, "window", window.clone()).unwrap();

        let saved = load_settings_at(&file);
        assert_eq!(saved["theme"], "dark");
        assert_eq!(saved["other"], json!({"keep": true}));
        assert_eq!(saved["window"], window);
        // The file on disk is still valid JSON.
        let text = fs::read_to_string(&file).unwrap();
        assert!(serde_json::from_str::<Value>(&text).is_ok());
    }

    #[test]
    fn update_setting_recovers_from_corrupt_file() {
        let temp = TempDir::new("update-corrupt");
        let file = temp.path().join("settings.json");
        fs::write(&file, "{not json").unwrap();

        update_setting_at(&file, "window", json!({"maximized": true})).unwrap();

        assert_eq!(
            load_settings_at(&file),
            json!({"window": {"maximized": true}})
        );
    }
}
