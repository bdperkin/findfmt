//! Lossless PEP 383 `surrogateescape` (`u32`) gitignore-glob matcher (`pathspec` parity, #582).

use std::path::Path;

use crate::glob_case::re_ignorecase_equivalents;
use crate::glob_fast::{eval_anchored_literal, eval_literal_segment, eval_suffix_segment};
use crate::glob_nfa::{CompiledRuleU32, Inst, RuleKind, compile_gitignore_rule};
pub(crate) use crate::glob_scratch::path_to_u32_segments;
use crate::glob_scratch::{
    NfaScratch, encode_normalized_rel_u32, encode_pattern_path_u32, with_glob_scratch,
};

#[inline]
fn at_end_pos(text: &[u32], pos: usize) -> bool {
    pos == text.len() || (pos + 1 == text.len() && text[pos] == u32::from('\n'))
}

fn add_epsilon_states(
    prog: &[Inst],
    start_pc: usize,
    at_end: bool,
    out: &mut Vec<usize>,
    visited: &mut [u32],
    stamp: u32,
    stack: &mut Vec<usize>,
) -> bool {
    stack.clear();
    stack.push(start_pc);
    while let Some(cur) = stack.pop() {
        if cur >= prog.len() || visited[cur] == stamp {
            continue;
        }
        visited[cur] = stamp;
        match prog[cur] {
            Inst::Match => return true,
            Inst::Split(a, b) => {
                stack.push(b);
                stack.push(a);
            }
            Inst::End => {
                if at_end {
                    stack.push(cur + 1);
                }
            }
            Inst::AnyNonNewline | Inst::NonSlash | Inst::Char(_) | Inst::Class { .. } => {
                out.push(cur);
            }
        }
    }
    false
}

fn eval_step_inst(inst: &Inst, raw_cp: u32, eq_slice: &[u32]) -> bool {
    match *inst {
        Inst::AnyNonNewline => raw_cp != u32::from('\n'),
        Inst::NonSlash => raw_cp != u32::from('/'),
        Inst::Char(exp) => eq_slice.contains(&exp),
        Inst::Class {
            negated,
            ref ranges,
        } => {
            ranges
                .iter()
                .any(|&(lo, hi)| eq_slice.iter().any(|&c| c >= lo && c <= hi))
                != negated
        }
        Inst::Split(_, _) | Inst::End | Inst::Match => false,
    }
}

fn eval_nfa_prog(
    prog: &[Inst],
    text: &[u32],
    ignore_case: bool,
    unicode_major: u8,
    scratch: &mut NfaScratch,
) -> bool {
    scratch.curr.clear();
    let stamp0 = scratch.next_stamp(prog.len());
    if add_epsilon_states(
        prog,
        0,
        at_end_pos(text, 0),
        &mut scratch.curr,
        &mut scratch.visited,
        stamp0,
        &mut scratch.stack,
    ) {
        return true;
    }
    for (idx, &raw_cp) in text.iter().enumerate() {
        if scratch.curr.is_empty() {
            return false;
        }
        let next_at_end = at_end_pos(text, idx + 1);
        let (equivs, eq_len) = if ignore_case {
            re_ignorecase_equivalents(raw_cp, unicode_major)
        } else {
            ([raw_cp, 0, 0, 0], 1)
        };
        let eq_slice = &equivs[..eq_len];
        scratch.next.clear();
        let stamp = scratch.next_stamp(prog.len());
        for i in 0..scratch.curr.len() {
            let pc = scratch.curr[i];
            if eval_step_inst(&prog[pc], raw_cp, eq_slice)
                && add_epsilon_states(
                    prog,
                    pc + 1,
                    next_at_end,
                    &mut scratch.next,
                    &mut scratch.visited,
                    stamp,
                    &mut scratch.stack,
                )
            {
                return true;
            }
        }
        std::mem::swap(&mut scratch.curr, &mut scratch.next);
    }
    false
}

fn eval_rule(
    kind: &RuleKind,
    text: &[u32],
    ignore_case: bool,
    unicode_major: u8,
    scratch: &mut NfaScratch,
) -> bool {
    match kind {
        RuleKind::AnyDot => text.iter().any(|&cp| cp != u32::from('\n')),
        RuleKind::ContainsSlash => text.contains(&u32::from('/')),
        RuleKind::LiteralSegment { lit, dir_only } => {
            eval_literal_segment(lit, *dir_only, text, ignore_case, unicode_major)
        }
        RuleKind::SuffixSegment { suffix, dir_only } => {
            eval_suffix_segment(suffix, *dir_only, text, ignore_case, unicode_major)
        }
        RuleKind::AnchoredLiteral { lit, dir_only } => {
            eval_anchored_literal(lit, *dir_only, text, ignore_case, unicode_major)
        }
        RuleKind::Nfa(prog) => eval_nfa_prog(prog, text, ignore_case, unicode_major, scratch),
    }
}

/// Compiled sequence of `GitIgnoreBasicPattern` rules operating on PEP 383 `u32` codepoints.
#[derive(Clone, Debug)]
pub(crate) struct GlobSpecU32 {
    rules: Vec<CompiledRuleU32>,
    ignore_case: bool,
    unicode_major: u8,
}

impl Default for GlobSpecU32 {
    fn default() -> Self {
        Self {
            rules: Vec::new(),
            ignore_case: false,
            unicode_major: 16,
        }
    }
}

impl GlobSpecU32 {
    /// Compile trimmed pattern lines gated to `unicode_major` case equivalences (`#581`).
    pub(crate) fn try_from_lines_with_unicode(
        lines: &[String],
        ignore_case: bool,
        unicode_major: u8,
    ) -> Result<Option<Self>, String> {
        if lines.is_empty() {
            return Ok(None);
        }
        let mut rules = Vec::with_capacity(lines.len());
        for line in lines {
            if let Some(compiled) = compile_gitignore_rule(line)? {
                rules.push(compiled);
            }
        }
        Ok(Some(Self {
            rules,
            ignore_case,
            unicode_major,
        }))
    }

    /// Compile lines leniently for fuzzing / `GitignoreMatcher::from_text`, counting invalid lines.
    pub(crate) fn from_lines_lenient<'a, I>(lines: I, ignore_case: bool) -> (Self, usize)
    where
        I: IntoIterator<Item = &'a str>,
    {
        let mut rules = Vec::new();
        let mut errors = 0_usize;
        for line in lines {
            match compile_gitignore_rule(line) {
                Ok(Some(compiled)) => rules.push(compiled),
                Ok(None) => {}
                Err(_) => errors += 1,
            }
        }
        (
            Self {
                rules,
                ignore_case,
                unicode_major: 16,
            },
            errors,
        )
    }

    fn check_slice_with_scratch(&self, target: &[u32], scratch: &mut NfaScratch) -> Option<bool> {
        if target.is_empty() {
            return None;
        }
        for rule in self.rules.iter().rev() {
            if eval_rule(
                &rule.kind,
                target,
                self.ignore_case,
                self.unicode_major,
                scratch,
            ) {
                return Some(!rule.negated);
            }
        }
        None
    }

    /// Evaluate `spec.check_file` tri-state semantics (`None`, `Some(true)`, `Some(false)`).
    #[cfg(test)]
    pub(crate) fn check_segments(&self, segs: &[Vec<u32>], is_dir: bool) -> Option<bool> {
        with_glob_scratch(|scratch| {
            let mut local_target = std::mem::take(&mut scratch.target);
            local_target.clear();
            for (idx, seg) in segs.iter().enumerate() {
                if idx > 0 {
                    local_target.push(u32::from('/'));
                }
                local_target.extend_from_slice(seg);
            }
            if is_dir {
                local_target.push(u32::from('/'));
            }
            let res = self.check_slice_with_scratch(&local_target, scratch);
            scratch.target = local_target;
            res
        })
    }

    /// Evaluate `spec.match_file` boolean semantics on `segs` with `is_dir` trailing-slash parity.
    #[cfg(test)]
    pub(crate) fn matches_segments(&self, segs: &[Vec<u32>], is_dir: bool) -> bool {
        self.check_segments(segs, is_dir) == Some(true)
    }

    /// Evaluate tri-state ignore semantics directly on a stripped relative path (zero allocs).
    pub(crate) fn check_normalized_rel(&self, stripped: &Path, is_dir: bool) -> Option<bool> {
        with_glob_scratch(|scratch| {
            let mut target = std::mem::take(&mut scratch.target);
            let res = if encode_normalized_rel_u32(stripped, is_dir, &mut target) {
                self.check_slice_with_scratch(&target, scratch)
            } else {
                None
            };
            scratch.target = target;
            res
        })
    }

    /// Evaluate `is_ignored` over a stripped relative path and its ancestor prefixes (zero allocs).
    pub(crate) fn check_normalized_rel_with_ancestors(
        &self,
        stripped: &Path,
        is_dir: bool,
    ) -> bool {
        with_glob_scratch(|scratch| {
            let mut target = std::mem::take(&mut scratch.target);
            let matched = if encode_normalized_rel_u32(stripped, is_dir, &mut target) {
                if let Some(decision) = self.check_slice_with_scratch(&target, scratch) {
                    decision
                } else {
                    let slash = u32::from('/');
                    let mut end = if is_dir {
                        target.len().saturating_sub(1)
                    } else {
                        target.len()
                    };
                    let mut anc_decision = false;
                    while let Some(pos) = target[..end].iter().rposition(|&cp| cp == slash) {
                        if let Some(decision) =
                            self.check_slice_with_scratch(&target[..=pos], scratch)
                        {
                            anc_decision = decision;
                            break;
                        }
                        end = pos;
                    }
                    anc_decision
                }
            } else {
                false
            };
            scratch.target = target;
            matched
        })
    }

    /// Evaluate `-P`/`-I` pattern matching on `path` (relative path + basename) with zero allocs.
    pub(crate) fn matches_path(&self, path: &Path, base_root: Option<&Path>, is_dir: bool) -> bool {
        with_glob_scratch(|scratch| {
            let mut target = std::mem::take(&mut scratch.target);
            let mut name_buf = std::mem::take(&mut scratch.name_buf);
            encode_pattern_path_u32(path, base_root, &mut target, &mut name_buf);
            let distinct_name = !name_buf.is_empty() && name_buf != target;
            let matched = if is_dir {
                target.push(u32::from('/'));
                let dir_hit = self.check_slice_with_scratch(&target, scratch) == Some(true)
                    || (distinct_name && {
                        name_buf.push(u32::from('/'));
                        let hit = self.check_slice_with_scratch(&name_buf, scratch) == Some(true);
                        name_buf.pop();
                        hit
                    });
                target.pop();
                dir_hit
                    || self.check_slice_with_scratch(&target, scratch) == Some(true)
                    || (distinct_name
                        && self.check_slice_with_scratch(&name_buf, scratch) == Some(true))
            } else {
                self.check_slice_with_scratch(&target, scratch) == Some(true)
                    || (distinct_name
                        && self.check_slice_with_scratch(&name_buf, scratch) == Some(true))
            };
            scratch.target = target;
            scratch.name_buf = name_buf;
            matched
        })
    }
}

#[cfg(test)]
#[path = "glob_u32_tests.rs"]
mod tests;
