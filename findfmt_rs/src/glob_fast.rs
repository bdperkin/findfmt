//! Fast-path compiler and evaluators for literal, suffix, and anchored gitignore glob rules.

use crate::glob_case::re_ignorecase_equivalents;
use crate::glob_nfa::RuleKind;

fn try_extract_literal(seg: &str) -> Option<Vec<u32>> {
    if seg.is_empty() {
        return None;
    }
    let mut out = Vec::with_capacity(seg.len());
    let mut chars = seg.chars();
    while let Some(ch) = chars.next() {
        match ch {
            '*' | '?' | '[' | '\n' => return None,
            '\\' => {
                let esc = chars.next()?;
                if esc == '\n' {
                    return None;
                }
                out.push(u32::from(esc));
            }
            _ => out.push(u32::from(ch)),
        }
    }
    Some(out)
}

fn try_extract_suffix(seg: &str) -> Option<Vec<u32>> {
    let rest = seg.trim_start_matches('*');
    if rest.len() == seg.len() {
        return None;
    }
    try_extract_literal(rest)
}

/// Recognize common literal/suffix/anchored gitignore rule shapes before emitting an NFA.
pub(crate) fn try_compile_fast_kind(segs: &[&str]) -> Option<RuleKind> {
    if segs.first() == Some(&"**") {
        let dir_only = segs.len() == 3 && segs[2] == "**";
        if segs.len() == 2 || dir_only {
            let seg = segs[1];
            if let Some(lit) = try_extract_literal(seg) {
                return Some(RuleKind::LiteralSegment { lit, dir_only });
            }
            if let Some(suffix) = try_extract_suffix(seg) {
                return Some(RuleKind::SuffixSegment { suffix, dir_only });
            }
        }
        return None;
    }
    let dir_only = segs.last() == Some(&"**");
    let body = if dir_only {
        &segs[..segs.len() - 1]
    } else {
        segs
    };
    if body.is_empty() {
        return None;
    }
    let mut lit = Vec::new();
    for (idx, &seg) in body.iter().enumerate() {
        if seg == "**" {
            return None;
        }
        let part = try_extract_literal(seg)?;
        if idx > 0 {
            lit.push(u32::from('/'));
        }
        lit.extend_from_slice(&part);
    }
    Some(RuleKind::AnchoredLiteral { lit, dir_only })
}

#[inline]
fn slice_eq(hay: &[u32], pat: &[u32], ignore_case: bool, unicode_major: u8) -> bool {
    if hay.len() != pat.len() {
        return false;
    }
    if !ignore_case {
        return hay == pat;
    }
    hay.iter().zip(pat).all(|(&h, &p)| {
        let (eq, len) = re_ignorecase_equivalents(h, unicode_major);
        eq[..len].contains(&p)
    })
}

/// Evaluate an unanchored literal segment rule (`["**", lit]` or `["**", lit, "**"]`).
pub(crate) fn eval_literal_segment(
    lit: &[u32],
    dir_only: bool,
    text: &[u32],
    ignore_case: bool,
    unicode_major: u8,
) -> bool {
    let slash = u32::from('/');
    let nl = u32::from('\n');
    let mut start = 0_usize;
    while start <= text.len() {
        let end = text[start..]
            .iter()
            .position(|&cp| cp == slash)
            .map_or(text.len(), |rel| start + rel);
        let seg = &text[start..end];
        let has_slash = end < text.len();
        if has_slash {
            if slice_eq(seg, lit, ignore_case, unicode_major) {
                return true;
            }
        } else if !dir_only {
            if slice_eq(seg, lit, ignore_case, unicode_major) {
                return true;
            }
            if seg.last() == Some(&nl)
                && slice_eq(&seg[..seg.len() - 1], lit, ignore_case, unicode_major)
            {
                return true;
            }
        }
        if !has_slash || seg.contains(&nl) {
            break;
        }
        start = end + 1;
    }
    false
}

/// Evaluate an unanchored suffix segment rule (`["**", "*suffix"]` or `["**", "*suffix", "**"]`).
pub(crate) fn eval_suffix_segment(
    suffix: &[u32],
    dir_only: bool,
    text: &[u32],
    ignore_case: bool,
    unicode_major: u8,
) -> bool {
    let slash = u32::from('/');
    let nl = u32::from('\n');
    let slen = suffix.len();
    let mut start = 0_usize;
    while start <= text.len() {
        let end = text[start..]
            .iter()
            .position(|&cp| cp == slash)
            .map_or(text.len(), |rel| start + rel);
        let seg = &text[start..end];
        let has_slash = end < text.len();
        if has_slash {
            if seg.len() >= slen
                && slice_eq(&seg[seg.len() - slen..], suffix, ignore_case, unicode_major)
            {
                return true;
            }
        } else if !dir_only {
            if seg.len() >= slen
                && slice_eq(&seg[seg.len() - slen..], suffix, ignore_case, unicode_major)
            {
                return true;
            }
            if seg.last() == Some(&nl)
                && seg.len() > slen
                && slice_eq(
                    &seg[seg.len() - 1 - slen..seg.len() - 1],
                    suffix,
                    ignore_case,
                    unicode_major,
                )
            {
                return true;
            }
        }
        if !has_slash || seg.contains(&nl) {
            break;
        }
        start = end + 1;
    }
    false
}

/// Evaluate an anchored literal path rule (`["a", "b"]` or `["a", "b", "**"]`).
pub(crate) fn eval_anchored_literal(
    lit: &[u32],
    dir_only: bool,
    text: &[u32],
    ignore_case: bool,
    unicode_major: u8,
) -> bool {
    let n = lit.len();
    if dir_only {
        return text.len() > n
            && text[n] == u32::from('/')
            && slice_eq(&text[..n], lit, ignore_case, unicode_major);
    }
    if text.len() < n || !slice_eq(&text[..n], lit, ignore_case, unicode_major) {
        return false;
    }
    text.len() == n
        || text[n] == u32::from('/')
        || (text.len() == n + 1 && text[n] == u32::from('\n'))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn literal_suffix_and_anchored_fast_paths_handle_newlines_and_ignore_case() {
        let lit: Vec<u32> = "foo".chars().map(u32::from).collect();
        let suf: Vec<u32> = ".py".chars().map(u32::from).collect();
        let t_nl: Vec<u32> = "a/foo\n".chars().map(u32::from).collect();
        let t_blocked: Vec<u32> = "a\nb/foo".chars().map(u32::from).collect();
        let t_suf_nl: Vec<u32> = "main.PY\n".chars().map(u32::from).collect();
        let t_anc_nl: Vec<u32> = "FOO\n".chars().map(u32::from).collect();

        assert!(eval_literal_segment(&lit, false, &t_nl, false, 16));
        assert!(!eval_literal_segment(&lit, false, &t_blocked, false, 16));
        assert!(eval_suffix_segment(&suf, false, &t_suf_nl, true, 16));
        let t_suf_dir: Vec<u32> = "pkg.py/mod.txt".chars().map(u32::from).collect();
        assert!(eval_suffix_segment(&suf, true, &t_suf_dir, false, 16));
        assert!(eval_anchored_literal(&lit, false, &t_anc_nl, true, 16));
        assert!(!eval_anchored_literal(&lit, true, &t_anc_nl, true, 16));
        assert!(try_extract_literal("").is_none());
        assert!(try_extract_literal("a\\\nb").is_none());
        assert!(try_compile_fast_kind(&["**"]).is_none());
        assert!(try_compile_fast_kind(&["a", "**", "b"]).is_none());
        assert!(try_compile_fast_kind(&[]).is_none());
    }
}
