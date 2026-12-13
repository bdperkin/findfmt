//! Linear-time Thompson NFA compiler for `pathspec` `GitIgnoreBasicPattern` (#582).

use crate::glob_fast::try_compile_fast_kind;
use crate::shebang::py_rstrip;

#[derive(Clone, Debug)]
pub(crate) enum Inst {
    Split(usize, usize),
    AnyNonNewline,
    NonSlash,
    Char(u32),
    Class {
        negated: bool,
        ranges: Vec<(u32, u32)>,
    },
    End,
    Match,
}

#[derive(Clone, Debug)]
pub(crate) enum RuleKind {
    AnyDot,
    ContainsSlash,
    LiteralSegment { lit: Vec<u32>, dir_only: bool },
    SuffixSegment { suffix: Vec<u32>, dir_only: bool },
    AnchoredLiteral { lit: Vec<u32>, dir_only: bool },
    Nfa(Vec<Inst>),
}

#[derive(Clone, Debug)]
pub(crate) struct CompiledRuleU32 {
    pub negated: bool,
    pub kind: RuleKind,
}

struct InvalidGlob;

fn try_parse_bracket(
    chars: &[char],
    start: usize,
    next_rbracket: &[Option<usize>],
) -> Result<Option<(Inst, usize)>, InvalidGlob> {
    let mut j = start + 1;
    if j < chars.len() && (chars[j] == '!' || chars[j] == '^') {
        j += 1;
    }
    if j < chars.len() && chars[j] == ']' {
        j += 1;
    }
    let Some(close_idx) = next_rbracket.get(j).copied().flatten() else {
        return Ok(None);
    };

    let mut body_start = start + 1;
    let mut negated = false;
    if body_start < close_idx && (chars[body_start] == '!' || chars[body_start] == '^') {
        negated = true;
        body_start += 1;
    }
    let body = &chars[body_start..close_idx];
    let mut k = 0_usize;
    let mut ranges: Vec<(u32, u32)> = Vec::new();
    while k < body.len() {
        let lo_ch = body[k];
        k += 1;
        if k + 1 < body.len() && body[k] == '-' {
            k += 1;
            let hi_ch = body[k];
            k += 1;
            let lo_raw = u32::from(lo_ch);
            let hi_raw = u32::from(hi_ch);
            if lo_raw > hi_raw {
                return Err(InvalidGlob);
            }
            ranges.push((lo_raw, hi_raw));
        } else {
            let raw = u32::from(lo_ch);
            ranges.push((raw, raw));
        }
    }
    Ok(Some((Inst::Class { negated, ranges }, close_idx + 1)))
}

fn emit_segment_glob(prog: &mut Vec<Inst>, seg: &str) -> Result<(), InvalidGlob> {
    let chars: Vec<char> = seg.chars().collect();
    let mut next_rbracket = vec![None; chars.len() + 1];
    let mut last_rb = None;
    for idx in (0..chars.len()).rev() {
        if chars[idx] == ']' {
            last_rb = Some(idx);
        }
        next_rbracket[idx] = last_rb;
    }

    let mut k = 0_usize;
    while k < chars.len() {
        match chars[k] {
            '\\' => {
                k += 1;
                let Some(&esc) = chars.get(k) else {
                    return Err(InvalidGlob);
                };
                prog.push(Inst::Char(u32::from(esc)));
                k += 1;
            }
            '*' => {
                while chars.get(k + 1) == Some(&'*') {
                    k += 1;
                }
                let pc_split = prog.len();
                prog.push(Inst::Split(0, 0));
                let pc_ns = prog.len();
                prog.push(Inst::NonSlash);
                let pc_after = pc_ns + 2;
                prog.push(Inst::Split(pc_ns, pc_after));
                prog[pc_split] = Inst::Split(pc_ns, pc_after);
                k += 1;
            }
            '?' => {
                prog.push(Inst::NonSlash);
                k += 1;
            }
            '[' => {
                if let Some((cls_inst, next_k)) = try_parse_bracket(&chars, k, &next_rbracket)? {
                    prog.push(cls_inst);
                    k = next_k;
                } else {
                    prog.push(Inst::Char(u32::from('[')));
                    k += 1;
                }
            }
            ch => {
                prog.push(Inst::Char(u32::from(ch)));
                k += 1;
            }
        }
    }
    Ok(())
}

fn normalize_gitignore_segments<'a>(
    pattern_str: &'a str,
    raw_line: &str,
) -> Result<(Vec<&'a str>, bool), String> {
    let mut segs: Vec<&str> = pattern_str.split('/').collect();
    let mut is_dir_pattern = segs.last().is_some_and(|s| s.is_empty());
    if pattern_str == "/" {
        is_dir_pattern = false;
    }

    if segs.first() == Some(&"") {
        segs.remove(0);
    } else if (segs.len() == 1 || (segs.len() == 2 && segs[1].is_empty())) && segs[0] != "**" {
        segs.insert(0, "**");
    }

    if segs.is_empty() {
        return Err(raw_line.to_owned());
    }
    if segs.last() == Some(&"")
        && let Some(last) = segs.last_mut()
    {
        *last = "**";
    }
    for idx in (1..segs.len()).rev() {
        if segs[idx - 1] == "**" && segs[idx] == "**" {
            segs.remove(idx);
        }
    }
    Ok((segs, is_dir_pattern))
}

fn emit_double_star(prog: &mut Vec<Inst>, idx: usize, end: usize, need_slash: &mut bool) {
    if idx == 0 {
        let pc_split = prog.len();
        prog.push(Inst::Split(0, 0));
        let pc_dot = prog.len();
        prog.push(Inst::AnyNonNewline);
        let pc_loop = prog.len();
        prog.push(Inst::Split(pc_dot, pc_loop + 1));
        prog.push(Inst::Char(u32::from('/')));
        let pc_skip = prog.len();
        prog[pc_split] = Inst::Split(pc_dot, pc_skip);
    } else if idx < end {
        let pc_split = prog.len();
        prog.push(Inst::Split(0, 0));
        let pc_slash = prog.len();
        prog.push(Inst::Char(u32::from('/')));
        let pc_dot = prog.len();
        prog.push(Inst::AnyNonNewline);
        let pc_loop = prog.len();
        prog.push(Inst::Split(pc_dot, pc_loop + 1));
        let pc_skip = prog.len();
        prog[pc_split] = Inst::Split(pc_slash, pc_skip);
        *need_slash = true;
    } else {
        prog.push(Inst::Char(u32::from('/')));
    }
}

fn emit_terminal_suffix(prog: &mut Vec<Inst>, seg: &str) {
    if seg == "*" {
        let pc_split = prog.len();
        prog.push(Inst::Split(0, 0));
        let pc_slash = prog.len();
        prog.push(Inst::Char(u32::from('/')));
        let pc_end = prog.len();
        prog.push(Inst::End);
        prog[pc_split] = Inst::Split(pc_slash, pc_end);
    } else {
        let pc_split = prog.len();
        prog.push(Inst::Split(0, 0));
        let pc_slash = prog.len();
        prog.push(Inst::Char(u32::from('/')));
        let pc_jump = prog.len();
        prog.push(Inst::Split(0, 0));
        let pc_end = prog.len();
        prog.push(Inst::End);
        let pc_match = prog.len();
        prog[pc_split] = Inst::Split(pc_slash, pc_end);
        prog[pc_jump] = Inst::Split(pc_match, pc_match);
    }
}

/// Compile a single rule line mirroring `pathspec`'s `GitIgnoreBasicPattern.pattern_to_regex`.
pub(crate) fn compile_gitignore_rule(raw_line: &str) -> Result<Option<CompiledRuleU32>, String> {
    let trimmed = if raw_line.ends_with(r"\ ") {
        raw_line
    } else {
        py_rstrip(raw_line)
    };
    if trimmed.is_empty() || trimmed.starts_with('#') {
        return Ok(None);
    }
    let (negated, pattern_str) = match trimmed.strip_prefix('!') {
        Some(r) => (true, r),
        None => (false, trimmed),
    };

    let (segs, is_dir_pattern) = normalize_gitignore_segments(pattern_str, raw_line)?;
    if segs.len() == 1 && segs[0] == "**" {
        let kind = if is_dir_pattern {
            RuleKind::ContainsSlash
        } else {
            RuleKind::AnyDot
        };
        return Ok(Some(CompiledRuleU32 { negated, kind }));
    }
    if segs.len() == 2 && segs[0] == "**" && segs[1] == "*" {
        return Ok(Some(CompiledRuleU32 {
            negated,
            kind: RuleKind::AnyDot,
        }));
    }
    if segs.len() == 3 && segs[0] == "**" && segs[1] == "*" && segs[2] == "**" {
        return Ok(Some(CompiledRuleU32 {
            negated,
            kind: RuleKind::ContainsSlash,
        }));
    }
    if let Some(kind) = try_compile_fast_kind(&segs) {
        return Ok(Some(CompiledRuleU32 { negated, kind }));
    }

    let mut prog = Vec::new();
    let mut need_slash = false;
    let end = segs.len() - 1;
    for (i, &seg) in segs.iter().enumerate() {
        if seg == "**" {
            emit_double_star(&mut prog, i, end, &mut need_slash);
        } else {
            if need_slash {
                prog.push(Inst::Char(u32::from('/')));
            }
            if seg == "*" {
                let pc_ns = prog.len();
                prog.push(Inst::NonSlash);
                let pc_loop = prog.len();
                prog.push(Inst::Split(pc_ns, pc_loop + 1));
            } else {
                emit_segment_glob(&mut prog, seg).map_err(|_| raw_line.to_owned())?;
            }
            if i == end {
                emit_terminal_suffix(&mut prog, seg);
            }
            need_slash = true;
        }
    }
    prog.push(Inst::Match);
    Ok(Some(CompiledRuleU32 {
        negated,
        kind: RuleKind::Nfa(prog),
    }))
}
