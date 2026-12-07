//! Optional `mimetype-detector` bounded 3 KB header-tree magic backend (#812).
//!
//! Uses zero-dependency `mimetype-detector` (`MIT OR Apache-2.0`, zero `unsafe`) against the
//! already-read `O_NONBLOCK` + `fstat` header slice (`3072` bytes), extracting clean IANA
//! `type/subtype` strings, extensions, and parent MIME lineage tags without extra disk I/O.

use std::collections::BTreeSet;

use crate::classifier_helpers::{SymlinkState, structural_tags_nogil};

/// Return `true` when the `classifier-mimetype-detector` Cargo feature is compiled into this build.
#[must_use]
pub const fn is_mimetype_detector_compiled() -> bool {
    cfg!(feature = "classifier-mimetype-detector")
}

/// Return `"active"` when `classifier-mimetype-detector` is compiled in, else `"not_compiled"`.
#[must_use]
pub const fn mimetype_detector_status_code() -> &'static str {
    if is_mimetype_detector_compiled() {
        "active"
    } else {
        "not_compiled"
    }
}

#[cfg(not(feature = "classifier-mimetype-detector"))]
mod imp {
    pub(super) const fn classify_buffer(_buffer: &[u8]) -> Option<(String, String, Vec<String>)> {
        None
    }
}

#[cfg(feature = "classifier-mimetype-detector")]
mod imp {
    use std::collections::BTreeSet;

    use mimetype_detector::MimeType;

    fn normalize_mime_token(raw: &str) -> String {
        raw.split(';')
            .next()
            .unwrap_or("")
            .trim()
            .to_ascii_lowercase()
    }

    fn is_generic_catchall(mime: &str) -> bool {
        matches!(
            mime,
            "" | "application/octet-stream"
                | "text/plain"
                | "inode/x-empty"
                | "application/x-empty"
        )
    }

    fn collect_ancestors(start: &'static MimeType, leaf_mime: &str) -> Vec<String> {
        let mut seen = BTreeSet::new();
        std::iter::successors(start.parent(), |node| node.parent())
            .map(|node| normalize_mime_token(node.mime()))
            .filter(|norm| {
                !norm.is_empty()
                    && norm != "application/octet-stream"
                    && norm != leaf_mime
                    && seen.insert(norm.clone())
            })
            .collect()
    }

    pub(super) fn classify_buffer(buffer: &[u8]) -> Option<(String, String, Vec<String>)> {
        if buffer.is_empty() {
            return None;
        }
        let detected = mimetype_detector::detect(buffer);
        let mime = normalize_mime_token(detected.mime());
        if is_generic_catchall(&mime) {
            return None;
        }
        let ext = detected
            .extension()
            .trim()
            .trim_start_matches('.')
            .to_ascii_lowercase();
        let ancestors = collect_ancestors(detected, &mime);
        Some((mime, ext, ancestors))
    }
}

/// Classify up to `3072` header bytes via `mimetype-detector`, returning
/// `(mime_type, extension, ancestor_mimes)` (#812).
///
/// Strips `; charset=...` parameters, excludes generic `application/octet-stream` and
/// `text/plain` catch-alls, and collects parent MIME types from `MimeType::parent()`.
#[must_use]
pub fn classify_mimetype_detector_buffer(buffer: &[u8]) -> Option<(String, String, Vec<String>)> {
    imp::classify_buffer(buffer)
}

/// Build `(tags, shebang, mime_type)` for a matched `mimetype_detector` stage (#812).
#[must_use]
pub fn mimetype_detector_stage_outcome(
    mt: &str,
    ext: &str,
    ancestors: &[String],
    exists_and_file: bool,
    symlink: &SymlinkState,
    is_executable: bool,
    has_pathext: bool,
) -> (BTreeSet<String>, Option<String>, Option<String>) {
    let mut tags = structural_tags_nogil(exists_and_file, symlink, is_executable, has_pathext);
    let lowered = mt.trim().to_ascii_lowercase();
    let is_text_lineage = lowered.starts_with("text/")
        || ancestors
            .iter()
            .any(|parent_mime| parent_mime.trim().to_ascii_lowercase().starts_with("text/"));
    tags.insert(if is_text_lineage {
        "text".to_owned()
    } else {
        "binary".to_owned()
    });
    let clean_ext = ext.trim().trim_start_matches('.').to_ascii_lowercase();
    if !clean_ext.is_empty() {
        if let Some((_, tail)) = clean_ext.rsplit_once('.')
            && !tail.is_empty()
        {
            tags.insert(tail.to_owned());
        }
        tags.insert(clean_ext);
    }
    tags.insert(format!("mime:{lowered}"));
    tags.insert(lowered.split('/').next().unwrap_or(&lowered).to_owned());
    for ancestor in ancestors {
        let anc_low = ancestor.trim().to_ascii_lowercase();
        if !anc_low.is_empty() {
            tags.insert(format!("mime:{anc_low}"));
            tags.insert(anc_low.split('/').next().unwrap_or(&anc_low).to_owned());
        }
    }
    (tags, None, Some(lowered))
}

#[cfg(test)]
#[path = "mimetype_detector_backend_tests.rs"]
mod tests;
