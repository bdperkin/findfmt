//! Linear-time Thompson NFA compiler & evaluator for `.dockerignore` Go globs (`#446`, `#843`).

use crate::glob_scratch::with_glob_scratch;

#[derive(Clone, Debug)]
pub(crate) enum StepInst {
    AnyChar,
    NonSlash,
    Char(u32),
    Class {
        negated: bool,
        ranges: Vec<(u32, u32)>,
    },
}

#[derive(Clone, Debug)]
pub(crate) enum DocInst {
    Split(usize, usize),
    Step(StepInst),
    Match,
}

#[derive(Clone, Debug)]
pub(crate) enum SegmentDescendant {
    Exact(Vec<DocInst>),
    PrefixCrossSlash(Vec<DocInst>),
    AnyCrossSlash,
}

fn add_epsilon_states(
    prog: &[DocInst],
    start_pc: usize,
    out: &mut Vec<usize>,
    visited: &mut [u32],
    stamp: u32,
    stack: &mut Vec<usize>,
) -> bool {
    stack.clear();
    stack.push(start_pc);
    let mut matched = false;
    while let Some(cur) = stack.pop() {
        if visited[cur] == stamp {
            continue;
        }
        visited[cur] = stamp;
        match &prog[cur] {
            DocInst::Match => matched = true,
            &DocInst::Split(a, b) => {
                stack.push(b);
                stack.push(a);
            }
            DocInst::Step(_) => out.push(cur),
        }
    }
    matched
}

fn eval_step(step: &StepInst, cp: u32) -> bool {
    match *step {
        StepInst::AnyChar => true,
        StepInst::NonSlash => cp != u32::from('/'),
        StepInst::Char(expected) => cp == expected,
        StepInst::Class {
            negated,
            ref ranges,
        } => {
            cp != u32::from('/') && (ranges.iter().any(|&(lo, hi)| cp >= lo && cp <= hi) != negated)
        }
    }
}

/// Evaluate a compiled `.dockerignore` Thompson NFA over PEP 383 `u32` codepoints.
pub(crate) fn eval_nfa(prog: &[DocInst], text: &[u32], prefix_only: bool) -> bool {
    with_glob_scratch(|scratch| {
        scratch.curr.clear();
        let stamp0 = scratch.next_stamp(prog.len());
        let mut matched = add_epsilon_states(
            prog,
            0,
            &mut scratch.curr,
            &mut scratch.visited,
            stamp0,
            &mut scratch.stack,
        );

        for &cp in text {
            if scratch.curr.is_empty() {
                return false;
            }
            scratch.next.clear();
            let stamp = scratch.next_stamp(prog.len());
            matched = false;
            for i in 0..scratch.curr.len() {
                let pc = scratch.curr[i];
                if let DocInst::Step(ref step) = prog[pc]
                    && eval_step(step, cp)
                    && add_epsilon_states(
                        prog,
                        pc + 1,
                        &mut scratch.next,
                        &mut scratch.visited,
                        stamp,
                        &mut scratch.stack,
                    )
                {
                    matched = true;
                }
            }
            if prefix_only && matched {
                return true;
            }
            std::mem::swap(&mut scratch.curr, &mut scratch.next);
        }
        matched
    })
}

fn emit_repeat(prog: &mut Vec<DocInst>, atom: StepInst) {
    let pc_split = prog.len();
    prog.push(DocInst::Split(0, 0));
    let pc_atom = prog.len();
    prog.push(DocInst::Step(atom));
    let pc_after = pc_atom + 2;
    prog.push(DocInst::Split(pc_atom, pc_after));
    prog[pc_split] = DocInst::Split(pc_atom, pc_after);
}

fn emit_optional_prefix_slash(prog: &mut Vec<DocInst>) {
    let pc_split = prog.len();
    prog.push(DocInst::Split(0, 0));
    let pc_body = prog.len();
    emit_repeat(prog, StepInst::AnyChar);
    prog.push(DocInst::Step(StepInst::Char(u32::from('/'))));
    let pc_after = prog.len();
    prog[pc_split] = DocInst::Split(pc_body, pc_after);
}

fn emit_middle_doublestar(prog: &mut Vec<DocInst>) {
    let pc_split = prog.len();
    prog.push(DocInst::Split(0, 0));
    let pc_body = prog.len();
    prog.push(DocInst::Step(StepInst::Char(u32::from('/'))));
    emit_repeat(prog, StepInst::AnyChar);
    let pc_after = prog.len();
    prog[pc_split] = DocInst::Split(pc_body, pc_after);
    prog.push(DocInst::Step(StepInst::Char(u32::from('/'))));
}

fn read_class_char(chars: &[char], idx: usize) -> Option<(u32, usize)> {
    let &ch = chars.get(idx)?;
    if ch == ']' {
        return None;
    }
    if ch == '\\' {
        let &esc = chars.get(idx + 1)?;
        return Some((u32::from(esc), idx + 2));
    }
    Some((u32::from(ch), idx + 1))
}

fn parse_char_class(chars: &[char], start: usize) -> Option<(StepInst, usize)> {
    let mut idx = start + 1;
    let negated = chars.get(idx) == Some(&'^');
    if negated {
        idx += 1;
    }
    let mut ranges = Vec::new();
    while idx < chars.len() && chars[idx] != ']' {
        let (lo, next_idx) = read_class_char(chars, idx)?;
        if chars.get(next_idx) == Some(&'-') {
            let (hi, end_idx) = read_class_char(chars, next_idx + 1)?;
            if hi < lo {
                return None;
            }
            ranges.push((lo, hi));
            idx = end_idx;
        } else {
            ranges.push((lo, lo));
            idx = next_idx;
        }
    }
    if idx >= chars.len() || ranges.is_empty() {
        return None;
    }
    Some((StepInst::Class { negated, ranges }, idx + 1))
}

fn emit_segment_nfa(prog: &mut Vec<DocInst>, segment: &str) -> bool {
    let chars: Vec<char> = segment.chars().collect();
    let mut idx = 0_usize;
    while idx < chars.len() {
        match chars[idx] {
            '*' if chars.get(idx + 1) == Some(&'*') => {
                emit_repeat(prog, StepInst::AnyChar);
                idx += 2;
            }
            '*' => {
                emit_repeat(prog, StepInst::NonSlash);
                idx += 1;
            }
            '?' => {
                prog.push(DocInst::Step(StepInst::NonSlash));
                idx += 1;
            }
            '\\' => {
                let Some(&esc) = chars.get(idx + 1) else {
                    return false;
                };
                prog.push(DocInst::Step(StepInst::Char(u32::from(esc))));
                idx += 2;
            }
            '[' => {
                let Some((cls, next_idx)) = parse_char_class(&chars, idx) else {
                    return false;
                };
                prog.push(DocInst::Step(cls));
                idx = next_idx;
            }
            ch => {
                prog.push(DocInst::Step(StepInst::Char(u32::from(ch))));
                idx += 1;
            }
        }
    }
    true
}

fn compile_segment_exact(segment: &str) -> Option<Vec<DocInst>> {
    let mut prog = Vec::new();
    if !emit_segment_nfa(&mut prog, segment) {
        return None;
    }
    prog.push(DocInst::Match);
    Some(prog)
}

/// Build the per-segment descendant reachability matcher for `!` directory pruning.
pub(crate) fn build_segment_descendant(seg: &str) -> Option<SegmentDescendant> {
    if seg == "**" {
        return Some(SegmentDescendant::AnyCrossSlash);
    }
    let exact = compile_segment_exact(seg)?;
    let Some((prefix, _)) = seg.split_once("**") else {
        return Some(SegmentDescendant::Exact(exact));
    };
    if prefix.is_empty() {
        return Some(SegmentDescendant::AnyCrossSlash);
    }
    Some(compile_segment_exact(prefix).map_or(
        SegmentDescendant::AnyCrossSlash,
        SegmentDescendant::PrefixCrossSlash,
    ))
}

/// Assemble the full-path `.dockerignore` NFA from pre-validated segments.
pub(crate) fn compile_full_nfa(segments: &[&str]) -> Vec<DocInst> {
    let mut prog = Vec::new();
    if segments == ["**"] {
        emit_repeat(&mut prog, StepInst::AnyChar);
        prog.push(DocInst::Match);
        return prog;
    }

    let last_idx = segments.len() - 1;
    let mut prev_consumed_slash = true;
    for (idx, &seg) in segments.iter().enumerate() {
        if seg == "**" {
            if idx == 0 {
                emit_optional_prefix_slash(&mut prog);
            } else if idx == last_idx {
                prog.push(DocInst::Step(StepInst::Char(u32::from('/'))));
                emit_repeat(&mut prog, StepInst::AnyChar);
            } else {
                emit_middle_doublestar(&mut prog);
            }
            prev_consumed_slash = true;
            continue;
        }

        if !prev_consumed_slash {
            prog.push(DocInst::Step(StepInst::Char(u32::from('/'))));
        }
        if idx < last_idx
            && let Some(prefix) = seg.strip_suffix("**")
        {
            let checkpoint = prog.len();
            if emit_segment_nfa(&mut prog, prefix) {
                emit_optional_prefix_slash(&mut prog);
                prev_consumed_slash = true;
                continue;
            }
            prog.truncate(checkpoint);
        }
        let _ = emit_segment_nfa(&mut prog, seg);
        prev_consumed_slash = false;
    }
    prog.push(DocInst::Match);
    prog
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn eval_nfa_preserves_distinct_generations_across_repeated_calls() {
        let prog = compile_full_nfa(&["a"]);
        let a = [u32::from('a')];
        let b = [u32::from('b')];
        assert!(eval_nfa(&prog, &a, false));
        assert!(eval_nfa(&prog, &a, true));
        assert!(!eval_nfa(&prog, &b, false));
        assert!(eval_nfa(&prog, &a, false));
    }
}
