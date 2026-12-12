//! Git repository, worktree `commondir`, `.git/info/exclude`, and global gitignore discovery (#323, #582).

use std::ffi::OsStr;
use std::fs;
use std::path::{Path, PathBuf};

use crate::gitignore::GitignoreMatcher;
use crate::shebang::py_strip;

/// Normalize Windows `\\?\` verbatim prefixes so canonicalized paths match Python `Path.resolve()`.
pub(crate) fn align_path_form(candidate: PathBuf, reference: &Path) -> PathBuf {
    #[cfg(windows)]
    {
        let cand_lossy = candidate.as_os_str().to_string_lossy();
        let ref_lossy = reference.as_os_str().to_string_lossy();
        crate::metadata::normalize_windows_verbatim(&cand_lossy, &ref_lossy).unwrap_or(candidate)
    }
    #[cfg(not(windows))]
    {
        let _ = reference;
        candidate
    }
}

pub(crate) fn expand_tilde(raw: &str, home_dir: Option<&Path>) -> PathBuf {
    if let Some(home) = home_dir {
        if raw == "~" {
            return home.to_path_buf();
        }
        if let Some(rest) = raw.strip_prefix("~/").or_else(|| raw.strip_prefix("~\\")) {
            return home.join(rest);
        }
    }
    PathBuf::from(raw)
}

fn trim_crlf_bytes(mut raw: &[u8]) -> &[u8] {
    while let Some((&last, head)) = raw.split_last() {
        if last == b'\r' || last == b'\n' {
            raw = head;
        } else {
            break;
        }
    }
    raw
}

/// Resolve the effective Git common directory for a resolved `gitdir` (linked worktree `commondir`).
pub(crate) fn resolve_common_git_dir(resolved_gitdir: &Path) -> PathBuf {
    let try_common = (|| -> Option<PathBuf> {
        let commondir_file = resolved_gitdir.join("commondir");
        if !commondir_file.is_file() {
            return None;
        }
        let raw = fs::read(&commondir_file).ok()?;
        let trimmed = trim_crlf_bytes(&raw);
        if trimmed.is_empty() {
            return None;
        }
        #[cfg(unix)]
        let rel_path = {
            use std::os::unix::ffi::OsStrExt;
            PathBuf::from(OsStr::from_bytes(trimmed))
        };
        #[cfg(not(unix))]
        let rel_path = PathBuf::from(String::from_utf8_lossy(trimmed).into_owned());

        let joined = resolved_gitdir.join(rel_path);
        let candidate =
            fs::canonicalize(&joined).map_or(joined, |p| align_path_form(p, resolved_gitdir));
        candidate.is_dir().then_some(candidate)
    })();
    try_common.unwrap_or_else(|| resolved_gitdir.to_path_buf())
}

fn resolve_repo_git_dir(repo_root: &Path) -> Option<PathBuf> {
    let git_path = repo_root.join(".git");
    if git_path.is_dir() {
        return Some(git_path);
    }
    if git_path.is_file() {
        let raw = fs::read(&git_path).ok()?;
        let text = String::from_utf8_lossy(&raw);
        let rest = py_strip(&text).strip_prefix("gitdir:")?;
        let joined = repo_root.join(py_strip(rest));
        return Some(fs::canonicalize(&joined).map_or(joined, |p| align_path_form(p, repo_root)));
    }
    None
}

fn parse_core_excludes_from_ini(config_path: &Path) -> Option<String> {
    let raw = fs::read(config_path).ok()?;
    let content = String::from_utf8_lossy(&raw);
    let mut in_core = false;
    let mut found: Option<String> = None;
    for line in content.lines() {
        let trimmed = py_strip(line);
        if trimmed.is_empty() || trimmed.starts_with('#') || trimmed.starts_with(';') {
            continue;
        }
        if let Some(sec) = trimmed.strip_prefix('[').and_then(|s| s.strip_suffix(']')) {
            in_core = py_strip(sec).eq_ignore_ascii_case("core");
            continue;
        }
        if let Some((_, val)) = trimmed
            .split_once('=')
            .filter(|(key, _)| in_core && py_strip(key).eq_ignore_ascii_case("excludesfile"))
        {
            found = Some(py_strip(val).trim_matches('"').to_owned());
        }
    }
    found.filter(|s| !s.is_empty())
}

pub(crate) fn find_git_config_excludes_with_xdg(
    base_dir: &Path,
    home_dir: Option<&Path>,
    xdg_override: Option<&OsStr>,
) -> Option<PathBuf> {
    let repo_val = resolve_repo_git_dir(base_dir).and_then(|git_dir| {
        let common = resolve_common_git_dir(&git_dir);
        parse_core_excludes_from_ini(&common.join("config"))
            .or_else(|| parse_core_excludes_from_ini(&git_dir.join("config")))
    });
    let val = repo_val
        .or_else(|| {
            let home = home_dir?;
            parse_core_excludes_from_ini(&home.join(".gitconfig"))
        })
        .or_else(|| {
            if let Some(xdg) = xdg_override.filter(|v| !v.is_empty()) {
                parse_core_excludes_from_ini(&PathBuf::from(xdg).join("git").join("config"))
            } else {
                let home = home_dir?;
                parse_core_excludes_from_ini(&home.join(".config").join("git").join("config"))
            }
        })?;
    let mut configured = expand_tilde(&val, home_dir);
    if !configured.is_absolute() {
        configured = base_dir.join(configured);
    }
    configured.is_file().then_some(configured)
}

fn find_git_config_excludes_file(base_dir: &Path, home_dir: Option<&Path>) -> Option<PathBuf> {
    let xdg = std::env::var_os("XDG_CONFIG_HOME");
    find_git_config_excludes_with_xdg(base_dir, home_dir, xdg.as_deref())
}

pub(crate) fn find_standard_global_gitignore_with_xdg(
    xdg_override: Option<&OsStr>,
    home_dir: Option<&Path>,
) -> Option<PathBuf> {
    if let Some(xdg_os) = xdg_override.filter(|v| !v.is_empty()) {
        let xdg_path = PathBuf::from(xdg_os).join("git").join("ignore");
        return xdg_path.is_file().then_some(xdg_path);
    }
    let home = home_dir?;
    let fallback = home.join(".config").join("git").join("ignore");
    fallback.is_file().then_some(fallback)
}

pub(crate) fn find_standard_global_gitignore(home_dir: Option<&Path>) -> Option<PathBuf> {
    let xdg = std::env::var_os("XDG_CONFIG_HOME");
    find_standard_global_gitignore_with_xdg(xdg.as_deref(), home_dir)
}

/// Resolve the user's global gitignore path without spawning blocking child processes (`#323`, `#582`).
pub(crate) fn find_global_gitignore_path(
    base_dir: &Path,
    home_dir: Option<&Path>,
) -> Option<PathBuf> {
    find_git_config_excludes_file(base_dir, home_dir)
        .or_else(|| find_standard_global_gitignore(home_dir))
}

/// Load `.git/info/exclude` supporting `.git/` directories, submodules, and linked worktrees (`commondir`).
pub(crate) fn load_git_exclude_spec(repo_root: &Path) -> Option<GitignoreMatcher> {
    let resolved_gitdir = resolve_repo_git_dir(repo_root)?;
    let effective_dir = resolve_common_git_dir(&resolved_gitdir);
    GitignoreMatcher::from_spec_file(repo_root, &effective_dir.join("info").join("exclude"))
}
