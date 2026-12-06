//! Header, shebang, symlink, and tag classification helpers for `classifier` (#583, #588).

use std::collections::BTreeSet;
use std::fs;
use std::path::{Path, PathBuf};

use crate::classifier::RawClassifyInput;
use crate::header::{is_text_buffer, read_header_nonblocking};
use crate::metadata::RawStat;
use crate::shebang::{extract_shebang_from_buffer, parse_shebang_tokens};
use crate::tags::TagRegistry;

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

pub(crate) fn identify_tags_from_buffer(
    filename: &str,
    buffer: &[u8],
    is_executable: bool,
    parsed_shebang: &[String],
    registry: &TagRegistry,
) -> BTreeSet<String> {
    let mut tags = BTreeSet::new();
    tags.insert("file".to_owned());
    tags.insert(if is_executable {
        "executable".to_owned()
    } else {
        "non-executable".to_owned()
    });

    let name_tags = registry.tags_from_filename(filename);
    if !name_tags.is_empty() {
        tags.extend(name_tags);
    } else if is_executable
        && buffer.starts_with(b"#!")
        && let Some(first_interp) = parsed_shebang.first()
    {
        tags.extend(registry.tags_from_interpreter(first_interp));
    }

    if !tags.contains("text") && !tags.contains("binary") {
        tags.insert(if is_text_buffer(buffer) {
            "text".to_owned()
        } else {
            "binary".to_owned()
        });
    }
    tags
}

pub(crate) fn identify_tags_without_buffer(
    path: &Path,
    filename: &str,
    exists: bool,
    is_regular_or_symlink: bool,
    registry: &TagRegistry,
) -> BTreeSet<String> {
    if !exists || !is_regular_or_symlink {
        return registry.tags_from_filename(filename);
    }
    let Ok(lst) = fs::symlink_metadata(path) else {
        return registry.tags_from_filename(filename);
    };
    if lst.file_type().is_dir() {
        return BTreeSet::from(["directory".to_owned()]);
    }
    if lst.file_type().is_symlink() {
        return BTreeSet::from(["symlink".to_owned()]);
    }
    #[cfg(unix)]
    {
        use std::os::unix::fs::FileTypeExt;
        if lst.file_type().is_socket() {
            return BTreeSet::from(["socket".to_owned()]);
        }
    }
    registry.tags_from_filename(filename)
}

pub(crate) fn read_regular_header_bounded(
    path: &Path,
    max_bytes: usize,
    is_file: &mut bool,
    size_bytes: &mut u64,
    raw_stat: &mut Option<RawStat>,
) -> Vec<u8> {
    match read_header_nonblocking(path, max_bytes) {
        Some(hdr) => {
            if let Some(ref opened) = hdr.opened_meta
                && !opened.file_type().is_file()
            {
                *is_file = false;
                *size_bytes = opened.len();
                *raw_stat = Some(RawStat::from_std_metadata(opened));
            }
            hdr.buffer
        }
        None => Vec::new(),
    }
}

pub(crate) enum HeaderCache {
    Unloaded,
    Skipped,
    Loaded(Vec<u8>),
}

pub(crate) struct ChainEntryState {
    pub(crate) exists: bool,
    pub(crate) is_file: bool,
    pub(crate) is_executable: bool,
    pub(crate) size_bytes: u64,
    pub(crate) raw_stat: Option<RawStat>,
    pub(crate) symlink: SymlinkState,
    header_cache: HeaderCache,
}

impl ChainEntryState {
    pub(crate) fn from_input(input: &RawClassifyInput, pathext_upper: Option<&[String]>) -> Self {
        let (_is_symlink, exists, is_file, size_bytes, raw_stat, symlink) =
            resolve_entry_stat(input);
        let follow_target = !symlink.is_symlink() || input.follow_symlinks;
        let is_executable = check_executable(
            &input.filename,
            exists && follow_target,
            None,
            raw_stat.as_ref(),
            pathext_upper,
        );
        Self {
            exists,
            is_file,
            is_executable,
            size_bytes,
            raw_stat,
            symlink,
            header_cache: HeaderCache::Unloaded,
        }
    }

    pub(crate) const fn follow_target(&self, input: &RawClassifyInput) -> bool {
        !self.symlink.is_symlink() || input.follow_symlinks
    }

    pub(crate) fn ensure_header(
        &mut self,
        max_bytes: usize,
        input: &RawClassifyInput,
        pathext_upper: Option<&[String]>,
    ) {
        if matches!(self.header_cache, HeaderCache::Unloaded) {
            self.header_cache = if self.exists && self.is_file && self.follow_target(input) {
                let buf = read_regular_header_bounded(
                    &input.path,
                    max_bytes,
                    &mut self.is_file,
                    &mut self.size_bytes,
                    &mut self.raw_stat,
                );
                if !self.is_file {
                    self.is_executable = check_executable(
                        &input.filename,
                        false,
                        None,
                        self.raw_stat.as_ref(),
                        pathext_upper,
                    );
                }
                HeaderCache::Loaded(buf)
            } else {
                HeaderCache::Skipped
            };
        }
    }

    pub(crate) fn header_bytes(&self) -> Option<&[u8]> {
        match self.header_cache {
            HeaderCache::Loaded(ref buf) => Some(buf.as_slice()),
            HeaderCache::Unloaded | HeaderCache::Skipped => None,
        }
    }
}

pub(crate) fn extract_shebang_info(
    buffer: &[u8],
    registry: &TagRegistry,
) -> (Option<String>, Vec<String>, BTreeSet<String>) {
    let Some(raw_sb) = extract_shebang_from_buffer(buffer) else {
        return (None, Vec::new(), BTreeSet::new());
    };
    let parts = parse_shebang_tokens(buffer);
    let mut sb_tags = BTreeSet::new();
    for part in &parts {
        sb_tags.extend(registry.tags_from_interpreter(part));
    }
    (Some(raw_sb), parts, sb_tags)
}

pub(crate) fn augment_symlink_and_mime_tags(
    tags: &mut BTreeSet<String>,
    input: &RawClassifyInput,
    symlink: &SymlinkState,
    is_executable: bool,
    has_pathext: bool,
    mime_type: Option<&str>,
    registry: &TagRegistry,
) {
    if symlink.is_symlink() {
        tags.insert("symlink".to_owned());
        tags.extend(registry.tags_from_filename(&input.filename));
        if input.follow_symlinks
            && let Some(target_name) = symlink.target().and_then(Path::file_name)
        {
            tags.extend(registry.tags_from_filename(&target_name.to_string_lossy()));
        }
    }
    if has_pathext {
        if is_executable {
            tags.remove("non-executable");
            tags.insert("executable".to_owned());
        } else {
            tags.remove("executable");
            tags.insert("non-executable".to_owned());
        }
    }
    if let Some(mt) = mime_type {
        let lowered = mt.trim().to_ascii_lowercase();
        tags.insert(format!("mime:{lowered}"));
        let primary = lowered.split('/').next().unwrap_or(&lowered);
        tags.insert(primary.to_owned());
    }
}

pub(crate) fn structural_tags_nogil(
    exists_and_file: bool,
    symlink: &SymlinkState,
    is_executable: bool,
    has_pathext: bool,
) -> BTreeSet<String> {
    let mut tags = BTreeSet::new();
    if exists_and_file {
        tags.insert("file".to_owned());
        tags.insert(if is_executable {
            "executable".to_owned()
        } else {
            "non-executable".to_owned()
        });
    }
    if symlink.is_symlink() {
        tags.insert("symlink".to_owned());
    }
    if has_pathext {
        if is_executable {
            tags.remove("non-executable");
            tags.insert("executable".to_owned());
        } else {
            tags.remove("executable");
            tags.insert("non-executable".to_owned());
        }
    }
    tags
}

pub(crate) fn mime_stage_outcome(
    mt: &str,
    exists_and_file: bool,
    symlink: &SymlinkState,
    is_executable: bool,
    has_pathext: bool,
) -> (BTreeSet<String>, Option<String>, Option<String>) {
    let mut tags = structural_tags_nogil(exists_and_file, symlink, is_executable, has_pathext);
    let lowered = mt.trim().to_ascii_lowercase();
    tags.insert(format!("mime:{lowered}"));
    tags.insert(lowered.split('/').next().unwrap_or(&lowered).to_owned());
    (tags, None, Some(mt.to_owned()))
}

pub(crate) fn infer_stage_outcome(
    mt: &str,
    ext: &str,
    exists_and_file: bool,
    symlink: &SymlinkState,
    is_executable: bool,
    has_pathext: bool,
) -> (BTreeSet<String>, Option<String>, Option<String>) {
    let mut tags = structural_tags_nogil(exists_and_file, symlink, is_executable, has_pathext);
    let lowered = mt.trim().to_ascii_lowercase();
    tags.insert(if lowered.starts_with("text/") {
        "text".to_owned()
    } else {
        "binary".to_owned()
    });
    let clean_ext = ext.trim().to_ascii_lowercase();
    if !clean_ext.is_empty() {
        tags.insert(clean_ext);
    }
    tags.insert(format!("mime:{lowered}"));
    tags.insert(lowered.split('/').next().unwrap_or(&lowered).to_owned());
    (tags, None, Some(mt.to_owned()))
}
