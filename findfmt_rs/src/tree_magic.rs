//! Optional `tree_magic_mini` subclass-aware MIME hierarchy backend (#813).
//!
//! Gated behind the non-default `classifier-tree-magic` Cargo feature so default MIT wheels
//! never bundle the GPL-licensed `tree_magic_db` database crate. At runtime, loads the host's
//! `FreeDesktop` `shared-mime-info` database (`TREE_MAGIC_DIR` or XDG data directories) and
//! degrades cleanly when no valid host database is present.

use std::collections::BTreeSet;
use std::path::PathBuf;

use crate::classifier_helpers::{SymlinkState, structural_tags_nogil};

/// Maximum header bytes inspected by `tree_magic` (`INFER_HEADER_BYTES` parity, #813).
pub const TREE_MAGIC_HEADER_BYTES: usize = 8192;

/// Runtime availability state of the optional `tree_magic` backend (#813).
#[derive(Clone, Debug, Eq, PartialEq)]
pub enum TreeMagicStatus {
    /// Compiled in and backed by a valid `FreeDesktop` `magic` file at the given path.
    Active(PathBuf),
    /// Compiled in, but no valid `FreeDesktop` `shared-mime-info` database was found on the host.
    MissingHostDb,
    /// Not compiled into `findfmt._rust_ext` (Cargo feature `classifier-tree-magic` disabled).
    NotCompiled,
}

impl TreeMagicStatus {
    /// Convert status into `(code, optional_magic_path)` for Python gateway & diagnostics.
    #[must_use]
    pub fn as_code_and_path(&self) -> (&'static str, Option<String>) {
        match self {
            Self::Active(path) => ("active", Some(path.to_string_lossy().into_owned())),
            Self::MissingHostDb => ("missing_db", None),
            Self::NotCompiled => ("not_compiled", None),
        }
    }
}

/// Return `true` when `findfmt_rs` was compiled with the `classifier-tree-magic` Cargo feature.
#[must_use]
pub const fn is_tree_magic_compiled() -> bool {
    cfg!(feature = "classifier-tree-magic")
}

/// Inspect the current runtime availability of the `tree_magic` backend.
#[must_use]
pub fn tree_magic_status() -> TreeMagicStatus {
    #[cfg(feature = "classifier-tree-magic")]
    {
        imp::status()
    }
    #[cfg(not(feature = "classifier-tree-magic"))]
    {
        TreeMagicStatus::NotCompiled
    }
}

/// Classify `buffer` via `tree_magic_mini`, returning `(mime_type, ancestor_mimes)` (#813).
///
/// Returns `None` when the `classifier-tree-magic` feature is disabled, no valid host
/// `FreeDesktop` `shared-mime-info` database is available, `buffer` is empty, or detection
/// resolves only to a generic base fallback (`text/plain`, `application/octet-stream`,
/// `all/all`, or `all/allfiles`).
#[must_use]
pub fn classify_tree_magic_buffer(buffer: &[u8]) -> Option<(String, Vec<String>)> {
    #[cfg(feature = "classifier-tree-magic")]
    {
        imp::classify_buffer(buffer)
    }
    #[cfg(not(feature = "classifier-tree-magic"))]
    {
        let _ = buffer;
        None
    }
}

/// Assemble `(tags, shebang, mime_type)` for a `tree_magic` match and its MIME ancestors (#813).
#[must_use]
pub(crate) fn tree_magic_stage_outcome(
    mt: &str,
    ancestors: &[String],
    exists_and_file: bool,
    symlink: &SymlinkState,
    is_executable: bool,
    has_pathext: bool,
) -> (BTreeSet<String>, Option<String>, Option<String>) {
    let mut tags = structural_tags_nogil(exists_and_file, symlink, is_executable, has_pathext);
    let lowered = mt.trim().to_ascii_lowercase();
    let has_text_lineage = lowered.starts_with("text/")
        || ancestors
            .iter()
            .any(|ancestor| ancestor.trim().to_ascii_lowercase().starts_with("text/"));
    tags.insert(if has_text_lineage {
        "text".to_owned()
    } else {
        "binary".to_owned()
    });
    tags.insert(format!("mime:{lowered}"));
    tags.insert(lowered.split('/').next().unwrap_or(&lowered).to_owned());
    for ancestor in ancestors {
        let parent_low = ancestor.trim().to_ascii_lowercase();
        if !parent_low.is_empty() {
            tags.insert(format!("mime:{parent_low}"));
            tags.insert(
                parent_low
                    .split('/')
                    .next()
                    .unwrap_or(&parent_low)
                    .to_owned(),
            );
        }
    }
    (tags, None, Some(mt.to_owned()))
}

#[cfg(feature = "classifier-tree-magic")]
pub(crate) mod imp {
    use std::env;
    use std::sync::{Arc, OnceLock};

    use super::TreeMagicStatus;
    pub(crate) use crate::tree_magic_db::{
        MimeHierarchyDb, load_hierarchy_from_dirs, resolve_mime_dirs_from_vars,
    };
    #[cfg(test)]
    pub(crate) use crate::tree_magic_db::{parse_magic_rule_count, parse_two_column_lines};

    pub(crate) fn is_generic_fallback_mime(mime: &str) -> bool {
        matches!(
            mime,
            "application/octet-stream" | "text/plain" | "all/all" | "all/allfiles"
        )
    }

    pub(crate) fn classify_with_db(
        buffer: &[u8],
        db: &MimeHierarchyDb,
        detector: fn(&[u8]) -> &'static str,
    ) -> Option<(String, Vec<String>)> {
        if buffer.is_empty() {
            return None;
        }
        let detected = db.canonical_mime(detector(buffer)).to_owned();
        if is_generic_fallback_mime(&detected) {
            return None;
        }
        let ancestors = db.ancestors_of(&detected);
        Some((detected, ancestors))
    }

    fn active_hierarchy_db() -> Option<Arc<MimeHierarchyDb>> {
        static DB_STATE: OnceLock<Option<Arc<MimeHierarchyDb>>> = OnceLock::new();

        DB_STATE
            .get_or_init(|| {
                let dirs = resolve_mime_dirs_from_vars(
                    env::var_os("TREE_MAGIC_DIR").as_deref(),
                    env::var_os("XDG_DATA_DIRS").as_deref(),
                    env::var_os("XDG_DATA_HOME").as_deref(),
                    env::var_os("HOME").as_deref(),
                );
                load_hierarchy_from_dirs(&dirs).map(Arc::new)
            })
            .clone()
    }

    pub(super) fn status() -> TreeMagicStatus {
        match active_hierarchy_db() {
            Some(db) => TreeMagicStatus::Active(db.first_magic_path.clone()),
            None => TreeMagicStatus::MissingHostDb,
        }
    }

    pub(super) fn classify_buffer(buffer: &[u8]) -> Option<(String, Vec<String>)> {
        let db = active_hierarchy_db()?;
        classify_with_db(buffer, &db, tree_magic_mini::from_u8)
    }
}

#[cfg(test)]
#[path = "tree_magic_tests.rs"]
mod tests;
