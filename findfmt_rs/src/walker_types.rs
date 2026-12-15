//! Core GIL-free traversal types, directory keys, and PEP 383 codepoint ordering (#582).

use std::cmp::Ordering;
use std::collections::{HashMap, HashSet};
use std::ffi::{OsStr, OsString};
use std::fs;
use std::io;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::classifier::{ClassifierKind, RawClassifiedFile};
use crate::ignore_sources::NativeIgnoreSource;
use crate::metadata::RawStat;
use crate::mime::guess_mime_with_lookup;
use crate::patterns::PatternMatcher;
use crate::tags::FilterCriteria;

/// Canonical sort key variants mirroring `findfmt.models.SortKey`.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum WalkSortKey {
    Name,
    Version,
    Time,
    Ctime,
    Size,
    None,
}

/// Owned, GIL-free snapshot of Python's live `mimetypes._db` maps.
#[derive(Clone, Debug, Default)]
pub(crate) struct MimeSnapshot {
    pub strict: HashMap<String, String>,
    pub suffixes: HashMap<String, String>,
    pub encodings: HashSet<String>,
}

impl MimeSnapshot {
    /// Guess MIME type for `str_path` without holding the Python GIL.
    pub(crate) fn guess_mime_type(&self, str_path: &str) -> Option<String> {
        guess_mime_with_lookup(
            str_path,
            |k| self.suffixes.get(k).cloned(),
            |k| self.encodings.contains(k),
            |k| self.strict.get(k).cloned(),
        )
    }
}

/// Portable directory identity key for cycle detection and `--prune` memoization (`#318`, `#345`).
#[derive(Clone, Debug, Eq, Hash, PartialEq)]
pub(crate) enum DirKey {
    #[cfg(unix)]
    Inode(u64, u64),
    #[cfg(not(unix))]
    Canonical(PathBuf),
}

impl DirKey {
    /// Resolve the canonical directory identity (following symlinks) or `None` on `OSError`.
    pub(crate) fn from_dir(path: &Path) -> Option<Self> {
        #[cfg(unix)]
        {
            use std::os::unix::fs::MetadataExt;
            let meta = fs::metadata(path).ok()?;
            Some(Self::Inode(meta.dev(), meta.ino()))
        }
        #[cfg(not(unix))]
        {
            fs::canonicalize(path).ok().map(Self::Canonical)
        }
    }

    /// Revalidate descent directory and extract its identity key in a single syscall on Unix.
    pub(crate) fn from_valid_descent_dir(path: &Path, follow_symlinks: bool) -> Option<Self> {
        #[cfg(unix)]
        if !follow_symlinks {
            use std::os::unix::fs::MetadataExt;
            let meta = fs::symlink_metadata(path).ok()?;
            return (!meta.file_type().is_symlink() && meta.file_type().is_dir())
                .then(|| Self::Inode(meta.dev(), meta.ino()));
        }
        #[cfg(not(unix))]
        if !crate::walker_filter::is_valid_descent_dir(path, follow_symlinks) {
            return None;
        }
        Self::from_dir(path)
    }
}

/// Scoped memoization key for `--prune` descendant discovery.
pub(crate) type PruneMemoKey = (DirKey, Option<PathBuf>);

/// Depth-aware memoization entry for `--prune` descendant discovery.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum PruneCache {
    Matched {
        searched_from_depth: usize,
    },
    Empty {
        searched_from_depth: usize,
        had_cycle_skip: bool,
    },
}

/// Tri-state outcome for pre-resolved global gitignore discovery (`#582`).
#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub(crate) enum GlobalIgnoreResolution {
    /// No Python lookup was performed; fall back to native INI/XDG discovery.
    #[default]
    Unresolved,
    /// Native or Python global-ignore lookup completed and found no active file.
    ResolvedNone,
    /// Native or Python global-ignore lookup resolved a concrete global gitignore path.
    ResolvedPath(PathBuf),
}

/// Pre-resolved root target passed into `NativeWalker`.
#[derive(Clone, Debug)]
pub(crate) struct RootTarget {
    pub resolved_root: Option<PathBuf>,
    pub prefix: Option<PathBuf>,
    pub global_gitignore: GlobalIgnoreResolution,
    pub initial_error: Option<WalkOsError>,
}

/// Entry visibility, symlink dereferencing, and directory-only emission flags.
#[derive(Clone, Copy, Debug)]
pub(crate) struct WalkScope {
    pub include_hidden: bool,
    pub follow_symlinks: bool,
    pub dirs_only: bool,
}

/// Traversal depth, filesystem boundary, pruning, and disk-usage flags.
#[derive(Clone, Copy, Debug)]
pub(crate) struct WalkBounds {
    pub one_file_system: bool,
    pub prune_empty: bool,
    pub accumulate_size: bool,
    pub max_depth: Option<usize>,
    pub file_limit: Option<usize>,
}

/// Entry ordering options for directory enumeration.
#[derive(Clone, Copy, Debug)]
pub(crate) struct WalkSort {
    pub sort_by: WalkSortKey,
    pub reverse_sort: bool,
    pub dirs_first: bool,
    pub ignore_case: bool,
}

/// Pure-Rust traversal configuration mirroring `TraversalConfig`.
#[derive(Clone, Debug)]
pub(crate) struct WalkConfig {
    pub active_ignore_sources: Vec<NativeIgnoreSource>,
    pub custom_gitignore_file: Option<PathBuf>,
    pub ignore_files: Vec<PathBuf>,
    pub scope: WalkScope,
    pub bounds: WalkBounds,
    pub sort: WalkSort,
    pub filter: FilterCriteria,
    pub matcher: PatternMatcher,
    pub home_dir: Option<PathBuf>,
    pub pathext_upper: Option<Vec<String>>,
    pub unicode_major: u8,
    pub mime_snapshot: Arc<MimeSnapshot>,
    pub classifiers: Vec<ClassifierKind>,
}

impl WalkConfig {
    /// Return `true` when only the default `identify` classifier is configured.
    pub(crate) fn is_default_identify_only(&self) -> bool {
        self.classifiers.as_slice() == [ClassifierKind::Identify]
    }

    /// Return `true` when the built-in `gitignore` source is active.
    pub(crate) fn has_gitignore_source(&self) -> bool {
        self.active_ignore_sources
            .contains(&NativeIgnoreSource::Gitignore)
    }
}

/// OS error captured during GIL-free traversal for chronological `on_error` delivery.
#[derive(Clone, Debug)]
pub(crate) struct WalkOsError {
    pub raw_errno: Option<i32>,
    pub path: PathBuf,
}

impl WalkOsError {
    pub(crate) fn from_io(err: &io::Error, path: &Path) -> Self {
        Self {
            raw_errno: err.raw_os_error(),
            path: path.to_path_buf(),
        }
    }
}

/// Classified item emitted by `NativeWalker` ready for `FileInfo` construction.
#[derive(Clone, Debug)]
pub(crate) struct WalkYieldItem {
    pub path: PathBuf,
    pub str_path: String,
    pub filename: String,
    pub root_path: PathBuf,
    pub prefix: Option<PathBuf>,
    pub has_entry: bool,
    pub follow_symlinks: bool,
    #[cfg(not(unix))]
    pub inherited_match: bool,
    pub classified: RawClassifiedFile,
}

/// Chronological event produced by `NativeWalker::next_batch`.
#[derive(Clone, Debug)]
pub(crate) enum WalkEvent {
    Error(WalkOsError),
    Item(Box<WalkYieldItem>),
}

/// Lightweight directory entry snapshot produced by `read_dir`.
#[derive(Clone, Debug)]
pub(crate) struct ScannedEntry {
    pub path: PathBuf,
    pub file_name: OsString,
    pub file_type: Option<fs::FileType>,
    pub cached_stat: Option<RawStat>,
}

/// Compute `relative_path` mirroring `classifier.py:_resolve_relative`.
pub(crate) fn resolve_relative_pathbuf(
    path: &Path,
    base_root: &Path,
    prefix: Option<&Path>,
) -> PathBuf {
    let Ok(rel) = path.strip_prefix(base_root) else {
        return path.to_path_buf();
    };
    let rel_norm = if rel.as_os_str().is_empty() {
        Path::new(".")
    } else {
        rel
    };
    match prefix {
        Some(pfx) if !pfx.as_os_str().is_empty() && pfx != Path::new(".") => pfx.join(rel_norm),
        _ => rel_norm.to_path_buf(),
    }
}

/// Exact Python `str` ordering (`PEP 383` `surrogateescape`) for two `OsStr`s (zero-allocation for valid UTF-8 on Unix).
pub(crate) fn cmp_surrogateescape_osstr(a: &OsStr, b: &OsStr) -> Ordering {
    #[cfg(unix)]
    {
        if let (Some(sa), Some(sb)) = (a.to_str(), b.to_str()) {
            return sa.cmp(sb);
        }
        surrogateescape_codepoints(a, false).cmp(&surrogateescape_codepoints(b, false))
    }
    #[cfg(not(unix))]
    {
        a.to_string_lossy().cmp(&b.to_string_lossy())
    }
}

/// Convert `OsStr` into PEP 383 `surrogateescape` codepoints (`u32`) for exact Python `str` ordering.
pub(crate) fn surrogateescape_codepoints(name: &OsStr, ignore_case: bool) -> Vec<u32> {
    #[cfg(unix)]
    {
        use std::os::unix::ffi::OsStrExt;
        let bytes = name.as_bytes();
        let mut out = Vec::with_capacity(bytes.len());
        for chunk in bytes.utf8_chunks() {
            if ignore_case {
                out.extend(chunk.valid().to_lowercase().chars().map(u32::from));
            } else {
                out.extend(chunk.valid().chars().map(u32::from));
            }
            for &bad in chunk.invalid() {
                out.push(0xDC00 + u32::from(bad));
            }
        }
        out
    }
    #[cfg(not(unix))]
    {
        let lossy = name.to_string_lossy();
        if ignore_case {
            lossy.to_lowercase().chars().map(u32::from).collect()
        } else {
            lossy.chars().map(u32::from).collect()
        }
    }
}
