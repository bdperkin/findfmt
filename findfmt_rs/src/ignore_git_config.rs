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
    while let Some((&last, head)) = raw.split_last()
        && (last == b'\r' || last == b'\n')
    {
        raw = head;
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

#[derive(Clone, Debug, Eq, PartialEq)]
pub(crate) enum NativeGitConfigOutcome {
    Found(PathBuf),
    NotConfigured,
    NeedsSubprocess,
}

enum SectionParse<'a> {
    Header(&'a str),
    Unparsable,
}

fn parse_section_header(trimmed: &str) -> Option<SectionParse<'_>> {
    let rest = trimmed.strip_prefix('[')?;
    let mut in_quotes = false;
    let mut escaped = false;
    for (idx, ch) in rest.char_indices() {
        if escaped {
            escaped = false;
            continue;
        }
        if ch == '\\' && in_quotes {
            escaped = true;
            continue;
        }
        if ch == '"' {
            in_quotes = !in_quotes;
            continue;
        }
        if !in_quotes && ch == ']' {
            let after = py_strip(&rest[idx + 1..]);
            if after.is_empty() || after.starts_with('#') || after.starts_with(';') {
                return Some(SectionParse::Header(py_strip(&rest[..idx])));
            }
            return Some(SectionParse::Unparsable);
        }
    }
    Some(SectionParse::Unparsable)
}

fn is_str_truthy(val: &str) -> bool {
    let lower = val.trim().trim_matches('"').to_ascii_lowercase();
    matches!(lower.as_str(), "1" | "true" | "yes" | "on")
}

pub(crate) fn parse_ini_excludes_and_includes(config_path: &Path) -> (Option<String>, bool) {
    let Some(inspected) = crate::header::read_header_nonblocking(config_path, 65_536) else {
        return (None, false);
    };
    let content = String::from_utf8_lossy(&inspected.buffer);
    let mut in_core = false;
    let mut in_extensions = false;
    let mut needs_subprocess = false;
    let mut found: Option<String> = None;
    for line in content.lines() {
        let trimmed = py_strip(line);
        if trimmed.is_empty() || trimmed.starts_with('#') || trimmed.starts_with(';') {
            continue;
        }
        if let Some(parsed) = parse_section_header(trimmed) {
            match parsed {
                SectionParse::Header(sec_trim) => {
                    let sec_head = sec_trim.split_whitespace().next().unwrap_or("");
                    if sec_head.eq_ignore_ascii_case("include")
                        || sec_head.eq_ignore_ascii_case("includeif")
                    {
                        needs_subprocess = true;
                    }
                    in_core = sec_trim.eq_ignore_ascii_case("core");
                    in_extensions = sec_trim.eq_ignore_ascii_case("extensions");
                }
                SectionParse::Unparsable => {
                    needs_subprocess = true;
                }
            }
            continue;
        }
        if let Some((key, val)) = trimmed.split_once('=') {
            let key_trim = py_strip(key);
            let has_comment = val.contains('#') || val.contains(';');
            if in_core && key_trim.eq_ignore_ascii_case("excludesfile") {
                if has_comment || val.ends_with('\\') {
                    needs_subprocess = true;
                } else {
                    found = Some(py_strip(val).trim_matches('"').to_owned());
                }
            } else if in_extensions
                && key_trim.eq_ignore_ascii_case("worktreeconfig")
                && (has_comment || is_str_truthy(val))
            {
                needs_subprocess = true;
            }
        } else if in_extensions
            && trimmed
                .split(['#', ';'])
                .next()
                .is_some_and(|k| py_strip(k).eq_ignore_ascii_case("worktreeconfig"))
        {
            needs_subprocess = true;
        }
    }
    (found, needs_subprocess)
}

fn is_env_truthy(val: &OsStr) -> bool {
    is_str_truthy(&val.to_string_lossy())
}

pub(crate) fn collect_git_config_files(
    base_dir: &Path,
    home_dir: Option<&Path>,
    xdg_override: Option<&OsStr>,
    global_override: Option<&OsStr>,
    nosystem: bool,
    system_override: Option<&OsStr>,
) -> Vec<PathBuf> {
    let mut files = Vec::new();
    if let Some(git_dir) = resolve_repo_git_dir(base_dir) {
        let common = resolve_common_git_dir(&git_dir);
        files.push(common.join("config"));
    }
    if let Some(global_cfg) = global_override {
        if !global_cfg.is_empty() {
            files.push(PathBuf::from(global_cfg));
        }
    } else {
        if let Some(home) = home_dir {
            files.push(home.join(".gitconfig"));
        }
        if let Some(xdg) = xdg_override.filter(|v| !v.is_empty()) {
            files.push(PathBuf::from(xdg).join("git").join("config"));
        } else if let Some(home) = home_dir {
            files.push(home.join(".config").join("git").join("config"));
        }
    }
    if !nosystem {
        if let Some(sys_cfg) = system_override {
            if !sys_cfg.is_empty() {
                files.push(PathBuf::from(sys_cfg));
            }
        } else {
            #[cfg(unix)]
            files.push(PathBuf::from("/etc/gitconfig"));
        }
    }
    files
}

fn resolve_configured_excludes_path(
    val: &str,
    base_dir: &Path,
    home_dir: Option<&Path>,
) -> Option<PathBuf> {
    if val.is_empty() {
        return None;
    }
    let mut configured = expand_tilde(val, home_dir);
    if !configured.is_absolute() {
        configured = base_dir.join(configured);
    }
    configured.is_file().then_some(configured)
}

/// Resolve global gitignore natively without spawning `git`, requesting subprocess only for `[include]`.
pub(crate) fn resolve_global_gitignore_native(
    base_dir: &Path,
    home_dir: Option<&Path>,
) -> NativeGitConfigOutcome {
    if std::env::var_os("GIT_DIR").is_some_and(|v| !v.is_empty())
        || std::env::var_os("GIT_CONFIG").is_some_and(|v| !v.is_empty())
        || std::env::var_os("GIT_CONFIG_PARAMETERS").is_some_and(|v| !v.is_empty())
        || std::env::var_os("GIT_CONFIG_COUNT").is_some_and(|v| !v.is_empty())
    {
        return NativeGitConfigOutcome::NeedsSubprocess;
    }
    let xdg = std::env::var_os("XDG_CONFIG_HOME");
    let global_cfg = std::env::var_os("GIT_CONFIG_GLOBAL");
    let nosystem = std::env::var_os("GIT_CONFIG_NOSYSTEM").is_some_and(|v| is_env_truthy(&v));
    let sys_cfg = std::env::var_os("GIT_CONFIG_SYSTEM");
    let files = collect_git_config_files(
        base_dir,
        home_dir,
        xdg.as_deref(),
        global_cfg.as_deref(),
        nosystem,
        sys_cfg.as_deref(),
    );
    let mut winner: Option<String> = None;
    for path in &files {
        let (val, has_include) = parse_ini_excludes_and_includes(path);
        if has_include {
            return NativeGitConfigOutcome::NeedsSubprocess;
        }
        if winner.is_none() && val.is_some() {
            winner = val;
        }
    }
    if let Some(ref raw) = winner
        && let Some(found) = resolve_configured_excludes_path(raw, base_dir, home_dir)
    {
        return NativeGitConfigOutcome::Found(found);
    }
    match find_standard_global_gitignore_with_xdg(xdg.as_deref(), home_dir) {
        Some(path) => NativeGitConfigOutcome::Found(path),
        None => NativeGitConfigOutcome::NotConfigured,
    }
}

pub(crate) fn find_git_config_excludes_with_xdg(
    base_dir: &Path,
    home_dir: Option<&Path>,
    xdg_override: Option<&OsStr>,
) -> Option<PathBuf> {
    let files = collect_git_config_files(base_dir, home_dir, xdg_override, None, true, None);
    for path in &files {
        let (val, _) = parse_ini_excludes_and_includes(path);
        if let Some(raw) = val {
            return resolve_configured_excludes_path(&raw, base_dir, home_dir);
        }
    }
    None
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
