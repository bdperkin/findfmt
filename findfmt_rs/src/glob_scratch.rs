//! Reusable thread-local NFA scratch buffers and PEP 383 `surrogateescape` path/segment encoders.

use std::cell::RefCell;
use std::ffi::OsStr;
use std::path::{Component, Path};

use crate::walker_types::surrogateescape_codepoints;

/// Reusable scratch buffers eliminating per-rule and per-file heap allocations during glob matching.
#[derive(Default)]
pub(crate) struct NfaScratch {
    pub curr: Vec<usize>,
    pub next: Vec<usize>,
    pub visited: Vec<u32>,
    pub stamp: u32,
    pub stack: Vec<usize>,
    pub target: Vec<u32>,
    pub name_buf: Vec<u32>,
}

impl NfaScratch {
    /// Advance the visited generation stamp, resizing `visited` to at least `len` entries.
    #[inline]
    pub(crate) fn next_stamp(&mut self, len: usize) -> u32 {
        if self.visited.len() < len {
            self.visited.resize(len, 0);
        }
        let next = self.stamp.wrapping_add(1);
        if next == 0 {
            self.visited.fill(0);
            self.stamp = 1;
        } else {
            self.stamp = next;
        }
        self.stamp
    }
}

thread_local! {
    static GLOB_SCRATCH: RefCell<NfaScratch> = RefCell::new(NfaScratch::default());
}

/// Borrow the thread-local [`NfaScratch`] for a leaf glob evaluation call.
#[inline]
pub(crate) fn with_glob_scratch<R>(f: impl FnOnce(&mut NfaScratch) -> R) -> R {
    GLOB_SCRATCH.with(|cell| f(&mut cell.borrow_mut()))
}

/// Append lossless PEP 383 `surrogateescape` codepoints of `os` directly into `out`.
pub(crate) fn push_surrogateescape_u32(os: &OsStr, out: &mut Vec<u32>) {
    #[cfg(unix)]
    {
        use std::os::unix::ffi::OsStrExt;
        let bytes = os.as_bytes();
        if bytes.is_ascii() {
            out.extend(bytes.iter().map(|&b| u32::from(b)));
            return;
        }
        let mut rest = bytes;
        while !rest.is_empty() {
            match std::str::from_utf8(rest) {
                Ok(valid) => {
                    out.extend(valid.chars().map(u32::from));
                    break;
                }
                Err(err) => {
                    let valid_len = err.valid_up_to();
                    if valid_len > 0
                        && let Ok(prefix) = std::str::from_utf8(&rest[..valid_len])
                    {
                        out.extend(prefix.chars().map(u32::from));
                    }
                    let bad_len = err.error_len().unwrap_or(rest.len() - valid_len);
                    for &b in &rest[valid_len..valid_len + bad_len] {
                        out.push(0xDC00 + u32::from(b));
                    }
                    rest = &rest[valid_len + bad_len..];
                }
            }
        }
    }
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStrExt;
        let units: Vec<u16> = os.encode_wide().collect();
        for res in char::decode_utf16(units) {
            match res {
                Ok(ch) => out.push(u32::from(ch)),
                Err(unpaired) => out.push(u32::from(unpaired.unpaired_surrogate())),
            }
        }
    }
    #[cfg(all(not(unix), not(windows)))]
    {
        out.extend(os.to_string_lossy().chars().map(u32::from));
    }
}

/// Encode normalized relative path components of `stripped` into `out` as PEP 383 `u32` codepoints.
///
/// Returns `false` when the normalized relative path is empty.
pub(crate) fn encode_normalized_rel_u32(stripped: &Path, is_dir: bool, out: &mut Vec<u32>) -> bool {
    out.clear();
    for comp in stripped.components() {
        match comp {
            Component::Normal(part) if !part.is_empty() => {
                if !out.is_empty() {
                    out.push(u32::from('/'));
                }
                push_surrogateescape_u32(part, out);
            }
            Component::ParentDir => {
                if let Some(pos) = out.iter().rposition(|&cp| cp == u32::from('/')) {
                    out.truncate(pos);
                } else {
                    out.clear();
                }
            }
            _ => {}
        }
    }
    if out.is_empty() {
        return false;
    }
    if is_dir {
        out.push(u32::from('/'));
    }
    true
}

/// Encode `path` (relative to optional `base_root`) and its basename into `target` / `name_buf`.
pub(crate) fn encode_pattern_path_u32(
    path: &Path,
    base_root: Option<&Path>,
    target: &mut Vec<u32>,
    name_buf: &mut Vec<u32>,
) {
    target.clear();
    name_buf.clear();
    let rel = match base_root {
        Some(base) => path.strip_prefix(base).unwrap_or(path),
        None => path,
    };
    for comp in rel.components() {
        match comp {
            #[cfg(windows)]
            Component::Prefix(pfx) => {
                let raw = pfx.as_os_str().to_string_lossy();
                for part in raw.split(['\\', '/']).filter(|part| !part.is_empty()) {
                    if !target.is_empty() {
                        target.push(u32::from('/'));
                    }
                    target.extend(part.chars().map(u32::from));
                }
            }
            Component::Normal(part) if !part.is_empty() => {
                if !target.is_empty() {
                    target.push(u32::from('/'));
                }
                push_surrogateescape_u32(part, target);
            }
            Component::ParentDir => {
                if !target.is_empty() {
                    target.push(u32::from('/'));
                }
                target.push(u32::from('.'));
                target.push(u32::from('.'));
            }
            Component::CurDir if target.is_empty() => {
                target.push(u32::from('.'));
            }
            _ => {}
        }
    }
    if let Some(name) = rel.file_name().or_else(|| path.file_name()) {
        push_surrogateescape_u32(name, name_buf);
    }
}

/// Extract lossless PEP 383 `(rel_segments, basename_opt)` preserving Unix `C:` directories.
pub(crate) fn path_to_u32_segments(
    path: &Path,
    base_root: Option<&Path>,
) -> (Vec<Vec<u32>>, Option<Vec<u32>>) {
    let rel = match base_root {
        Some(base) => path.strip_prefix(base).unwrap_or(path),
        None => path,
    };
    let mut segs = Vec::new();
    for comp in rel.components() {
        match comp {
            #[cfg(windows)]
            Component::Prefix(pfx) => {
                let raw = pfx.as_os_str().to_string_lossy();
                segs.extend(
                    raw.split(['\\', '/'])
                        .filter(|part| !part.is_empty())
                        .map(|part| part.chars().map(u32::from).collect()),
                );
            }
            Component::Normal(part) if !part.is_empty() => {
                segs.push(surrogateescape_codepoints(part, false));
            }
            Component::ParentDir => segs.push(vec![u32::from('.'), u32::from('.')]),
            Component::CurDir if segs.is_empty() => segs.push(vec![u32::from('.')]),
            _ => {}
        }
    }
    let name_cps = rel
        .file_name()
        .or_else(|| path.file_name())
        .map(|n| surrogateescape_codepoints(n, false))
        .filter(|v| !v.is_empty());
    (segs, name_cps)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn scratch_generation_wraps_and_resets_visited() {
        let mut scratch = NfaScratch::default();
        assert_eq!(scratch.next_stamp(3), 1);
        scratch.visited[0] = 1;
        scratch.stamp = u32::MAX;
        assert_eq!(scratch.next_stamp(3), 1);
        assert_eq!(scratch.visited, vec![0, 0, 0]);

        let mut buf = Vec::new();
        assert!(encode_normalized_rel_u32(
            Path::new("a/b/../c"),
            false,
            &mut buf
        ));
        let expected: Vec<u32> = "a/c".chars().map(u32::from).collect();
        assert_eq!(buf, expected);
        assert!(!encode_normalized_rel_u32(
            Path::new("a/.."),
            false,
            &mut buf
        ));

        let mut target = Vec::new();
        let mut name = Vec::new();
        encode_pattern_path_u32(Path::new("./../leaf.py"), None, &mut target, &mut name);
        let exp_pat: Vec<u32> = "./../leaf.py".chars().map(u32::from).collect();
        assert_eq!(target, exp_pat);
        assert_eq!(name, "leaf.py".chars().map(u32::from).collect::<Vec<_>>());
        encode_pattern_path_u32(Path::new("../leaf.py"), None, &mut target, &mut name);
        assert_eq!(
            target,
            "../leaf.py".chars().map(u32::from).collect::<Vec<_>>()
        );
        encode_pattern_path_u32(Path::new("/"), None, &mut target, &mut name);
        assert!(target.is_empty() && name.is_empty());

        #[cfg(unix)]
        {
            use std::os::unix::ffi::OsStrExt;
            let non_utf8 = OsStr::from_bytes(b"pre\xffpost");
            buf.clear();
            push_surrogateescape_u32(non_utf8, &mut buf);
            assert!(buf.contains(&0xDCFF));
            assert_eq!(
                crate::walker_types::cmp_surrogateescape_osstr(non_utf8, OsStr::new("z")),
                std::cmp::Ordering::Less
            );
        }
        #[cfg(windows)]
        {
            use std::os::windows::ffi::OsStringExt;
            let unpaired = std::ffi::OsString::from_wide(&[u16::from(b'a'), 0xD800]);
            buf.clear();
            push_surrogateescape_u32(&unpaired, &mut buf);
            assert_eq!(buf, vec![u32::from('a'), 0xD800]);
            encode_pattern_path_u32(Path::new(r"C:\abs\leaf.py"), None, &mut target, &mut name);
            assert!(!target.is_empty());
            encode_pattern_path_u32(
                Path::new(r"\\server\share\leaf.py"),
                None,
                &mut target,
                &mut name,
            );
            assert!(target.contains(&u32::from('/')));
        }
    }
}
