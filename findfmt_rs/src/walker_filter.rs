//! Shared entry filtering, `-x` device confinement, and `RawClassifyInput` construction (#582).

use std::ffi::OsStr;
use std::fs;
use std::path::{Path, PathBuf};

use crate::classifier::{RawClassifyInput, chain_uses_python_mimetypes};
use crate::ignore_sources::ScopedIgnoreSpec;
use crate::ignore_stack::is_path_ignored;
use crate::metadata::RawStat;
use crate::walker_types::{ScannedEntry, WalkConfig};

/// Post-filter entry classification avoiding multi-bool flags.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum EntryKind {
    Dir,
    RegularFile,
    SymlinkFile,
    Other,
}

/// Post-filter directory entry metadata carried into traversal batches and classification.
pub(crate) struct FilteredEntry {
    pub path: PathBuf,
    pub kind: EntryKind,
    pub cached_stat: Option<RawStat>,
}

/// Optional MIME guess computed during tag prefiltering to avoid duplicate lookups.
pub(crate) enum PrefilterMime {
    Uncomputed,
    Resolved(Option<String>),
}

enum DeviceCheck {
    Excluded,
    Keep(Option<RawStat>),
}

/// Return `true` when `name` starts with `'.'`.
pub(crate) fn is_hidden_name(name: &OsStr) -> bool {
    #[cfg(unix)]
    {
        use std::os::unix::ffi::OsStrExt;
        name.as_bytes().first() == Some(&b'.')
    }
    #[cfg(not(unix))]
    {
        name.to_string_lossy().starts_with('.')
    }
}

/// Mirror `src/findfmt/traversal/_pruning.py:should_skip_dir`.
pub(crate) fn should_skip_dir(dir_name: &OsStr, include_hidden: bool) -> bool {
    dir_name == OsStr::new(".git") || (!include_hidden && is_hidden_name(dir_name))
}

/// Revalidate a queued directory path before opening or loading child ignore files (`#582`).
///
/// When `follow_symlinks` is `false`, rejects paths replaced with symlinks or non-directories
/// after parent enumeration while allowing unreadable real directories (`chmod 000`) to proceed
/// so `read_dir` reports `PermissionError` via `on_error`.
pub(crate) fn is_valid_descent_dir(dir: &Path, follow_symlinks: bool) -> bool {
    if follow_symlinks {
        return true;
    }
    match fs::symlink_metadata(dir) {
        Ok(meta) => !meta.file_type().is_symlink() && meta.file_type().is_dir(),
        Err(_) => true,
    }
}

pub(crate) use crate::walker_types::resolve_relative_pathbuf;

/// Resolve platform filesystem device ID (`st_dev`) mirroring `src/findfmt/traversal/devices.py`.
pub(crate) fn resolve_device_id(
    path: &Path,
    is_symlink: bool,
    follow_symlinks: bool,
) -> Option<u64> {
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let _ = is_symlink;
        let meta = if follow_symlinks {
            fs::metadata(path).ok()?
        } else {
            fs::symlink_metadata(path).ok()?
        };
        Some(meta.dev())
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::OpenOptionsExt;

        const FILE_FLAG_BACKUP_SEMANTICS: u32 = 0x0200_0000;
        const FILE_FLAG_OPEN_REPARSE_POINT: u32 = 0x0020_0000;

        let _ = is_symlink;
        let mut flags = FILE_FLAG_BACKUP_SEMANTICS;
        if !follow_symlinks {
            flags |= FILE_FLAG_OPEN_REPARSE_POINT;
        }
        let handle = fs::OpenOptions::new()
            .access_mode(0)
            .share_mode(7)
            .custom_flags(flags)
            .open(path)
            .ok()?;
        let info = winapi_util::file::information(&handle).ok()?;
        Some(info.volume_serial_number())
    }
    #[cfg(all(not(unix), not(windows)))]
    {
        let _ = (path, is_symlink, follow_symlinks);
        Some(0)
    }
}

fn check_entry_device_and_stat(
    entry_path: &Path,
    is_symlink: bool,
    follow_symlinks: bool,
    root_dev: Option<u64>,
    cached_stat: Option<RawStat>,
) -> DeviceCheck {
    let Some(expected_dev) = root_dev else {
        return DeviceCheck::Keep(cached_stat);
    };
    if let Some(ref raw) = cached_stat
        && let Some(dev_u128) = raw.dev
        && u64::try_from(dev_u128).ok() == Some(expected_dev)
    {
        return DeviceCheck::Keep(cached_stat);
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::MetadataExt;
        let _ = is_symlink;
        let meta = if follow_symlinks {
            fs::metadata(entry_path).ok()
        } else {
            fs::symlink_metadata(entry_path).ok()
        };
        let Some(meta) = meta else {
            return DeviceCheck::Excluded;
        };
        if meta.dev() != expected_dev {
            return DeviceCheck::Excluded;
        }
        DeviceCheck::Keep(Some(RawStat::from_std_metadata(&meta)))
    }
    #[cfg(not(unix))]
    {
        if resolve_device_id(entry_path, is_symlink, follow_symlinks) == Some(expected_dev) {
            DeviceCheck::Keep(cached_stat)
        } else {
            DeviceCheck::Excluded
        }
    }
}

const fn entry_kind_from_flags(is_dir: bool, is_file: bool, file_kind: EntryKind) -> EntryKind {
    if is_dir {
        EntryKind::Dir
    } else if is_file {
        file_kind
    } else {
        EntryKind::Other
    }
}

fn classify_entry_kind(
    entry: &ScannedEntry,
    is_symlink: bool,
    follow_symlinks: bool,
    cached_stat: &mut Option<RawStat>,
) -> Option<EntryKind> {
    if !is_symlink {
        if let Some(ft) = entry.file_type {
            return Some(entry_kind_from_flags(
                ft.is_dir(),
                ft.is_file(),
                EntryKind::RegularFile,
            ));
        }
        let meta = fs::symlink_metadata(&entry.path).ok()?;
        let kind = entry_kind_from_flags(meta.is_dir(), meta.is_file(), EntryKind::RegularFile);
        if cached_stat.is_none() {
            *cached_stat = Some(RawStat::from_std_metadata(&meta));
        }
        return Some(kind);
    }
    if !follow_symlinks {
        return Some(EntryKind::SymlinkFile);
    }
    let target_meta = fs::metadata(&entry.path).ok()?;
    Some(entry_kind_from_flags(
        target_meta.is_dir(),
        target_meta.is_file(),
        EntryKind::SymlinkFile,
    ))
}

/// Filter a directory entry by hidden status, `-x` device boundary, gitignore, and `-I` patterns.
pub(crate) fn filter_entry_nogil(
    entry: &ScannedEntry,
    config: &WalkConfig,
    specs: &[ScopedIgnoreSpec],
    root_dev: Option<u64>,
    base_root: &Path,
) -> Option<FilteredEntry> {
    if !config.scope.include_hidden && is_hidden_name(&entry.file_name) {
        return None;
    }
    let is_symlink = match entry.file_type {
        Some(ft) => ft.is_symlink(),
        None => fs::symlink_metadata(&entry.path).is_ok_and(|m| m.file_type().is_symlink()),
    };
    let mut cached_stat = entry.cached_stat.clone();
    if config.bounds.one_file_system {
        cached_stat = match check_entry_device_and_stat(
            &entry.path,
            is_symlink,
            config.scope.follow_symlinks,
            root_dev,
            cached_stat,
        ) {
            DeviceCheck::Excluded => return None,
            DeviceCheck::Keep(st) => st,
        };
    }

    let kind = classify_entry_kind(
        entry,
        is_symlink,
        config.scope.follow_symlinks,
        &mut cached_stat,
    )?;
    let is_dir = kind == EntryKind::Dir;
    if !specs.is_empty() && is_path_ignored(&entry.path, is_dir, specs) {
        return None;
    }
    if config
        .matcher
        .should_exclude(&entry.path, is_dir, Some(base_root))
    {
        return None;
    }
    Some(FilteredEntry {
        path: entry.path.clone(),
        kind,
        cached_stat,
    })
}

/// Build a `RawClassifyInput` for a filesystem path during GIL-free traversal.
pub(crate) fn build_raw_classify_input(
    path: PathBuf,
    follow_symlinks: bool,
    accumulated_size: Option<u64>,
    config: &WalkConfig,
) -> RawClassifyInput {
    build_raw_classify_input_with_hints(
        path,
        follow_symlinks,
        accumulated_size,
        config,
        PrefilterMime::Uncomputed,
        false,
        None,
    )
}

/// Build a `RawClassifyInput`, optionally reusing prefilter MIME and cached `RawStat` hints.
pub(crate) fn build_raw_classify_input_with_hints(
    path: PathBuf,
    follow_symlinks: bool,
    accumulated_size: Option<u64>,
    config: &WalkConfig,
    pre_guessed_mime_hint: PrefilterMime,
    is_symlink_hint: bool,
    cached_stat: Option<RawStat>,
) -> RawClassifyInput {
    let str_path = path.to_string_lossy().into_owned();
    let filename = path
        .file_name()
        .map_or_else(String::new, |n| n.to_string_lossy().into_owned());
    let pre_guessed_mime = match pre_guessed_mime_hint {
        PrefilterMime::Resolved(already) => Some(already),
        PrefilterMime::Uncomputed => chain_uses_python_mimetypes(&config.classifiers)
            .then(|| config.mime_snapshot.guess_mime_type(&str_path)),
    };
    #[cfg(unix)]
    let pre_stat = cached_stat.map(|raw| {
        let is_reg = raw.is_reg();
        let sz = raw.size;
        (is_symlink_hint, true, is_reg, sz, Some(raw))
    });
    #[cfg(not(unix))]
    let pre_stat = {
        let _ = (is_symlink_hint, cached_stat);
        match fs::symlink_metadata(&path).ok() {
            Some(lst) => {
                let is_sym = lst.file_type().is_symlink();
                let eff_opt = if is_sym && follow_symlinks {
                    fs::metadata(&path).ok()
                } else {
                    Some(lst)
                };
                match eff_opt {
                    Some(eff) => {
                        let raw = RawStat::from_std_metadata(&eff);
                        let is_reg = raw.is_reg();
                        let sz = raw.size;
                        Some((is_sym, true, is_reg, sz, Some(raw)))
                    }
                    None => Some((is_sym, false, false, 0, None)),
                }
            }
            None => Some((false, false, false, 0, None)),
        }
    };

    RawClassifyInput {
        path,
        str_path,
        filename,
        follow_symlinks,
        accumulated_size,
        pre_stat,
        pre_guessed_mime,
    }
}

#[cfg(test)]
#[path = "walker_filter_tests.rs"]
mod tests;
