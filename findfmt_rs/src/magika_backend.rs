//! Optional `magika` AI-powered text/code content backend (#814, `classifier-magika` feature).

use std::collections::BTreeSet;
use std::fs::Metadata;
use std::path::Path;

use crate::classifier_helpers::{SymlinkState, structural_tags_nogil};

/// FFI tuple `(mime_type, label, extensions, is_text)` returned across the `PyO3` boundary (#814).
pub type MagikaPyTuple = (String, String, Vec<String>, bool);

/// Specific content-type prediction produced by `magika` (#814).
#[derive(Clone, Debug, Eq, PartialEq)]
pub struct MagikaMatch {
    /// Canonical MIME type string (`type/subtype`), e.g. `"text/x-python"`.
    pub mime_type: String,
    /// Magika content-type label, e.g. `"python"`, `"yaml"`, `"markdown"`, `"shell"`, `"json"`.
    pub label: String,
    /// Associated lowercase file extensions without leading dots (e.g. `["yaml", "yml"]`).
    pub extensions: Vec<String>,
    /// Whether Magika classifies the detected content type as textual (`true`) or binary (`false`).
    pub is_text: bool,
}

impl MagikaMatch {
    /// Convert into `(mime_type, label, extensions, is_text)` for `PyO3` FFI boundary transport.
    #[must_use]
    pub fn into_tuple(self) -> MagikaPyTuple {
        (self.mime_type, self.label, self.extensions, self.is_text)
    }
}

/// Outcome of scanning a filesystem path via `magika` with `O_NONBLOCK` + `fstat` safety (#814).
#[derive(Debug)]
pub enum MagikaPathScan {
    /// Target path opened as a non-regular entry (directory, FIFO, socket, or device).
    NonRegular(Metadata),
    /// Regular file matched a specific Magika content type.
    Matched(MagikaMatch),
    /// Missing/unreadable path or generic catch-all (`txt`, `unknown`, `empty`, `undefined`, `unsupported`, `directory`, `symlink`, or generic MIME).
    Unmatched,
}

/// Return `true` when the `classifier-magika` Cargo feature is compiled into this build.
#[must_use]
pub const fn is_magika_compiled() -> bool {
    cfg!(feature = "classifier-magika")
}

/// Return `"active"` when `classifier-magika` is compiled in, else `"not_compiled"`.
#[must_use]
pub const fn magika_status_code() -> &'static str {
    if is_magika_compiled() {
        "active"
    } else {
        "not_compiled"
    }
}

/// Return `true` when `(label, mime_type)` is a generic or low-confidence Magika catch-all (#814).
#[must_use]
pub fn is_generic_magika_output(label: &str, mime_type: &str) -> bool {
    let lbl = label.trim().to_ascii_lowercase();
    let mt = mime_type.trim().to_ascii_lowercase();
    matches!(
        lbl.as_str(),
        "" | "txt" | "unknown" | "empty" | "undefined" | "unsupported" | "directory" | "symlink"
    ) || matches!(
        mt.as_str(),
        "" | "text/plain"
            | "application/octet-stream"
            | "inode/x-empty"
            | "inode/directory"
            | "inode/symlink"
    )
}

/// Normalize `(label, mime_type, extensions, is_text)` into a specific [`MagikaMatch`], or `None`
/// when generic/low-confidence.
#[must_use]
pub fn build_magika_match(
    label: &str,
    mime_type: &str,
    extensions: &[&str],
    is_text: bool,
) -> Option<MagikaMatch> {
    if is_generic_magika_output(label, mime_type) {
        return None;
    }
    Some(MagikaMatch {
        mime_type: mime_type.trim().to_owned(),
        label: label.trim().to_ascii_lowercase(),
        extensions: extensions
            .iter()
            .map(|ext| ext.trim().trim_start_matches('.').to_ascii_lowercase())
            .filter(|ext| !ext.is_empty())
            .collect(),
        is_text,
    })
}

/// Assemble `(tags, shebang, mime_type)` for a specific [`MagikaMatch`] (#814).
#[must_use]
pub(crate) fn magika_stage_outcome(
    matched: &MagikaMatch,
    exists_and_file: bool,
    symlink: &SymlinkState,
    is_executable: bool,
    has_pathext: bool,
) -> (BTreeSet<String>, Option<String>, Option<String>) {
    let mut tags = structural_tags_nogil(exists_and_file, symlink, is_executable, has_pathext);
    let lowered_mime = matched.mime_type.trim().to_ascii_lowercase();
    let is_textual = matched.is_text || lowered_mime.starts_with("text/");
    tags.insert(if is_textual { "text" } else { "binary" }.to_owned());
    let lowered_label = matched.label.trim().to_ascii_lowercase();
    if !lowered_label.is_empty() {
        tags.insert(lowered_label);
    }
    for ext in &matched.extensions {
        let cleaned = ext.trim().trim_start_matches('.').to_ascii_lowercase();
        if !cleaned.is_empty() {
            tags.insert(cleaned);
        }
    }
    tags.insert(format!("mime:{lowered_mime}"));
    tags.insert(
        lowered_mime
            .split('/')
            .next()
            .unwrap_or(&lowered_mime)
            .to_owned(),
    );
    (tags, None, Some(matched.mime_type.clone()))
}

#[cfg(not(feature = "classifier-magika"))]
mod imp {
    use std::path::Path;

    use super::{MagikaMatch, MagikaPathScan};

    pub(super) const fn classify_buffer(_buffer: &[u8]) -> Option<MagikaMatch> {
        None
    }

    pub(super) fn scan_paths_batch(paths: &[(&Path, bool)]) -> Vec<MagikaPathScan> {
        paths.iter().map(|_| MagikaPathScan::Unmatched).collect()
    }
}

#[cfg(feature = "classifier-magika")]
mod imp {
    use std::path::Path;
    use std::sync::{Mutex, OnceLock};

    use super::{MagikaMatch, MagikaPathScan, build_magika_match};
    use crate::header::open_regular_nonblocking_opt;

    struct MagikaEngine {
        runtime: magika::Runtime,
        sessions: Mutex<Vec<magika::Session>>,
    }

    fn shared_engine() -> Option<&'static MagikaEngine> {
        static ENGINE: OnceLock<Option<MagikaEngine>> = OnceLock::new();
        ENGINE
            .get_or_init(|| {
                magika::Runtime::builder()
                    .with_backend(magika::Backend::Cpu)
                    .build()
                    .ok()
                    .map(|runtime| MagikaEngine {
                        runtime,
                        sessions: Mutex::new(Vec::new()),
                    })
            })
            .as_ref()
    }

    pub(super) fn with_pooled_session<T>(
        f: impl FnOnce(&mut magika::Session) -> Option<T>,
    ) -> Option<T> {
        let engine = shared_engine()?;
        let popped = engine
            .sessions
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .pop();
        let mut session = match popped {
            Some(existing) => existing,
            None => engine.runtime.session().ok()?,
        };
        let out = f(&mut session);
        engine
            .sessions
            .lock()
            .unwrap_or_else(std::sync::PoisonError::into_inner)
            .push(session);
        out
    }

    fn map_regular_type(reg: &magika::RegularFileType) -> Option<MagikaMatch> {
        let info = reg.info();
        build_magika_match(info.label, info.mime_type, info.extensions, info.is_text)
    }

    fn scan_from_regular(reg: &magika::RegularFileType) -> MagikaPathScan {
        map_regular_type(reg).map_or(MagikaPathScan::Unmatched, MagikaPathScan::Matched)
    }

    fn extract_file_features(
        file: std::fs::File,
        session: &magika::Session,
    ) -> Option<magika::FeaturesOr<magika::RegularFileType>> {
        let inp = magika::Input::from_file(file).ok()?;
        magika::FeaturesOr::<magika::RegularFileType>::extract_content(inp, session.options()).ok()
    }

    pub(super) fn record_extracted_file(
        idx: usize,
        file: std::fs::File,
        session: &magika::Session,
        results: &mut [MagikaPathScan],
        pending_indices: &mut Vec<usize>,
        pending_features: &mut Vec<magika::Features>,
    ) {
        if let Some(feat_or) = extract_file_features(file, session) {
            match feat_or {
                magika::FeaturesOr::Ruled(reg) => results[idx] = scan_from_regular(&reg),
                magika::FeaturesOr::Features(feat) => {
                    pending_indices.push(idx);
                    pending_features.push(feat);
                }
            }
        }
    }

    pub(super) fn classify_buffer(buffer: &[u8]) -> Option<MagikaMatch> {
        if buffer.is_empty() {
            return None;
        }
        with_pooled_session(|session| {
            session
                .identify_content(buffer)
                .ok()
                .as_ref()
                .and_then(map_regular_type)
        })
    }

    pub(super) fn scan_paths_batch(paths: &[(&Path, bool)]) -> Vec<MagikaPathScan> {
        if paths.is_empty() {
            return Vec::new();
        }
        let mut results: Vec<MagikaPathScan> =
            paths.iter().map(|_| MagikaPathScan::Unmatched).collect();
        let _ = with_pooled_session(|session| {
            let mut pending_indices: Vec<usize> = Vec::new();
            let mut pending_features: Vec<magika::Features> = Vec::new();

            for (idx, &(path, follow_symlinks)) in paths.iter().enumerate() {
                let Some((maybe_file, meta)) = open_regular_nonblocking_opt(path, follow_symlinks)
                else {
                    continue;
                };
                let Some(file) = maybe_file else {
                    results[idx] = MagikaPathScan::NonRegular(meta);
                    continue;
                };
                record_extracted_file(
                    idx,
                    file,
                    session,
                    &mut results,
                    &mut pending_indices,
                    &mut pending_features,
                );
            }

            if !pending_features.is_empty()
                && let Ok(predicted) = session.identify_features_batch(&pending_features)
            {
                for (slot_idx, reg) in pending_indices.into_iter().zip(predicted) {
                    results[slot_idx] = scan_from_regular(&reg);
                }
            }
            Some(())
        });
        results
    }
}

/// Classify an in-memory byte slice via `magika`, returning [`MagikaMatch`] (#814).
#[must_use]
pub fn classify_magika_buffer(buffer: &[u8]) -> Option<MagikaMatch> {
    imp::classify_buffer(buffer)
}

/// Scan a slice of filesystem paths via `magika` in a single batched inference pass (#814).
#[must_use]
pub fn scan_magika_paths_batch(paths: &[&Path]) -> Vec<MagikaPathScan> {
    let pairs: Vec<(&Path, bool)> = paths.iter().map(|&p| (p, true)).collect();
    imp::scan_paths_batch(&pairs)
}

/// Scan `(path, follow_symlinks)` pairs via `magika` honoring per-entry `O_NOFOLLOW` (#925).
#[must_use]
pub(crate) fn scan_magika_paths_batch_opt(paths: &[(&Path, bool)]) -> Vec<MagikaPathScan> {
    imp::scan_paths_batch(paths)
}

/// Scan a single path via `magika` (following symlinks) with `O_NONBLOCK` + `fstat` reporting.
#[must_use]
pub fn scan_magika_path(path: &Path) -> MagikaPathScan {
    scan_magika_path_opt(path, true)
}

/// Scan a single path via `magika` honoring `follow_symlinks` (`O_NOFOLLOW` on Unix when `false`).
pub(crate) fn scan_magika_path_opt(path: &Path, follow_symlinks: bool) -> MagikaPathScan {
    imp::scan_paths_batch(&[(path, follow_symlinks)])
        .into_iter()
        .next()
        .unwrap_or(MagikaPathScan::Unmatched)
}

/// Classify a single path via `magika` (following symlinks), returning [`MagikaMatch`] on match.
#[must_use]
pub fn classify_magika_path(path: &Path) -> Option<MagikaMatch> {
    match scan_magika_path(path) {
        MagikaPathScan::Matched(matched) => Some(matched),
        MagikaPathScan::NonRegular(_) | MagikaPathScan::Unmatched => None,
    }
}

/// Classify a batch of paths via `magika` (following symlinks), returning optional `(mime, label, exts, is_text)` tuples.
#[must_use]
pub fn classify_magika_paths_batch(paths: &[&Path]) -> Vec<Option<MagikaPyTuple>> {
    scan_magika_paths_batch(paths)
        .into_iter()
        .map(|scan| match scan {
            MagikaPathScan::Matched(m) => Some(m.into_tuple()),
            MagikaPathScan::NonRegular(_) | MagikaPathScan::Unmatched => None,
        })
        .collect()
}

#[cfg(test)]
#[path = "magika_backend_tests.rs"]
mod tests;
