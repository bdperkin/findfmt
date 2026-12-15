//! GIL-free file classification engine mirroring `src/findfmt/classifier.py` (#583, #112, #810-#814).

use std::cell::OnceCell;
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

use crate::classifier_batch::{build_eval_ctx, classify_batch_at_magika_stage};
pub use crate::classifier_helpers::SymlinkState;
use crate::classifier_helpers::{ChainEntryState, structural_tags_nogil};
use crate::classifier_stages::{
    StageOutcome, evaluate_stages_until_match, first_stage_reads_header, is_standalone_unavailable,
    select_chain_and_header_limit,
};
use crate::magika_backend::is_magika_compiled;
use crate::metadata::{RawStat, classification_indicator, format_filemode};
use crate::tags::{FilterCriteria, TagRegistry};
use crate::tree_magic::{TreeMagicStatus, tree_magic_status};

/// Built-in native classification backend variants (#112, #810, #811, #812, #813, #814).
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum ClassifierKind {
    /// Default `identify` + shebang + `mimetypes` enrichment backend.
    #[default]
    Identify,
    /// Rapid magic-number header signature backend via `infer` (#811).
    Infer,
    /// Optional deep seekable container & magic-signature backend via `file-format` (#812).
    FileFormat,
    /// Optional bounded `3 KiB` (`3072`-byte) header-tree & parent-MIME backend via `mimetype-detector` (#812).
    MimetypeDetector,
    /// Optional subclass-aware `FreeDesktop` MIME hierarchy backend via `tree_magic_mini` (#813).
    TreeMagic,
    /// Optional AI-powered text and code content detector via `magika` (#814).
    Magika,
    /// Zero-content-I/O extension lookup mirroring Python's `mimetypes` module.
    Mimetypes,
    /// Zero-I/O deterministic compile-time extension lookup via `mime_guess` (#810).
    MimeGuess,
}

impl ClassifierKind {
    /// Parse a normalized classifier identifier into a native [`ClassifierKind`].
    #[must_use]
    pub fn from_name(name: &str) -> Option<Self> {
        match name.trim().to_ascii_lowercase().as_str() {
            "identify" => Some(Self::Identify),
            "infer" => Some(Self::Infer),
            "file_format" | "file-format" => Some(Self::FileFormat),
            "mimetype_detector" | "mimetype-detector" => Some(Self::MimetypeDetector),
            "tree_magic" | "tree-magic" | "tree_magic_mini" | "tree-magic-mini" => {
                Some(Self::TreeMagic)
            }
            "magika" => Some(Self::Magika),
            "mimetypes" => Some(Self::Mimetypes),
            "mime_guess" | "mime-guess" => Some(Self::MimeGuess),
            _ => None,
        }
    }
}

/// Return `true` when `chain` requires Python `mimetypes._db` lookup (including `identify`,
/// `mimetypes`, empty chains, or standalone unavailable optional backends falling back to `Identify`).
#[must_use]
pub fn chain_uses_python_mimetypes(chain: &[ClassifierKind]) -> bool {
    let tree_magic_active = matches!(tree_magic_status(), TreeMagicStatus::Active(_));
    is_standalone_unavailable(chain, tree_magic_active)
        || chain
            .iter()
            .any(|k| matches!(k, ClassifierKind::Identify | ClassifierKind::Mimetypes))
}

/// Pure-Rust input descriptor for classifying a single path without holding the Python GIL.
#[derive(Clone, Debug)]
pub struct RawClassifyInput {
    /// Filesystem path to inspect.
    pub path: PathBuf,
    /// String form of `path` (`str(path)`) for filename and MIME evaluation.
    pub str_path: String,
    /// Lossy UTF-8 basename of `path` (`to_string_lossy()`; invalid bytes become `U+FFFD`).
    pub filename: String,
    /// Whether symbolic links should be dereferenced during metadata and header inspection.
    pub follow_symlinks: bool,
    /// Optional pre-accumulated `--du` directory or file byte size.
    pub accumulated_size: Option<u64>,
    /// Optional cached stat tuple `(is_symlink, exists, is_file, size_bytes, raw_stat)` reused by `NativeWalker` / Python.
    pub pre_stat: Option<(bool, bool, bool, u64, Option<RawStat>)>,
    /// Optional MIME type resolved from Python's live `mimetypes._db` before releasing the GIL.
    pub pre_guessed_mime: Option<Option<String>>,
}

/// Pure-Rust classification result produced inside `py.detach(...)` before building `FileInfo`.
#[derive(Clone, Debug)]
pub struct RawClassifiedFile {
    /// Whether the target path exists on disk (or as an unfollowed symlink).
    pub exists: bool,
    /// Whether the effective metadata denotes a directory.
    pub is_dir: bool,
    /// Symbolic link status and optional link target path.
    pub symlink: SymlinkState,
    /// Whether the entry has executable permissions (or `PATHEXT` / shebang on Windows).
    pub is_executable: bool,
    /// Effective byte size reported for `FileInfo.size_bytes`.
    pub size_bytes: u64,
    /// Optional pre-accumulated `--du` directory size.
    pub accumulated_size: Option<u64>,
    /// Ordered set of `identify` and MIME tags.
    pub tags: BTreeSet<String>,
    /// Extracted `#!` header line when present on a regular file.
    pub shebang: Option<String>,
    /// Guessed MIME type (`type/subtype`), if any.
    pub mime_type: Option<String>,
    /// Formatted 10-character POSIX mode string (`-rwxr-xr-x`).
    pub permissions_str: Option<String>,
    /// Numeric owner user ID (`st_uid`).
    pub uid: Option<u32>,
    /// Numeric owner group ID (`st_gid`).
    pub gid: Option<u32>,
    /// Filesystem inode identifier (`st_ino`).
    pub inode: Option<u128>,
    /// Filesystem device identifier (`st_dev`).
    pub device: Option<u128>,
    /// Last modification timestamp in seconds since the Unix epoch.
    pub mtime: Option<f64>,
    /// Metadata change / creation timestamp in seconds since the Unix epoch.
    pub ctime: Option<f64>,
    /// Optional `ls -F` classification indicator (`"/"`, `"@"`, `"*"`, `"|"`, `"="`, `">"`).
    pub indicator: Option<&'static str>,
}

impl RawClassifiedFile {
    /// Return `true` when the classified entry is a symbolic link.
    #[must_use]
    pub const fn is_symlink(&self) -> bool {
        self.symlink.is_symlink()
    }

    /// Return the symbolic link target path when present.
    #[must_use]
    pub fn symlink_target(&self) -> Option<&Path> {
        self.symlink.target()
    }
}

pub(crate) fn finalize_classified_outcome(
    input: &RawClassifyInput,
    state: ChainEntryState,
    matched_result: Option<StageOutcome>,
    pathext_upper: Option<&[String]>,
) -> RawClassifiedFile {
    let (tags, shebang, mime_type) = matched_result.unwrap_or_else(|| {
        (
            structural_tags_nogil(
                state.exists && state.is_file,
                &state.symlink,
                state.is_executable,
                pathext_upper.is_some(),
            ),
            None,
            None,
        )
    });
    let raw_stat = state.raw_stat.as_ref();
    let is_dir = raw_stat.is_some_and(RawStat::is_dir);
    let indicator = classification_indicator(
        is_dir,
        state.symlink.is_symlink(),
        state.is_executable,
        raw_stat,
    );
    let permissions_str = raw_stat.map(|st| format_filemode(st.mode));
    RawClassifiedFile {
        exists: state.exists,
        is_dir,
        symlink: state.symlink,
        is_executable: state.is_executable,
        size_bytes: input.accumulated_size.unwrap_or(state.size_bytes),
        accumulated_size: input.accumulated_size,
        tags,
        shebang,
        mime_type,
        permissions_str,
        uid: raw_stat.and_then(|st| st.uid),
        gid: raw_stat.and_then(|st| st.gid),
        inode: raw_stat.and_then(|st| st.ino),
        device: raw_stat.and_then(|st| st.dev),
        mtime: raw_stat.and_then(|st| st.mtime),
        ctime: raw_stat.and_then(|st| st.ctime),
        indicator,
    }
}

/// Classify a single `RawClassifyInput` across an ordered `ClassifierKind` priority chain.
#[must_use]
pub fn classify_chain_nogil(
    input: &RawClassifyInput,
    chain: &[ClassifierKind],
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
) -> RawClassifiedFile {
    classify_chain_nogil_with_hint(input, chain, registry, pathext_upper, false)
}

pub(crate) fn classify_chain_nogil_with_hint(
    input: &RawClassifyInput,
    chain: &[ClassifierKind],
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
    known_regular_file: bool,
) -> RawClassifiedFile {
    let (active_chain, header_limit, tree_magic_active) = select_chain_and_header_limit(chain);
    let try_fused_open =
        known_regular_file && first_stage_reads_header(active_chain, tree_magic_active);
    let mut state = ChainEntryState::from_input_with_fused_open(
        input,
        try_fused_open,
        header_limit,
        pathext_upper,
    );
    let ctx = build_eval_ctx(header_limit, tree_magic_active, registry, pathext_upper);
    let cached_py_mime = OnceCell::new();
    let matched_result =
        evaluate_stages_until_match(active_chain, input, &mut state, &cached_py_mime, &ctx);
    finalize_classified_outcome(input, state, matched_result, pathext_upper)
}

/// Classify a single `RawClassifyInput` with the default `identify` backend without the GIL.
#[must_use]
pub fn classify_one_nogil(
    input: &RawClassifyInput,
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
) -> RawClassifiedFile {
    classify_chain_nogil(input, &[ClassifierKind::Identify], registry, pathext_upper)
}

/// Classify a batch of candidate files across `chain` in a single GIL-free pass.
#[must_use]
pub fn classify_batch_nogil_with_chain(
    inputs: &[RawClassifyInput],
    chain: &[ClassifierKind],
    filter: Option<&FilterCriteria>,
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
) -> Vec<(usize, RawClassifiedFile)> {
    classify_batch_nogil_with_hints(inputs, None, chain, filter, registry, pathext_upper)
}

pub(crate) fn classify_batch_nogil_with_hints(
    inputs: &[RawClassifyInput],
    known_regular_hints: Option<&[bool]>,
    chain: &[ClassifierKind],
    filter: Option<&FilterCriteria>,
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
) -> Vec<(usize, RawClassifiedFile)> {
    let (active_chain, header_limit, tree_magic_active) = select_chain_and_header_limit(chain);
    let ctx = build_eval_ctx(header_limit, tree_magic_active, registry, pathext_upper);
    if is_magika_compiled()
        && inputs.len() > 1
        && let Some(magika_pos) = active_chain
            .iter()
            .position(|&k| k == ClassifierKind::Magika)
    {
        return classify_batch_at_magika_stage(inputs, active_chain, magika_pos, &ctx, filter);
    }

    let fused_stage_ok = first_stage_reads_header(active_chain, tree_magic_active);
    let mut results = Vec::with_capacity(inputs.len());
    for (idx, item) in inputs.iter().enumerate() {
        let try_fused_open = fused_stage_ok
            && known_regular_hints.is_some_and(|h| h.get(idx).copied().unwrap_or(false));
        let mut state = ChainEntryState::from_input_with_fused_open(
            item,
            try_fused_open,
            header_limit,
            pathext_upper,
        );
        let cached_py_mime = OnceCell::new();
        let matched_result =
            evaluate_stages_until_match(active_chain, item, &mut state, &cached_py_mime, &ctx);
        let classified = finalize_classified_outcome(item, state, matched_result, pathext_upper);
        if filter.is_some_and(|crit| {
            !crit.matches(
                &classified.tags,
                classified.shebang.as_deref(),
                classified.is_dir,
            )
        }) {
            continue;
        }
        results.push((idx, classified));
    }
    results
}

/// Classify a batch of candidate files in a single GIL-free pass with optional tag/shebang filtering.
#[must_use]
pub fn classify_batch_nogil(
    inputs: &[RawClassifyInput],
    filter: Option<&FilterCriteria>,
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
) -> Vec<(usize, RawClassifiedFile)> {
    classify_batch_nogil_with_chain(
        inputs,
        &[ClassifierKind::Identify],
        filter,
        registry,
        pathext_upper,
    )
}

#[cfg(test)]
#[path = "classifier_tests.rs"]
mod tests;
