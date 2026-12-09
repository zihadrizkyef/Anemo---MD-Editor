use std::env;
use std::fs;
use std::path::Path;

fn main() {
    tauri_build::build();
    embed_windows_version_info();
}

/// tauri-build writes every Windows version field except OriginalFilename.
/// Patch the generated resource description and recompile it in place, so
/// Explorer's Details tab and FileVersionInfo show Anemo.exe.
#[cfg(windows)]
fn embed_windows_version_info() {
    let out_dir = env::var("OUT_DIR").expect("OUT_DIR is set by cargo");
    let rc_path = Path::new(&out_dir).join("resource.rc");
    let content = fs::read_to_string(&rc_path).expect("tauri-build generated resource.rc");

    let mut patched = String::with_capacity(content.len() + 64);
    for line in content.lines() {
        patched.push_str(line);
        patched.push('\n');
        if line.trim_start().starts_with("VALUE \"FileDescription\"") {
            patched.push_str("VALUE \"OriginalFilename\", \"Anemo.exe\"\n");
        }
    }
    let version_rc = Path::new(&out_dir).join("anemo-version.rc");
    fs::write(&version_rc, patched).expect("write anemo-version.rc");
    embed_resource::compile_for_everything(&version_rc, embed_resource::NONE)
        .manifest_required()
        .expect("compile Anemo version resource");

    // tauri-build already emitted a link argument for its own resource.lib,
    // which still carries resource ID 1. Replace it with an empty archive so
    // the patched archive above is the only VERSION resource in the exe.
    let empty_rc = Path::new(&out_dir).join("anemo-empty.rc");
    fs::write(&empty_rc, "// intentionally empty\n").expect("write anemo-empty.rc");
    embed_resource::compile_for_everything(&empty_rc, embed_resource::NONE)
        .manifest_required()
        .expect("compile empty resource archive");
    let empty_lib = Path::new(&out_dir).join("anemo-empty.lib");
    fs::copy(&empty_lib, Path::new(&out_dir).join("resource.lib"))
        .expect("replace tauri-build resource archive");
}

#[cfg(not(windows))]
fn embed_windows_version_info() {}
