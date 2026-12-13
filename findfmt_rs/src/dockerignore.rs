//! Root-only `.dockerignore` parser and `moby/patternmatcher` evaluator (`#446`, `#843`).

use std::path::{Path, PathBuf};

use crate::dockerignore_nfa::{
    DocInst, SegmentDescendant, build_segment_descendant, compile_full_nfa, eval_nfa,
};
use crate::gitignore::split_universal_lines;
use crate::glob_u32::path_to_u32_segments;
use crate::header::{MAX_IGNORE_FILE_BYTES, read_regular_file_bounded};
use crate::shebang::py_strip;

#[derive(Clone, Debug)]
pub(crate) struct DockerignoreRule {
    pub(crate) negated: bool,
    nfa: Vec<DocInst>,
    segment_matchers: Vec<SegmentDescendant>,
}

/// Root-only `.dockerignore` matcher implementing Docker's `moby/patternmatcher` semantics.
#[derive(Clone, Debug)]
pub struct DockerignoreMatcher {
    root: PathBuf,
    rules: Vec<DockerignoreRule>,
}

pub(crate) fn clean_dockerignore_pattern(raw_pattern: &str) -> Option<String> {
    let is_abs = raw_pattern.starts_with('/');
    let mut stack: Vec<&str> = Vec::new();
    for comp in raw_pattern.split('/') {
        match comp {
            "" | "." => {}
            ".." => {
                if let Some(&top) = stack.last()
                    && top != ".."
                {
                    stack.pop();
                } else if !is_abs {
                    stack.push("..");
                }
            }
            other => stack.push(other),
        }
    }
    (!stack.is_empty()).then(|| stack.join("/"))
}

fn parse_dockerignore_line(raw_line: &str) -> Option<(bool, String)> {
    let stripped_eol = raw_line.trim_end_matches(['\r', '\n']);
    if stripped_eol.starts_with('#') {
        return None;
    }
    let trimmed = py_strip(stripped_eol);
    let (negated, body) = match trimmed.strip_prefix('!') {
        Some(rest) => (true, py_strip(rest)),
        None => (false, trimmed),
    };
    Some((negated, clean_dockerignore_pattern(body)?))
}

pub(crate) fn compile_cleaned_glob_rule(cleaned: &str, negated: bool) -> Option<DockerignoreRule> {
    let mut segments: Vec<&str> = Vec::new();
    for seg in cleaned.split('/') {
        if seg == "**" && segments.last() == Some(&"**") {
            continue;
        }
        segments.push(seg);
    }

    let mut segment_matchers = Vec::with_capacity(segments.len());
    for &seg in &segments {
        segment_matchers.push(build_segment_descendant(seg)?);
    }
    let nfa = compile_full_nfa(&segments);
    Some(DockerignoreRule {
        negated,
        nfa,
        segment_matchers,
    })
}

fn compile_dockerignore_rule(raw_line: &str) -> Option<DockerignoreRule> {
    let (negated, cleaned) = parse_dockerignore_line(raw_line)?;
    compile_cleaned_glob_rule(&cleaned, negated)
}

impl DockerignoreRule {
    pub(crate) fn matches_path_or_parent(&self, full: &[u32], prefix_ends: &[usize]) -> bool {
        prefix_ends
            .iter()
            .any(|&end| eval_nfa(&self.nfa, &full[..end], false))
    }

    pub(crate) fn can_match_descendant(&self, dir_parts: &[Vec<u32>]) -> bool {
        for (part, matcher) in dir_parts.iter().zip(&self.segment_matchers) {
            match matcher {
                SegmentDescendant::Exact(prog) => {
                    if !eval_nfa(prog, part, false) {
                        return false;
                    }
                }
                SegmentDescendant::PrefixCrossSlash(prog) => {
                    return eval_nfa(prog, part, true);
                }
                SegmentDescendant::AnyCrossSlash => return true,
            }
        }
        self.segment_matchers.len() > dir_parts.len()
    }
}

impl DockerignoreMatcher {
    /// Compile `.dockerignore` rules from UTF-8 text bound to `root`.
    #[must_use]
    pub fn from_text(root: &Path, text: &str) -> Option<Self> {
        let mut rules = Vec::new();
        for (idx, raw_line) in split_universal_lines(text).into_iter().enumerate() {
            let line = if idx == 0 {
                raw_line.strip_prefix('\u{feff}').unwrap_or(raw_line)
            } else {
                raw_line
            };
            if let Some(rule) = compile_dockerignore_rule(line) {
                rules.push(rule);
            }
        }
        (!rules.is_empty()).then(|| Self {
            root: root.to_path_buf(),
            rules,
        })
    }

    /// Compile `.dockerignore` rules from raw bytes (`errors="replace"` UTF-8 parity).
    #[must_use]
    pub fn from_bytes_lossy(root: &Path, raw_bytes: &[u8]) -> Option<Self> {
        let decoded = String::from_utf8_lossy(raw_bytes);
        Self::from_text(root, &decoded)
    }

    /// Load and compile a `.dockerignore` file from disk, returning `None` if absent or empty.
    #[must_use]
    pub fn from_spec_file(base_dir: &Path, spec_file: &Path) -> Option<Self> {
        let raw_bytes = read_regular_file_bounded(spec_file, MAX_IGNORE_FILE_BYTES)?;
        Self::from_bytes_lossy(base_dir, &raw_bytes)
    }

    /// Evaluate tri-state `.dockerignore` decision for pre-split PEP 383 segments.
    #[must_use]
    pub(crate) fn check_segments(&self, segs: &[Vec<u32>], is_dir: bool) -> Option<bool> {
        if segs.is_empty() {
            return None;
        }
        let total_len: usize = segs.iter().map(Vec::len).sum::<usize>() + segs.len() - 1;
        let mut full = Vec::with_capacity(total_len);
        let mut prefix_ends = Vec::with_capacity(segs.len());
        for (idx, seg) in segs.iter().enumerate() {
            if idx > 0 {
                full.push(u32::from('/'));
            }
            full.extend_from_slice(seg);
            prefix_ends.push(full.len());
        }

        let mut decision: Option<bool> = None;
        let mut last_match_idx = 0_usize;
        for (idx, rule) in self.rules.iter().enumerate() {
            if rule.matches_path_or_parent(&full, &prefix_ends) {
                decision = Some(!rule.negated);
                last_match_idx = idx;
            }
        }
        if decision == Some(true) && is_dir {
            for later_rule in &self.rules[last_match_idx + 1..] {
                if later_rule.negated && later_rule.can_match_descendant(segs) {
                    return Some(false);
                }
            }
        }
        decision
    }

    /// Evaluate tri-state `.dockerignore` decision when `candidate` resides beneath `self.root`.
    #[must_use]
    pub fn check_scoped(&self, candidate: &Path, is_dir: bool) -> Option<bool> {
        let stripped = candidate.strip_prefix(&self.root).ok()?;
        let (segs, _) = path_to_u32_segments(stripped, None);
        self.check_segments(&segs, is_dir)
    }
}

#[cfg(test)]
#[path = "dockerignore_tests.rs"]
mod tests;
