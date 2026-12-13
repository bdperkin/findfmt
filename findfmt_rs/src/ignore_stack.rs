//! Hierarchical `.gitignore`, `.git/info/exclude`, and global ignore evaluation (#582).

use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::gitignore::GitignoreMatcher;
pub(crate) use crate::ignore_git_config::{
    align_path_form, expand_tilde, find_global_gitignore_path, load_git_exclude_spec,
};
#[cfg(test)]
pub(crate) use crate::ignore_git_config::{
    find_git_config_excludes_with_xdg, find_standard_global_gitignore,
    find_standard_global_gitignore_with_xdg, resolve_common_git_dir,
};
pub(crate) use crate::ignore_sources::is_path_ignored;
use crate::ignore_sources::{
    NativeIgnoreSource, ScopedIgnoreSpec, SpecSourceKey, load_root_npm_package_files,
    load_source_spec,
};
use crate::walker_types::{GlobalIgnoreResolution, ScannedEntry};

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

fn has_entry_ascii_ci(entries: &[ScannedEntry], expected: &str) -> bool {
    entries.iter().any(|e| {
        e.file_name
            .to_str()
            .is_some_and(|name| name.eq_ignore_ascii_case(expected))
    })
}

/// Load nested child ignore specs using already-scanned directory entries to avoid redundant `stat`s.
pub(crate) fn load_child_specs_from_entries(
    child_dir: &Path,
    entries: &[ScannedEntry],
    active_specs: &Arc<[ScopedIgnoreSpec]>,
    active_sources: &[NativeIgnoreSource],
) -> Arc<[ScopedIgnoreSpec]> {
    if active_sources.is_empty() {
        return Arc::clone(active_specs);
    }
    let mut new_specs = Vec::new();
    for &source in active_sources {
        if !source.is_nested() {
            continue;
        }
        if source == NativeIgnoreSource::Gitignore
            && has_entry_ascii_ci(entries, ".git")
            && let Some(ex) = load_git_exclude_spec(child_dir)
        {
            new_specs.push(ScopedIgnoreSpec::gitignore(
                SpecSourceKey::Builtin(NativeIgnoreSource::Gitignore),
                ex,
            ));
        }
        if has_entry_ascii_ci(entries, source.filename())
            && let Some(spec) = load_source_spec(source, child_dir)
        {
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
