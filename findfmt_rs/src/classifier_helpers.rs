//! Header cache, shebang, and tag classification helpers for `classifier` (#583, #588).

use std::collections::BTreeSet;
use std::fs;
use std::path::Path;

use crate::classifier::RawClassifyInput;
pub use crate::classifier_stat::SymlinkState;
#[cfg(unix)]
use crate::classifier_stat::{FusedOpenOutcome, try_fused_unix_regular_open};
pub(crate) use crate::classifier_stat::{
    check_executable, read_regular_header_bounded, resolve_entry_stat,
};
use crate::header::is_text_buffer;
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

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
    is_executable: bool,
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
    let mut name_tags = registry.tags_from_filename(filename);
    if lst.file_type().is_file() && (name_tags.contains("text") || name_tags.contains("binary")) {
        name_tags.insert("file".to_owned());
        name_tags.insert(if is_executable {
            "executable".to_owned()
        } else {
            "non-executable".to_owned()
        });
    }
    name_tags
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
        Self::from_input_with_fused_open(input, false, 0, pathext_upper)
    }

    pub(crate) fn from_input_with_fused_open(
        input: &RawClassifyInput,
        try_fused_open: bool,
        header_limit: usize,
        pathext_upper: Option<&[String]>,
    ) -> Self {
        #[cfg(unix)]
        if try_fused_open && input.pre_stat.is_none() {
            match try_fused_unix_regular_open(&input.path, header_limit) {
                FusedOpenOutcome::Opened {
                    is_file,
                    size_bytes,
                    raw,
                    header,
                } => {
                    let is_executable =
                        check_executable(&input.filename, true, None, Some(&raw), pathext_upper);
                    return Self {
                        exists: true,
                        is_file,
                        is_executable,
                        size_bytes,
                        raw_stat: Some(raw),
                        symlink: SymlinkState::NotSymlink,
                        header_cache: header.map_or(HeaderCache::Skipped, HeaderCache::Loaded),
                    };
                }
                FusedOpenOutcome::Fallback { perm_denied } => {
                    let mut fallback = Self::from_stat_only(input, pathext_upper);
                    if perm_denied {
                        fallback.header_cache = HeaderCache::Skipped;
                    }
                    return fallback;
                }
            }
        }
        #[cfg(not(unix))]
        let _ = (try_fused_open, header_limit);
        Self::from_stat_only(input, pathext_upper)
    }

    fn from_stat_only(input: &RawClassifyInput, pathext_upper: Option<&[String]>) -> Self {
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

    pub(crate) fn seed_header(&mut self, buf: Vec<u8>) {
        if matches!(self.header_cache, HeaderCache::Unloaded) {
            self.header_cache = HeaderCache::Loaded(buf);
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
                let maybe_buf = read_regular_header_bounded(
                    &input.path,
                    max_bytes,
                    input.follow_symlinks,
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
                match maybe_buf {
                    Some(buf) => HeaderCache::Loaded(buf),
                    None => HeaderCache::Skipped,
                }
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

pub(crate) fn insert_extension_tags(tags: &mut BTreeSet<String>, ext: &str) {
    let clean_ext = ext.trim().trim_start_matches('.').to_ascii_lowercase();
    if !clean_ext.is_empty() {
        if let Some((_, tail)) = clean_ext.rsplit_once('.')
            && !tail.is_empty()
        {
            tags.insert(tail.to_owned());
        }
        tags.insert(clean_ext);
    }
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
    insert_extension_tags(&mut tags, ext);
    tags.insert(format!("mime:{lowered}"));
    tags.insert(lowered.split('/').next().unwrap_or(&lowered).to_owned());
    (tags, None, Some(mt.to_owned()))
}
