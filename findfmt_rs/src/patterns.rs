//! Glob pattern matching (`-P`, `-I`, `--ignore-case`, `--match-dirs`) and early tag skipping (#582).

use std::path::Path;

use crate::glob_u32::GlobSpecU32;
use crate::shebang::py_strip;
use crate::tags::{FilterCriteria, TagRegistry};

const GENERIC_TAGS: [&str; 7] = [
    "binary",
    "directory",
    "executable",
    "file",
    "non-executable",
    "symlink",
    "text",
];

/// Split a glob pattern by `|` alternation outside `[...]` bracket classes (`patterns.py` parity).
pub(crate) fn split_pattern_alternations(pattern: &str) -> Vec<String> {
    let mut parts = Vec::new();
    let mut current = String::new();
    let mut in_bracket = false;

    for ch in pattern.chars() {
        if ch == '[' && !in_bracket {
            in_bracket = true;
            current.push(ch);
        } else if ch == ']' && in_bracket {
            in_bracket = false;
            current.push(ch);
        } else if ch == '|' && !in_bracket {
            let trimmed = py_strip(&current);
            if !trimmed.is_empty() {
                parts.push(trimmed.to_owned());
            }
            current.clear();
        } else {
            current.push(ch);
        }
    }
    let trimmed = py_strip(&current);
    if !trimmed.is_empty() {
        parts.push(trimmed.to_owned());
    }
    parts
}

fn compile_pattern_spec(
    patterns: &[String],
    ignore_case: bool,
    unicode_major: u8,
) -> Result<Option<GlobSpecU32>, String> {
    if patterns.is_empty() {
        return Ok(None);
    }
    let mut lines = Vec::new();
    for pat in patterns {
        lines.extend(split_pattern_alternations(pat));
    }
    GlobSpecU32::try_from_lines_with_unicode(&lines, ignore_case, unicode_major)
}

/// Compiled include (`-P`) and exclude (`-I`) pattern matcher mirroring `PatternMatcher` in `patterns.py`.
#[derive(Clone, Debug, Default)]
pub(crate) struct PatternMatcher {
    include_spec: Option<GlobSpecU32>,
    exclude_spec: Option<GlobSpecU32>,
    pub match_dirs: bool,
}

impl PatternMatcher {
    /// Fallible constructor gated to `unicode_major` `ignore_case` equivalences (`#581`).
    pub(crate) fn try_new_for_unicode(
        include_patterns: &[String],
        exclude_patterns: &[String],
        ignore_case: bool,
        match_dirs: bool,
        unicode_major: u8,
    ) -> Result<Self, String> {
        Ok(Self {
            include_spec: compile_pattern_spec(include_patterns, ignore_case, unicode_major)?,
            exclude_spec: compile_pattern_spec(exclude_patterns, ignore_case, unicode_major)?,
            match_dirs,
        })
    }

    pub(crate) fn is_active(&self) -> bool {
        self.include_spec.is_some() || self.exclude_spec.is_some()
    }

    pub(crate) fn should_exclude(
        &self,
        path: &Path,
        is_dir: bool,
        base_root: Option<&Path>,
    ) -> bool {
        let Some(ref spec) = self.exclude_spec else {
            return false;
        };
        spec.matches_path(path, base_root, is_dir)
    }

    pub(crate) fn matches_file(
        &self,
        path: &Path,
        base_root: Option<&Path>,
        inherited_match: bool,
    ) -> bool {
        if self.should_exclude(path, false, base_root) {
            return false;
        }
        let Some(ref spec) = self.include_spec else {
            return true;
        };
        if inherited_match {
            return true;
        }
        spec.matches_path(path, base_root, false)
    }

    pub(crate) fn matches_dir(&self, path: &Path, base_root: Option<&Path>) -> bool {
        let Some(ref spec) = self.include_spec else {
            return true;
        };
        spec.matches_path(path, base_root, true)
    }

    pub(crate) fn should_inherit_match(
        &self,
        dir_path: &Path,
        base_root: Option<&Path>,
        parent_inherited: bool,
    ) -> bool {
        if !self.match_dirs {
            return false;
        }
        if parent_inherited {
            return true;
        }
        self.matches_dir(dir_path, base_root)
    }

    pub(crate) fn matches_classified_item(
        &self,
        target_rel_or_abs: &Path,
        is_dir_item: bool,
        inherited_match: bool,
    ) -> bool {
        if !self.is_active() {
            return true;
        }
        if is_dir_item {
            if self.should_exclude(target_rel_or_abs, true, None) {
                return false;
            }
            if self.include_spec.is_none() || inherited_match || !self.match_dirs {
                return true;
            }
            return self.matches_dir(target_rel_or_abs, None);
        }
        self.matches_file(target_rel_or_abs, None, inherited_match)
    }
}

/// Inspect active tag criteria to skip prefilter MIME lookups when unused (`_pruning.py` parity).
pub(crate) fn tag_prefilter_requirements(
    criteria: &FilterCriteria,
    registry: &TagRegistry,
) -> (bool, bool) {
    let active = !criteria.include_tags.is_empty() || !criteria.exclude_tags.is_empty();
    if !active {
        return (false, false);
    }
    let has_generic = GENERIC_TAGS
        .iter()
        .any(|&g| criteria.include_tags.contains(g));
    let interp_short_circuit = !criteria.all_tags
        && !criteria
            .include_tags
            .is_disjoint(&registry.interpreter_tags);
    let needs_include_eval =
        !criteria.include_tags.is_empty() && !has_generic && !interp_short_circuit;
    if !needs_include_eval && criteria.exclude_tags.is_empty() {
        return (false, false);
    }
    (true, needs_include_eval)
}

fn tag_matches_guessed_mime(tag: &str, guessed_mime: Option<&str>) -> bool {
    let Some(mt) = guessed_mime else {
        return false;
    };
    let primary = mt.split('/').next().unwrap_or(mt);
    tag == primary || tag.strip_prefix("mime:") == Some(mt)
}

/// Early tag-based file rejection mirroring `src/findfmt/traversal/tags.py:can_skip_file_by_tags`.
pub(crate) fn can_skip_entry_by_tags(
    filename: &str,
    is_symlink: bool,
    follow_symlinks: bool,
    criteria: &FilterCriteria,
    registry: &TagRegistry,
    guessed_mime: Option<&str>,
) -> bool {
    if criteria.include_tags.is_empty() && criteria.exclude_tags.is_empty() {
        return false;
    }
    if follow_symlinks && is_symlink {
        return false;
    }
    let name_tags = registry.tags_from_filename(filename);
    if !criteria.exclude_tags.is_empty() && !name_tags.is_disjoint(&criteria.exclude_tags) {
        return true;
    }
    if criteria.include_tags.is_empty()
        || GENERIC_TAGS
            .iter()
            .any(|&g| criteria.include_tags.contains(g))
    {
        return false;
    }

    if criteria.all_tags {
        return criteria.include_tags.iter().any(|tag| {
            !name_tags.contains(tag)
                && !registry.interpreter_tags.contains(tag)
                && !tag_matches_guessed_mime(tag, guessed_mime)
        });
    }

    if !criteria
        .include_tags
        .is_disjoint(&registry.interpreter_tags)
        || !criteria.include_tags.is_disjoint(&name_tags)
    {
        return false;
    }
    !criteria
        .include_tags
        .iter()
        .any(|tag| tag_matches_guessed_mime(tag, guessed_mime))
}

#[cfg(test)]
#[path = "patterns_tests.rs"]
mod tests;
