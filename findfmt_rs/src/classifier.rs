//! GIL-free file classification engine mirroring `src/findfmt/classifier.py` (#583, #112, #810, #811).

use std::cell::OnceCell;
use std::collections::BTreeSet;
use std::path::{Path, PathBuf};

pub use crate::classifier_helpers::SymlinkState;
use crate::classifier_helpers::{
    ChainEntryState, augment_symlink_and_mime_tags, check_executable, extract_shebang_info,
    identify_tags_from_buffer, identify_tags_without_buffer, infer_stage_outcome,
    mime_stage_outcome, structural_tags_nogil,
};
use crate::header::{INFER_HEADER_BYTES, MAX_HEADER_BYTES, infer_magic_signature};
use crate::metadata::{RawStat, classification_indicator, format_filemode};
use crate::mime::guess_static_mime_type;
use crate::tags::{FilterCriteria, TagRegistry};
use crate::tree_magic::{
    TreeMagicStatus, classify_tree_magic_buffer, tree_magic_stage_outcome, tree_magic_status,
};

/// Built-in native classification backend variants (#112, #810, #811, #813).
#[derive(Clone, Copy, Debug, Default, Eq, PartialEq)]
pub enum ClassifierKind {
    /// Default `identify` + shebang + `mimetypes` enrichment backend.
    #[default]
    Identify,
    /// Rapid magic-number header signature backend via `infer` (#811).
    Infer,
    /// Optional subclass-aware `FreeDesktop` MIME hierarchy backend via `tree_magic_mini` (#813).
    TreeMagic,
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
            "tree_magic" | "tree-magic" | "tree_magic_mini" | "tree-magic-mini" => {
                Some(Self::TreeMagic)
            }
            "mimetypes" => Some(Self::Mimetypes),
            "mime_guess" | "mime-guess" => Some(Self::MimeGuess),
            _ => None,
        }
    }
}

/// Return `true` when `chain` requires Python `mimetypes._db` lookup (`identify` or `mimetypes`).
#[must_use]
pub fn chain_uses_python_mimetypes(chain: &[ClassifierKind]) -> bool {
    chain.is_empty()
        || (chain == [ClassifierKind::TreeMagic]
            && !matches!(tree_magic_status(), TreeMagicStatus::Active(_)))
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
    /// Basename of `path` (`path.name`) with `surrogateescape` preserved.
    pub filename: String,
    /// Whether symbolic links should be dereferenced during metadata and header inspection.
    pub follow_symlinks: bool,
    /// Optional pre-accumulated `--du` directory or file byte size.
    pub accumulated_size: Option<u64>,
    /// Pre-fetched `RawStat` on platforms where stat metadata comes from OS handle/Python.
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

fn run_infer_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    pathext_upper: Option<&[String]>,
) -> Option<(BTreeSet<String>, Option<String>, Option<String>)> {
    state.ensure_header(header_limit, input, pathext_upper);
    let (mt, ext) = state
        .header_bytes()
        .filter(|_| state.is_file)
        .and_then(infer_magic_signature)?;
    Some(infer_stage_outcome(
        mt,
        ext,
        state.exists && state.is_file,
        &state.symlink,
        state.is_executable,
        pathext_upper.is_some(),
    ))
}

fn run_tree_magic_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    pathext_upper: Option<&[String]>,
    tree_magic_active: bool,
) -> Option<(BTreeSet<String>, Option<String>, Option<String>)> {
    if !tree_magic_active {
        return None;
    }
    state.ensure_header(header_limit, input, pathext_upper);
    let (mt, ancestors) = state
        .header_bytes()
        .filter(|_| state.is_file)
        .and_then(classify_tree_magic_buffer)?;
    Some(tree_magic_stage_outcome(
        &mt,
        &ancestors,
        state.exists && state.is_file,
        &state.symlink,
        state.is_executable,
        pathext_upper.is_some(),
    ))
}

fn run_identify_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    resolved_mime: Option<&str>,
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
) -> (BTreeSet<String>, Option<String>, Option<String>) {
    let follow_target = state.follow_target(input);
    let is_symlink = state.symlink.is_symlink();
    state.ensure_header(header_limit, input, pathext_upper);
    let (shebang, parsed_shebang, shebang_tags) = match state.header_bytes() {
        Some(b) if state.is_file && follow_target => {
            extract_shebang_info(&b[..b.len().min(MAX_HEADER_BYTES)], registry)
        }
        _ => (None, Vec::new(), BTreeSet::new()),
    };

    state.is_executable = check_executable(
        &input.filename,
        state.exists && follow_target,
        shebang.as_deref(),
        state.raw_stat.as_ref(),
        pathext_upper,
    );

    let mut tags = if state.exists && (state.is_file || is_symlink) {
        if let Some(b) = state.header_bytes() {
            identify_tags_from_buffer(
                &input.filename,
                &b[..b.len().min(MAX_HEADER_BYTES)],
                state.is_executable,
                &parsed_shebang,
                registry,
            )
        } else {
            identify_tags_without_buffer(
                &input.path,
                &input.filename,
                state.exists,
                state.is_file || is_symlink,
                registry,
            )
        }
    } else {
        registry.tags_from_filename(&input.filename)
    };
    tags.extend(shebang_tags);

    augment_symlink_and_mime_tags(
        &mut tags,
        input,
        &state.symlink,
        state.is_executable,
        pathext_upper.is_some(),
        resolved_mime,
        registry,
    );
    (tags, shebang, resolved_mime.map(str::to_owned))
}

fn assemble_raw_classified(
    input: &RawClassifyInput,
    state: ChainEntryState,
    tags: BTreeSet<String>,
    shebang: Option<String>,
    mime_type: Option<String>,
) -> RawClassifiedFile {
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
    let mut state = ChainEntryState::from_input(input, pathext_upper);
    let tree_magic_active = matches!(tree_magic_status(), TreeMagicStatus::Active(_));
    let active_chain =
        if chain.is_empty() || (chain == [ClassifierKind::TreeMagic] && !tree_magic_active) {
            &[ClassifierKind::Identify][..]
        } else {
            chain
        };
    let header_limit = if active_chain.iter().any(|k| {
        matches!(k, ClassifierKind::Infer)
            || (tree_magic_active && matches!(k, ClassifierKind::TreeMagic))
    }) {
        INFER_HEADER_BYTES
    } else {
        MAX_HEADER_BYTES
    };

    let cached_py_mime: OnceCell<Option<String>> = OnceCell::new();
    let resolve_py_mime = || -> Option<&str> {
        cached_py_mime
            .get_or_init(|| match input.pre_guessed_mime {
                Some(ref pre) => pre.clone(),
                None => registry.guess_mime_type(&input.str_path),
            })
            .as_deref()
    };

    let mut matched_result: Option<(BTreeSet<String>, Option<String>, Option<String>)> = None;
    for &stage in active_chain {
        match stage {
            ClassifierKind::MimeGuess => {
                if let Some(mt) = guess_static_mime_type(&input.str_path) {
                    matched_result = Some(mime_stage_outcome(
                        mt,
                        state.exists && state.is_file,
                        &state.symlink,
                        state.is_executable,
                        pathext_upper.is_some(),
                    ));
                    break;
                }
            }
            ClassifierKind::Mimetypes => {
                if let Some(mt) = resolve_py_mime() {
                    matched_result = Some(mime_stage_outcome(
                        mt,
                        state.exists && state.is_file,
                        &state.symlink,
                        state.is_executable,
                        pathext_upper.is_some(),
                    ));
                    break;
                }
            }
            ClassifierKind::Infer => {
                if let Some(res) = run_infer_stage(input, &mut state, header_limit, pathext_upper) {
                    matched_result = Some(res);
                    break;
                }
            }
            ClassifierKind::TreeMagic => {
                if let Some(res) = run_tree_magic_stage(
                    input,
                    &mut state,
                    header_limit,
                    pathext_upper,
                    tree_magic_active,
                ) {
                    matched_result = Some(res);
                    break;
                }
            }
            ClassifierKind::Identify => {
                matched_result = Some(run_identify_stage(
                    input,
                    &mut state,
                    header_limit,
                    resolve_py_mime(),
                    registry,
                    pathext_upper,
                ));
                break;
            }
        }
    }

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

    assemble_raw_classified(input, state, tags, shebang, mime_type)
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
    let mut results = Vec::with_capacity(inputs.len());
    for (idx, item) in inputs.iter().enumerate() {
        let classified = classify_chain_nogil(item, chain, registry, pathext_upper);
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
