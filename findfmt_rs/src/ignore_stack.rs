//! Hierarchical `.gitignore`, `.git/info/exclude`, and global ignore evaluation (#582).

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::gitignore::GitignoreMatcher;
pub(crate) use crate::ignore_sources::is_path_ignored;
use crate::ignore_sources::{
    NativeIgnoreSource, ScopedIgnoreSpec, SpecSourceKey, load_root_npm_package_files,
    load_source_spec,
};
use crate::shebang::py_strip;
use crate::walker_types::GlobalIgnoreResolution;

/// Normalize Windows `\\?\` verbatim prefixes so canonicalized paths match Python `Path.resolve()`.
fn align_path_form(candidate: PathBuf, reference: &Path) -> PathBuf {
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

/// Locate the nearest enclosing Git repository root containing a `.git` directory or pointer file.
pub(crate) fn find_git_repo_root(start_dir: &Path) -> Option<PathBuf> {
    let resolved = fs::canonicalize(start_dir).map_or_else(
        |_| start_dir.to_path_buf(),
        |p| align_path_form(p, start_dir),
    );
    for directory in resolved.ancestors() {
        if directory.join(".git").exists() {
            return Some(directory.to_path_buf());
        }
    }
    None
}

fn collect_ancestor_dirs(resolved: &Path, git_root: Option<&Path>) -> Vec<PathBuf> {
    let Some(repo_root) = git_root else {
        return vec![resolved.to_path_buf()];
    };
    if resolved == repo_root {
        return vec![resolved.to_path_buf()];
    }
    let mut ancestors = Vec::new();
    for dir in resolved.ancestors() {
        ancestors.push(dir.to_path_buf());
        if dir == repo_root {
            break;
        }
    }
    ancestors.reverse();
    ancestors
}

fn expand_tilde(raw: &str, home_dir: Option<&Path>) -> PathBuf {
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
fn resolve_common_git_dir(resolved_gitdir: &Path) -> PathBuf {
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
            use std::ffi::OsStr;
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

fn find_git_config_excludes_with_xdg(
    base_dir: &Path,
    home_dir: Option<&Path>,
    xdg_override: Option<&std::ffi::OsStr>,
) -> Option<PathBuf> {
    let repo_val = resolve_repo_git_dir(base_dir).and_then(|git_dir| {
        let common = resolve_common_git_dir(&git_dir);
        parse_core_excludes_from_ini(&common.join("config"))
            .or_else(|| parse_core_excludes_from_ini(&git_dir.join("config")))
    });
    let val = repo_val
        .or_else(|| {
            let xdg = xdg_override.filter(|v| !v.is_empty())?;
            parse_core_excludes_from_ini(&PathBuf::from(xdg).join("git").join("config"))
        })
        .or_else(|| {
            let home = home_dir?;
            parse_core_excludes_from_ini(&home.join(".gitconfig")).or_else(|| {
                parse_core_excludes_from_ini(&home.join(".config").join("git").join("config"))
            })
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

fn find_standard_global_gitignore_with_xdg(
    xdg_override: Option<&std::ffi::OsStr>,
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

fn find_standard_global_gitignore(home_dir: Option<&Path>) -> Option<PathBuf> {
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

fn load_expanded_gitignore_spec(
    root: &Path,
    raw_path: &Path,
    home_dir: Option<&Path>,
    source: SpecSourceKey,
) -> Option<ScopedIgnoreSpec> {
    let expanded = match raw_path.to_str() {
        Some(s) => expand_tilde(s, home_dir),
        None => raw_path.to_path_buf(),
    };
    GitignoreMatcher::from_spec_file(root, &expanded)
        .map(|m| ScopedIgnoreSpec::gitignore(source, m))
}

fn append_gitignore_repo_specs(
    base_dir: &Path,
    git_root: Option<&Path>,
    home_dir: Option<&Path>,
    pre_resolved_global: &GlobalIgnoreResolution,
    specs: &mut Vec<ScopedIgnoreSpec>,
) {
    let global_opt = match pre_resolved_global {
        GlobalIgnoreResolution::ResolvedPath(gp) => Some(gp.clone()),
        GlobalIgnoreResolution::ResolvedNone => None,
        GlobalIgnoreResolution::Unresolved => find_global_gitignore_path(base_dir, home_dir),
    };
    if let Some(global_spec) =
        global_opt.and_then(|gp| GitignoreMatcher::from_spec_file(base_dir, &gp))
    {
        specs.push(ScopedIgnoreSpec::gitignore(
            SpecSourceKey::Builtin(NativeIgnoreSource::Gitignore),
            global_spec,
        ));
    }
    if let Some(excl) = git_root.and_then(load_git_exclude_spec) {
        specs.push(ScopedIgnoreSpec::gitignore(
            SpecSourceKey::Builtin(NativeIgnoreSource::Gitignore),
            excl,
        ));
    }
}

/// Discover and compile initial root ignore specifications (`resolve_specs_for_config` parity).
pub(crate) fn resolve_root_specs(
    root: &Path,
    active_sources: &[NativeIgnoreSource],
    custom_gitignore_file: Option<&Path>,
    ignore_files: &[PathBuf],
    home_dir: Option<&Path>,
    pre_resolved_global: &GlobalIgnoreResolution,
) -> Arc<[ScopedIgnoreSpec]> {
    let mut specs = Vec::new();
    if !active_sources.is_empty() {
        let needs_ancestors = active_sources.iter().any(|s| s.is_nested());
        let git_root = needs_ancestors.then(|| find_git_repo_root(root)).flatten();
        let ancestors = if needs_ancestors {
            collect_ancestor_dirs(root, git_root.as_deref())
        } else {
            vec![root.to_path_buf()]
        };
        let base_dir = git_root.as_deref().unwrap_or(root);

        for &source in active_sources {
            if source == NativeIgnoreSource::Gitignore {
                append_gitignore_repo_specs(
                    base_dir,
                    git_root.as_deref(),
                    home_dir,
                    pre_resolved_global,
                    &mut specs,
                );
            }
            if source == NativeIgnoreSource::Npm
                && let Some(pkg_spec) = load_root_npm_package_files(root)
            {
                specs.push(pkg_spec);
                continue;
            }
            if source.is_nested() {
                for dir in &ancestors {
                    if let Some(spec) = load_source_spec(source, dir) {
                        specs.push(spec);
                    }
                }
            } else if let Some(spec) = load_source_spec(source, root) {
                specs.push(spec);
            }
        }
    }
    if let Some(custom_path) = custom_gitignore_file
        && let Some(custom_spec) = load_expanded_gitignore_spec(
            root,
            custom_path,
            home_dir,
            SpecSourceKey::Builtin(NativeIgnoreSource::Gitignore),
        )
    {
        specs.push(custom_spec);
    }
    for ext_path in ignore_files {
        if let Some(ext_spec) =
            load_expanded_gitignore_spec(root, ext_path, home_dir, SpecSourceKey::ExplicitFile)
        {
            specs.push(ext_spec);
        }
    }
    Arc::from(specs)
}

/// Load nested child ignore specs during downward directory descent (`load_child_specs` parity).
pub(crate) fn load_child_specs(
    child_dir: &Path,
    active_specs: &Arc<[ScopedIgnoreSpec]>,
    active_sources: &[NativeIgnoreSource],
) -> Arc<[ScopedIgnoreSpec]> {
    let mut new_specs = Vec::new();
    for &source in active_sources {
        if !source.is_nested() {
            continue;
        }
        if source == NativeIgnoreSource::Gitignore
            && child_dir.join(".git").exists()
            && let Some(ex) = load_git_exclude_spec(child_dir)
        {
            new_specs.push(ScopedIgnoreSpec::gitignore(
                SpecSourceKey::Builtin(NativeIgnoreSource::Gitignore),
                ex,
            ));
        }
        if let Some(spec) = load_source_spec(source, child_dir) {
            new_specs.push(spec);
        }
    }
    if new_specs.is_empty() {
        return Arc::clone(active_specs);
    }
    let mut combined = Vec::with_capacity(active_specs.len() + new_specs.len());
    combined.extend(active_specs.iter().cloned());
    combined.extend(new_specs);
    Arc::from(combined)
}

#[cfg(test)]
#[path = "ignore_stack_tests.rs"]
mod tests;
