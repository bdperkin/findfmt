//! Gitignore line normalization (`#354`), linear-time `GlobSpecU32` matching, and standalone `globset` helper (#582, #585).

use std::path::{Path, PathBuf};

use globset::{GlobBuilder, GlobMatcher};

use crate::glob_u32::GlobSpecU32;
use crate::header::{MAX_IGNORE_FILE_BYTES, read_regular_file_bounded};
use crate::shebang::py_strip;

/// Trim a `.gitignore` pattern line preserving significant leading and `\ `-escaped trailing spaces.
///
/// Mirrors `src/findfmt/traversal/_ignore_loader.py:_trim_gitignore_line` (#354):
/// - Strips trailing `\r` and `\n`.
/// - Strips unescaped trailing ASCII spaces (`' '`), stopping when an odd number of backslashes
///   immediately precedes the trailing space.
/// - Preserves leading spaces verbatim.
#[must_use]
pub fn trim_gitignore_line(raw_line: &str) -> &str {
    let mut line = raw_line.trim_end_matches(['\r', '\n']);
    while line.ends_with(' ') {
        let bytes = line.as_bytes();
        let mut num_slashes = 0_usize;
        let mut cursor = bytes.len().saturating_sub(1);
        while cursor > 0 {
            cursor -= 1;
            if bytes.get(cursor) == Some(&b'\\') {
                num_slashes += 1;
            } else {
                break;
            }
        }
        if num_slashes % 2 == 1 {
            break;
        }
        line = line.get(..line.len() - 1).unwrap_or("");
    }
    line
}

/// Return `true` when `trimmed_line` represents an active gitignore rule (non-blank and non-comment).
///
/// Mirrors `if line.strip() and not line.startswith("#"):` in `src/findfmt/traversal/_ignore_loader.py`.
#[must_use]
pub fn is_active_gitignore_line(trimmed_line: &str) -> bool {
    !py_strip(trimmed_line).is_empty() && !trimmed_line.starts_with('#')
}

/// Split raw text across universal newlines (`\r\n`, `\n`, and standalone `\r`).
pub(crate) fn split_universal_lines(content: &str) -> Vec<&str> {
    let bytes = content.as_bytes();
    let mut out = Vec::new();
    let mut start = 0_usize;
    let mut i = 0_usize;
    while i < bytes.len() {
        match bytes[i] {
            b'\r' => {
                out.push(&content[start..i]);
                if bytes.get(i + 1) == Some(&b'\n') {
                    i += 2;
                } else {
                    i += 1;
                }
                start = i;
            }
            b'\n' => {
                out.push(&content[start..i]);
                i += 1;
                start = i;
            }
            _ => i += 1,
        }
    }
    out.push(&content[start..]);
    out
}

/// Compiled `.gitignore` specification bound to a directory root (`pathspec` `"gitignore"` parity).
#[derive(Clone, Debug)]
pub struct GitignoreMatcher {
    root: PathBuf,
    spec: GlobSpecU32,
}

impl GitignoreMatcher {
    /// Parse and compile `.gitignore` text, returning `(matcher, invalid_line_count)` without panicking.
    #[must_use]
    pub fn from_text(root: &Path, content: &str) -> (Self, usize) {
        Self::compile_internal(root, content).0
    }

    fn compile_internal(root: &Path, content: &str) -> ((Self, usize), usize) {
        let mut active: Vec<&str> = Vec::new();
        for raw_line in split_universal_lines(content) {
            let trimmed = trim_gitignore_line(raw_line);
            if is_active_gitignore_line(trimmed) {
                active.push(trimmed);
            }
        }
        let active_lines = active.len();
        let (spec, errors) = GlobSpecU32::from_lines_lenient(active, false);
        (
            (
                Self {
                    root: root.to_path_buf(),
                    spec,
                },
                errors,
            ),
            active_lines,
        )
    }

    /// Parse raw `.gitignore` bytes using UTF-8 replacement (`errors="replace"` parity).
    #[must_use]
    pub fn from_bytes_lossy(root: &Path, raw_bytes: &[u8]) -> (Self, usize) {
        let decoded = String::from_utf8_lossy(raw_bytes);
        Self::from_text(root, &decoded)
    }

    /// Load a specification file strictly mirroring `src/findfmt/traversal/_ignore_loader.py:load_spec_file`.
    #[must_use]
    pub fn from_spec_file(base_dir: &Path, spec_file: &Path) -> Option<Self> {
        let raw_bytes = read_regular_file_bounded(spec_file, MAX_IGNORE_FILE_BYTES)?;
        let decoded = String::from_utf8_lossy(&raw_bytes);
        let ((matcher, errors), active_lines) = Self::compile_internal(base_dir, &decoded);
        if active_lines == 0 || errors > 0 {
            None
        } else {
            Some(matcher)
        }
    }

    /// Return the directory root this matcher is bound to.
    #[must_use]
    pub fn root(&self) -> &Path {
        &self.root
    }

    /// Evaluate tri-state ignore decision when `candidate` resides strictly beneath `self.root`.
    #[must_use]
    pub fn check_scoped(&self, candidate: &Path, is_dir: bool) -> Option<bool> {
        let stripped = candidate.strip_prefix(&self.root).ok()?;
        self.spec.check_normalized_rel(stripped, is_dir)
    }

    /// Evaluate whether `candidate` (or any parent directory under `root`) is ignored.
    #[must_use]
    pub fn is_ignored(&self, candidate: &Path, is_dir: bool) -> bool {
        let stripped = candidate.strip_prefix(&self.root).unwrap_or(candidate);
        self.spec
            .check_normalized_rel_with_ancestors(stripped, is_dir)
    }
}

/// Compile a standalone glob pattern via `globset` (used by fuzzing and property tests; `-P`/`-I` uses `GlobSpecU32`).
///
/// # Errors
///
/// Returns [`globset::Error`] if `pattern` contains malformed glob syntax.
pub fn compile_glob_matcher(
    pattern: &str,
    case_insensitive: bool,
) -> Result<GlobMatcher, globset::Error> {
    GlobBuilder::new(pattern)
        .case_insensitive(case_insensitive)
        .literal_separator(false)
        .build()
        .map(|g| g.compile_matcher())
}

#[cfg(test)]
#[path = "gitignore_tests.rs"]
mod tests;
