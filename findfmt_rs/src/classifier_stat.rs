//! Entry stat, symlink resolution, executable checks, and bounded header reads (#583, #588).

use std::fs;
use std::path::{Path, PathBuf};

use crate::classifier::RawClassifyInput;
use crate::header::read_header_nonblocking_opt;
#[cfg(unix)]
use crate::header::read_regular_nofollow_nonblocking;
use crate::metadata::RawStat;

/// Symbolic link status and optional target path for a classified entry.
#[derive(Clone, Debug, Default, Eq, PartialEq)]
pub enum SymlinkState {
    /// Entry is not a symbolic link.
    #[default]
    NotSymlink,
    /// Entry is a symbolic link with an optional `readlink` target path.
    Symlink(Option<PathBuf>),
}

impl SymlinkState {
    /// Return `true` when the entry is a symbolic link.
    #[must_use]
    pub const fn is_symlink(&self) -> bool {
        matches!(self, Self::Symlink(_))
    }

    /// Return the symbolic link target path when present.
    #[must_use]
    pub fn target(&self) -> Option<&Path> {
        match self {
            Self::NotSymlink => None,
            Self::Symlink(target) => target.as_deref(),
        }
    }
}

#[cfg(unix)]
pub(crate) fn inspect_unix_metadata(
    path: &Path,
    follow_symlinks: bool,
) -> (bool, bool, bool, u64, Option<RawStat>) {
    let Ok(lst) = fs::symlink_metadata(path) else {
        return (false, false, false, 0, None);
    };
    let is_symlink = lst.file_type().is_symlink();
    let effective_meta = if is_symlink && follow_symlinks {
        let Ok(st) = fs::metadata(path) else {
            return (is_symlink, false, false, 0, None);
        };
        st
    } else {
        lst
    };
    let raw = RawStat::from_std_metadata(&effective_meta);
    let is_file = raw.is_reg();
    let size = raw.size;
    (is_symlink, true, is_file, size, Some(raw))
}

pub(crate) fn resolve_entry_stat(
    input: &RawClassifyInput,
) -> (bool, bool, bool, u64, Option<RawStat>, SymlinkState) {
    let (is_symlink, exists, is_file, size_bytes, raw_stat) = if let Some(ref pre) = input.pre_stat
    {
        pre.clone()
    } else {
        #[cfg(unix)]
        {
            inspect_unix_metadata(&input.path, input.follow_symlinks)
        }
        #[cfg(not(unix))]
        {
            (false, false, false, 0, None)
        }
    };
    let symlink = if is_symlink {
        SymlinkState::Symlink(fs::read_link(&input.path).ok())
    } else {
        SymlinkState::NotSymlink
    };
    (is_symlink, exists, is_file, size_bytes, raw_stat, symlink)
}

pub(crate) fn check_executable(
    filename: &str,
    exists_and_followed: bool,
    shebang: Option<&str>,
    stat: Option<&RawStat>,
    pathext_upper: Option<&[String]>,
) -> bool {
    if !exists_and_followed {
        return false;
    }
    if let Some(exts) = pathext_upper {
        let upper_name = filename.to_uppercase();
        return exts.iter().any(|ext| upper_name.ends_with(ext.as_str())) || shebang.is_some();
    }
    stat.is_some_and(|st| (st.mode & 0o111) != 0)
}

#[cfg(unix)]
pub(crate) enum FusedOpenOutcome {
    Opened {
        is_file: bool,
        size_bytes: u64,
        raw: RawStat,
        header: Option<Vec<u8>>,
    },
    Fallback {
        perm_denied: bool,
    },
}

/// Attempt a fused Unix `open(O_NONBLOCK | O_NOFOLLOW)` + `fstat` + bounded read for `DT_REG`.
#[cfg(unix)]
pub(crate) fn try_fused_unix_regular_open(path: &Path, max_bytes: usize) -> FusedOpenOutcome {
    match read_regular_nofollow_nonblocking(path, max_bytes) {
        Ok((header, meta)) => {
            let raw = RawStat::from_std_metadata(&meta);
            let is_file = raw.is_reg();
            let size_bytes = raw.size;
            FusedOpenOutcome::Opened {
                is_file,
                size_bytes,
                raw,
                header,
            }
        }
        Err(err) => FusedOpenOutcome::Fallback {
            perm_denied: err.kind() == std::io::ErrorKind::PermissionDenied,
        },
    }
}

pub(crate) fn read_regular_header_bounded(
    path: &Path,
    max_bytes: usize,
    follow_symlinks: bool,
    is_file: &mut bool,
    size_bytes: &mut u64,
    raw_stat: &mut Option<RawStat>,
) -> Option<Vec<u8>> {
    let hdr = read_header_nonblocking_opt(path, max_bytes, follow_symlinks)?;
    if let Some(ref opened) = hdr.opened_meta
        && !opened.file_type().is_file()
    {
        *is_file = false;
        *size_bytes = opened.len();
        *raw_stat = Some(RawStat::from_std_metadata(opened));
        return None;
    }
    Some(hdr.buffer)
}
