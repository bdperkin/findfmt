//! Native npm `package.json` `files` allowlist matcher mirroring `_npm_files.py` (#111).

use std::collections::VecDeque;
use std::path::{Path, PathBuf};

use crate::dockerignore::{
    DockerignoreRule, clean_dockerignore_pattern, compile_cleaned_glob_rule,
};
use crate::glob_u32::path_to_u32_segments;
use crate::header::{MAX_IGNORE_FILE_BYTES, read_regular_file_bounded};
use crate::npm_json::extract_package_json_fields;
use crate::shebang::py_strip;

const MAX_BRACE_EXPANSIONS: usize = 64;

/// Compiled `package.json` `files` allowlist matcher bound to its package directory.
#[derive(Clone, Debug)]
pub struct PackageJsonFilesMatcher {
    root: PathBuf,
    rules: Vec<DockerignoreRule>,
    always_paths: Vec<Vec<u32>>,
    always_ancestors: Vec<Vec<u32>>,
}

fn eq_ascii_icase(seg: &[u32], target: &[u8]) -> bool {
    seg.len() == target.len()
        && seg
            .iter()
            .zip(target)
            .all(|(&cp, &b)| u8::try_from(cp).is_ok_and(|c| c.eq_ignore_ascii_case(&b)))
}

fn starts_with_ascii_icase(seg: &[u32], prefix: &[u8]) -> bool {
    seg.len() >= prefix.len() && eq_ascii_icase(&seg[..prefix.len()], prefix)
}

fn is_always_included_root_file(seg: &[u32]) -> bool {
    eq_ascii_icase(seg, b"package.json")
        || eq_ascii_icase(seg, b"readme")
        || starts_with_ascii_icase(seg, b"readme.")
        || eq_ascii_icase(seg, b"license")
        || eq_ascii_icase(seg, b"licence")
        || starts_with_ascii_icase(seg, b"license.")
        || starts_with_ascii_icase(seg, b"licence.")
}

fn collect_always_included_paths(raw_targets: &[String]) -> (Vec<Vec<u32>>, Vec<Vec<u32>>) {
    let mut paths: Vec<Vec<u32>> = Vec::new();
    let mut ancestors: Vec<Vec<u32>> = Vec::new();
    for raw in raw_targets {
        let Some(cleaned) = clean_dockerignore_pattern(py_strip(raw)) else {
            continue;
        };
        if cleaned == ".." || cleaned.starts_with("../") {
            continue;
        }
        let target_u32: Vec<u32> = cleaned.chars().map(u32::from).collect();
        if !paths.contains(&target_u32) {
            paths.push(target_u32);
        }
        let parts: Vec<&str> = cleaned.split('/').collect();
        let mut acc = String::new();
        for (idx, part) in parts.iter().enumerate() {
            if idx + 1 == parts.len() {
                break;
            }
            if idx > 0 {
                acc.push('/');
            }
            acc.push_str(part);
            let anc_u32: Vec<u32> = acc.chars().map(u32::from).collect();
            if !ancestors.contains(&anc_u32) {
                ancestors.push(anc_u32);
            }
        }
    }
    (paths, ancestors)
}

fn scan_brace_group(pattern: &str, open_idx: usize) -> Option<(usize, Vec<&str>)> {
    let bytes = pattern.as_bytes();
    let mut depth = 1_usize;
    let mut pos = open_idx + 1;
    let mut part_start = pos;
    let mut parts = Vec::new();
    while pos < bytes.len() && depth > 0 {
        match bytes[pos] {
            b'\\' => {
                pos += 2;
                continue;
            }
            b'{' => depth += 1,
            b'}' => {
                depth -= 1;
                if depth == 0 {
                    parts.push(&pattern[part_start..pos]);
                }
            }
            b',' if depth == 1 => {
                parts.push(&pattern[part_start..pos]);
                part_start = pos + 1;
            }
            _ => {}
        }
        pos += 1;
    }
    (depth == 0 && parts.len() > 1).then_some((pos, parts))
}

fn find_brace_group(pattern: &str) -> Option<(usize, usize, Vec<&str>)> {
    let bytes = pattern.as_bytes();
    let mut idx = 0_usize;
    while idx < bytes.len() {
        if bytes[idx] == b'\\' {
            idx += 2;
            continue;
        }
        if bytes[idx] == b'{'
            && let Some((end, parts)) = scan_brace_group(pattern, idx)
        {
            return Some((idx, end, parts));
        }
        idx += 1;
    }
    None
}

fn expand_braces(pattern: &str) -> Vec<String> {
    let mut queue = VecDeque::from([pattern.to_owned()]);
    let mut expanded = Vec::new();
    while let Some(current) = queue.pop_front() {
        let Some((start, end, parts)) = find_brace_group(&current) else {
            expanded.push(current);
            continue;
        };
        if expanded.len() + queue.len() + parts.len() > MAX_BRACE_EXPANSIONS {
            return vec![pattern.to_owned()];
        }
        let prefix = &current[..start];
        let suffix = &current[end..];
        for part in parts {
            queue.push_back(format!("{prefix}{part}{suffix}"));
        }
    }
    expanded
}

fn compile_files_entry(raw_entry: &str, out: &mut Vec<DockerignoreRule>) {
    let trimmed = py_strip(raw_entry);
    let (negated, body) = match trimmed.strip_prefix('!') {
        Some(rest) => (true, py_strip(rest)),
        None => (false, trimmed),
    };
    if body.is_empty() {
        return;
    }
    for variant in expand_braces(body) {
        let cleaned = clean_dockerignore_pattern(&variant).unwrap_or_else(|| "**".to_owned());
        if let Some(rule) = compile_cleaned_glob_rule(&cleaned, negated) {
            out.push(rule);
        }
    }
}

impl PackageJsonFilesMatcher {
    /// Parse a `package.json` UTF-8 document and compile its `files` allowlist if present.
    #[must_use]
    pub fn from_text(root: &Path, text: &str) -> Option<Self> {
        let (entries, raw_always) = extract_package_json_fields(text)?;
        let mut rules = Vec::with_capacity(entries.len());
        for entry in &entries {
            compile_files_entry(entry, &mut rules);
        }
        let (always_paths, always_ancestors) = collect_always_included_paths(&raw_always);
        Some(Self {
            root: root.to_path_buf(),
            rules,
            always_paths,
            always_ancestors,
        })
    }

    /// Load and compile `package.json` from disk, returning `None` if absent, invalid, or without `files`.
    #[must_use]
    pub fn from_spec_file(base_dir: &Path, spec_file: &Path) -> Option<Self> {
        let raw_bytes = read_regular_file_bounded(spec_file, MAX_IGNORE_FILE_BYTES)?;
        let raw_text = String::from_utf8(raw_bytes).ok()?;
        Self::from_text(base_dir, &raw_text)
    }

    /// Evaluate tri-state allowlist decision for pre-split PEP 383 segments.
    #[must_use]
    pub(crate) fn check_segments(&self, segs: &[Vec<u32>], is_dir: bool) -> Option<bool> {
        if segs.is_empty() {
            return None;
        }
        if segs.len() == 1 && !is_dir && is_always_included_root_file(&segs[0]) {
            return Some(false);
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

        if self.always_paths.contains(&full) || (is_dir && self.always_ancestors.contains(&full)) {
            return Some(false);
        }

        let mut included = false;
        let mut last_match_idx: Option<usize> = None;
        for (idx, rule) in self.rules.iter().enumerate() {
            if rule.matches_path_or_parent(&full, &prefix_ends) {
                included = !rule.negated;
                last_match_idx = Some(idx);
            }
        }
        if included {
            return Some(false);
        }
        if is_dir {
            let start = last_match_idx.map_or(0, |i| i + 1);
            for later_rule in &self.rules[start..] {
                if !later_rule.negated && later_rule.can_match_descendant(segs) {
                    return Some(false);
                }
            }
        }
        Some(true)
    }

    /// Evaluate tri-state allowlist decision when `candidate` resides beneath `self.root`.
    #[must_use]
    pub fn check_scoped(&self, candidate: &Path, is_dir: bool) -> Option<bool> {
        let stripped = candidate.strip_prefix(&self.root).ok()?;
        let (segs, _) = path_to_u32_segments(stripped, None);
        self.check_segments(&segs, is_dir)
    }
}

#[cfg(test)]
#[path = "npm_files_tests.rs"]
mod tests;
