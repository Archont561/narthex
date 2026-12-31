//! Native application targets for the Rust developer tools.
//!
//! Python targets are imported modules. A Rust target is different: its
//! declaration is available as the contract-1 IR produced by [`narthex::App`],
//! and its executable is a native binary. The tools read that IR rather than
//! trying to reproduce Python's reflection in Rust. A project carries the IR
//! in `narthex.json`; an explicit JSON file can be used instead.

use std::path::{Path, PathBuf};
use std::sync::OnceLock;

use narthex::failures::Failure;
use narthex::ir::{Document, read_document};
use path_macro::path;

// The composition root registers the assembled tools document after building
// it. Keeping that registration here avoids a target -> app -> commands ->
// target dependency cycle while retaining the repository's dogfood fallback.
static OWN_DOCUMENT: OnceLock<Document> = OnceLock::new();

/// Register the tools application's own IR once the application has been built.
pub(crate) fn set_own_document(document: Document) {
    let _ = OWN_DOCUMENT.set(document);
}

/// One validated native target and the location its manifest came from.
pub(crate) struct LoadedTarget {
    pub document: Document,
    pub manifest: PathBuf,
    pub root: PathBuf,
}

/// The directory named by `--path`, relative to the process working directory.
pub(crate) fn base(path: &str) -> PathBuf {
    let cwd = std::env::current_dir().unwrap_or_else(|_| PathBuf::from("."));
    let path = PathBuf::from(path);
    if path.is_absolute() {
        path
    } else {
        path!(cwd / path)
    }
}

/// Resolve a target against `--path` without requiring it to exist.
pub(crate) fn target_path(target: &str, path: &str) -> PathBuf {
    let base = base(path);
    let target = PathBuf::from(target);
    if target.is_absolute() {
        target
    } else if target.as_os_str().is_empty() || target == Path::new(".") {
        base
    } else {
        path!(base / target)
    }
}

/// Find the manifest belonging to a target path.
fn manifest_at(candidate: &Path) -> Option<PathBuf> {
    if candidate.is_file() {
        if candidate
            .extension()
            .is_some_and(|extension| extension == "json")
        {
            return Some(candidate.to_path_buf());
        }
        if candidate
            .file_name()
            .is_some_and(|name| name == "Cargo.toml")
        {
            return manifest_at(candidate.parent().unwrap_or(candidate));
        }
        return None;
    }
    if !candidate.is_dir() {
        return None;
    }
    [
        path!(candidate / "narthex.json"),
        path!(candidate / "target" / "narthex.json"),
        path!(candidate / ".narthex" / "narthex.json"),
    ]
    .into_iter()
    .find(|path| path.is_file())
}

/// Whether this invocation is in the repository's own tools checkout. The
/// dogfood `ir` command can then answer with its own declaration when no
/// manifest has been written yet; user projects are never silently substituted.
fn in_tools_checkout() -> bool {
    let Ok(cwd) = std::env::current_dir() else {
        return false;
    };
    if cwd
        .ancestors()
        .any(|directory| path!(directory / "crates" / "narthex-tools" / "Cargo.toml").is_file())
    {
        return true;
    }
    // Cargo tests commonly run with the crate itself as cwd rather than the
    // workspace root.
    path!(cwd / "Cargo.toml").is_file()
        && std::fs::read_to_string(path!(cwd / "Cargo.toml"))
            .map(|text| text.contains("name = \"narthex-tools\""))
            .unwrap_or(false)
}

fn own_target() -> Option<LoadedTarget> {
    let document = OWN_DOCUMENT.get()?.clone();
    Some(LoadedTarget {
        document,
        manifest: path!("crates" / "narthex-tools" / "src" / "app.rs"),
        root: std::env::current_dir().unwrap_or_else(|_| PathBuf::from(".")),
    })
}

/// Load and strictly validate a native IR target.
pub(crate) fn load(target: &str, path: &str) -> Result<LoadedTarget, Failure> {
    let candidate = target_path(target, path);
    let manifest = manifest_at(&candidate).ok_or_else(|| {
        Failure::not_found(format!("no native IR found for '{target}'"))
            .with_hint("pass an IR JSON file, or a project directory containing narthex.json")
    })?;
    read_manifest(&manifest)
}

/// Load a target, with the tools checkout's own IR as a dogfood fallback.
/// The fallback is deliberately limited to the repository checkout.
pub(crate) fn load_or_own(target: &str, path: &str) -> Result<LoadedTarget, Failure> {
    let candidate = target_path(target, path);
    if manifest_at(&candidate).is_none()
        && (target.is_empty() || target == ".")
        && in_tools_checkout()
        && let Some(own) = own_target()
    {
        return Ok(own);
    }
    load(target, path)
}

/// Read one manifest and validate every shape with the core's strict reader.
fn read_manifest(manifest: &Path) -> Result<LoadedTarget, Failure> {
    let text = std::fs::read_to_string(manifest).map_err(|error| {
        Failure::internal(format!(
            "cannot read native IR {}: {error}",
            manifest.display()
        ))
    })?;
    let document = read_document(&text).map_err(|error| {
        Failure::internal(format!(
            "cannot read native IR {}: {error}",
            manifest.display()
        ))
    })?;
    let root = manifest
        .parent()
        .map(Path::to_path_buf)
        .unwrap_or_else(|| PathBuf::from("."));
    Ok(LoadedTarget {
        document,
        manifest: manifest.to_path_buf(),
        root,
    })
}

/// The manifest path used by drift checks, whether or not it exists yet.
pub(crate) fn manifest_path(path: &str) -> PathBuf {
    path!(base(path) / "narthex.json")
}

/// Find the native executable associated with a target.
///
/// An executable may be passed directly. For a project directory, `narthex-runner`
/// is an explicit override; otherwise Cargo's package name and the usual
/// `target/debug` / `target/release` locations are tried. No Python interpreter
/// is involved in this lookup or in the subsequent process launch.
pub(crate) fn executable(target: &str, path: &str) -> Result<PathBuf, Failure> {
    let candidate = target_path(target, path);
    if candidate.is_file()
        && !candidate.extension().is_some_and(|extension| {
            extension == "json" || extension == "toml" || extension == "md"
        })
    {
        return Ok(candidate);
    }
    let directory = if candidate.is_dir() {
        candidate
    } else {
        candidate
            .parent()
            .map(Path::to_path_buf)
            .unwrap_or_else(|| PathBuf::from("."))
    };
    let explicit = path!(directory / "narthex-runner");
    if explicit.is_file() {
        return Ok(explicit);
    }
    let package = cargo_package_name(&path!(directory / "Cargo.toml"));
    let mut names = Vec::new();
    if let Some(package) = package {
        names.push(package.clone());
        names.push(package.replace('-', "_"));
        names.push(package.replace('_', "-"));
    }
    names.push("narthex-app".to_string());
    names.sort();
    names.dedup();
    for profile in ["debug", "release"] {
        for name in &names {
            let binary = path!(
                directory / "target" / profile / format!("{name}{}", std::env::consts::EXE_SUFFIX)
            );
            if binary.is_file() {
                return Ok(binary);
            }
        }
    }
    // A small workspace can use a custom target directory. If exactly one
    // native binary is present, use it rather than guessing from a Python-like
    // module name.
    for profile in ["debug", "release"] {
        let entries = path!(directory / "target" / profile);
        let mut binaries = std::fs::read_dir(entries)
            .ok()
            .into_iter()
            .flatten()
            .filter_map(Result::ok)
            .map(|entry| entry.path())
            .filter(|path| path.is_file())
            .filter(|path| {
                path.extension().is_none()
                    || path
                        .extension()
                        .is_some_and(|extension| extension == std::env::consts::EXE_SUFFIX)
            })
            .collect::<Vec<_>>();
        binaries.sort();
        if binaries.len() == 1 {
            return Ok(binaries.remove(0));
        }
    }
    Err(
        Failure::not_found(format!("no native executable found for '{target}'"))
            .with_hint("build the Rust application with cargo build, or pass its executable"),
    )
}

/// Read the package name from the small, stable part of Cargo.toml used for
/// binary discovery. This is intentionally not a second TOML parser; a custom
/// target directory can always be handled with `narthex-runner`.
fn cargo_package_name(manifest: &Path) -> Option<String> {
    let text = std::fs::read_to_string(manifest).ok()?;
    let mut in_package = false;
    for line in text.lines() {
        let line = line.trim();
        if line.starts_with('[') {
            in_package = line == "[package]";
            continue;
        }
        if in_package
            && let Some((key, value)) = line.split_once('=')
            && key.trim() == "name"
        {
            let value = value.trim();
            let name = value
                .strip_prefix('"')
                .and_then(|value| value.strip_suffix('"'))
                .or_else(|| {
                    value
                        .strip_prefix('\'')
                        .and_then(|value| value.strip_suffix('\''))
                })?;
            return Some(name.to_string());
        }
    }
    None
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn target_paths_are_relative_to_the_supplied_directory() {
        let path = target_path("app.json", "project");
        assert!(path.ends_with(Path::new("project/app.json")));
    }

    #[test]
    fn cargo_package_names_are_read_only_from_the_package_table() {
        let directory = std::env::temp_dir().join(format!("narthex-target-{}", std::process::id()));
        let _ = std::fs::create_dir_all(&directory);
        let manifest = directory.join("Cargo.toml");
        std::fs::write(
            &manifest,
            "[package]\nname = \"demo-tool\"\n[dependencies]\nname = \"wrong\"\n",
        )
        .unwrap();
        assert_eq!(cargo_package_name(&manifest).as_deref(), Some("demo-tool"));
        let _ = std::fs::remove_dir_all(directory);
    }
}
