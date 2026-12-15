//! Non-blocking header inspection and binary-vs-text byte detection (#583).

#[cfg(not(unix))]
use std::fs;
use std::fs::{File, Metadata, OpenOptions};
use std::io::{self, Read};
use std::path::Path;

/// Maximum header bytes read per regular file (`src/findfmt/classifier.py` parity).
pub const MAX_HEADER_BYTES: usize = 2048;

/// Maximum header bytes read for `infer` magic-signature matching (`FILETYPE_HEADER_BYTES` parity, #811).
pub const INFER_HEADER_BYTES: usize = 8192;

/// Maximum header bytes read for `mimetype-detector` tree matching (`READ_LIMIT` parity, #812).
pub const MIMETYPE_DETECTOR_HEADER_BYTES: usize = 3072;

/// Maximum prefix bytes inspected for libmagic-style binary vs. text detection.
pub const TEXT_CHECK_BYTES: usize = 1024;

/// Maximum bytes read for ignore specification files (`.gitignore`, `.dockerignore`, `package.json`).
pub const MAX_IGNORE_FILE_BYTES: usize = 4 * 1024 * 1024;

/// Maximum bytes read for `.git` `gitdir:` pointer and linked-worktree `commondir` files.
pub const MAX_GIT_POINTER_BYTES: usize = 64 * 1024;

/// Result of opening a candidate file and inspecting its file-descriptor metadata.
#[derive(Debug)]
pub struct HeaderInspection {
    /// Bytes read from the start of the file (empty when non-regular).
    pub buffer: Vec<u8>,
    /// File-descriptor `fstat` metadata when `open` and `metadata()` succeeded.
    pub opened_meta: Option<Metadata>,
}

/// Open `path` without blocking on FIFOs/pipes (following symlinks) and verify regular-file metadata.
///
/// Follows symbolic links (`follow_symlinks = true`); internal callers that must avoid following
/// symlinks use `open_regular_nonblocking_opt(path, false)` (`O_NOFOLLOW` on Unix).
/// Returns `Some((Some(file), meta))` when `path` is a regular file (`is_file()`),
/// `Some((None, meta))` when `path` exists as a non-regular entry (directory, FIFO, device),
/// or `None` when opening or stating `path` fails.
#[must_use]
pub fn open_regular_nonblocking(path: &Path) -> Option<(Option<File>, Metadata)> {
    open_regular_with_hook_opt(path, true, || {})
}

/// Open `path` without blocking on FIFOs/pipes, applying `O_NOFOLLOW` on Unix when `!follow_symlinks`.
#[must_use]
pub(crate) fn open_regular_nonblocking_opt(
    path: &Path,
    follow_symlinks: bool,
) -> Option<(Option<File>, Metadata)> {
    open_regular_with_hook_opt(path, follow_symlinks, || {})
}

pub(crate) fn inspect_regular_handle(file: File) -> Option<(Option<File>, Metadata)> {
    let meta = file.metadata().ok()?;
    let regular_file = meta.file_type().is_file().then_some(file);
    Some((regular_file, meta))
}

pub(crate) fn open_regular_with_hook_opt<F>(
    path: &Path,
    follow_symlinks: bool,
    before_open: F,
) -> Option<(Option<File>, Metadata)>
where
    F: FnOnce(),
{
    before_open();
    #[cfg(unix)]
    {
        use std::os::unix::fs::OpenOptionsExt;

        let flags = if follow_symlinks {
            libc::O_NONBLOCK
        } else {
            libc::O_NONBLOCK | libc::O_NOFOLLOW
        };
        let file = OpenOptions::new()
            .read(true)
            .custom_flags(flags)
            .open(path)
            .ok()?;
        inspect_regular_handle(file)
    }
    #[cfg(not(unix))]
    {
        let target_meta = if follow_symlinks {
            fs::metadata(path).ok()?
        } else {
            fs::symlink_metadata(path).ok()?
        };
        if !target_meta.file_type().is_file() {
            return Some((None, target_meta));
        }
        let file = OpenOptions::new().read(true).open(path).ok()?;
        inspect_regular_handle(file)
    }
}

/// Read up to `max_bytes` from `path` without blocking on FIFOs, sockets, or devices.
///
/// Follows symbolic links (`follow_symlinks = true`); opens with `O_NONBLOCK` on Unix and
/// verifies `meta.file_type().is_file()` via `fstat` on the open descriptor before reading any
/// bytes, preventing TOCTOU FIFO/named-pipe swap hangs (#363, #583). Internal callers needing
/// `O_NOFOLLOW` use `read_header_nonblocking_opt(path, max_bytes, false)`.
#[must_use]
pub fn read_header_nonblocking(path: &Path, max_bytes: usize) -> Option<HeaderInspection> {
    read_header_with_hook(path, max_bytes, || {})
}

/// Read up to `max_bytes` from `path` honoring `follow_symlinks` (`O_NOFOLLOW` when `false`).
#[must_use]
pub(crate) fn read_header_nonblocking_opt(
    path: &Path,
    max_bytes: usize,
    follow_symlinks: bool,
) -> Option<HeaderInspection> {
    read_header_with_hook_opt(path, max_bytes, follow_symlinks, || {})
}

/// Read an entire regular file non-blocking up to `max_bytes`, returning `None` if non-regular or larger.
#[must_use]
pub(crate) fn read_regular_file_bounded(path: &Path, max_bytes: usize) -> Option<Vec<u8>> {
    let (maybe_file, meta) = open_regular_nonblocking_opt(path, true)?;
    let mut file = maybe_file?;
    if meta.len() > u64::try_from(max_bytes).unwrap_or(u64::MAX) {
        return None;
    }
    let buf = read_bounded_chunked(&mut file, max_bytes.saturating_add(1))?;
    (buf.len() <= max_bytes).then_some(buf)
}

pub(crate) fn read_bounded_chunked<R: Read>(reader: &mut R, max_bytes: usize) -> Option<Vec<u8>> {
    let mut out = Vec::new();
    let mut chunk = [0_u8; 8192];
    while out.len() < max_bytes {
        let want = (max_bytes - out.len()).min(chunk.len());
        match reader.read(&mut chunk[..want]) {
            Ok(0) => break,
            Ok(n) => out.extend_from_slice(&chunk[..n]),
            Err(err) if err.kind() == io::ErrorKind::Interrupted => {}
            Err(err) if err.kind() == io::ErrorKind::WouldBlock => break,
            Err(_) => return None,
        }
    }
    Some(out)
}

/// Testable variant of [`read_header_nonblocking`] allowing a pre-open hook to simulate TOCTOU swaps.
///
/// Follows symbolic links (`follow_symlinks = true`) just like [`read_header_nonblocking`].
pub fn read_header_with_hook<F>(
    path: &Path,
    max_bytes: usize,
    before_open: F,
) -> Option<HeaderInspection>
where
    F: FnOnce(),
{
    read_header_with_hook_opt(path, max_bytes, true, before_open)
}

fn read_header_with_hook_opt<F>(
    path: &Path,
    max_bytes: usize,
    follow_symlinks: bool,
    before_open: F,
) -> Option<HeaderInspection>
where
    F: FnOnce(),
{
    let (maybe_file, meta) = open_regular_with_hook_opt(path, follow_symlinks, before_open)?;
    let buffer = match maybe_file {
        Some(mut file) => read_bounded_sized(&mut file, meta.len(), max_bytes)?,
        None => Vec::new(),
    };
    Some(HeaderInspection {
        buffer,
        opened_meta: Some(meta),
    })
}

/// Fused Unix `open(O_NONBLOCK | O_NOFOLLOW)` + `fstat` + bounded read for known `DT_REG` entries.
#[cfg(unix)]
pub(crate) fn read_regular_nofollow_nonblocking(
    path: &Path,
    max_bytes: usize,
) -> Result<(Option<Vec<u8>>, Metadata), io::Error> {
    use std::os::unix::fs::OpenOptionsExt;

    let mut file = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NONBLOCK | libc::O_NOFOLLOW)
        .open(path)?;
    let meta = file.metadata()?;
    if !meta.file_type().is_file() {
        return Ok((None, meta));
    }
    let buf = read_bounded_sized(&mut file, meta.len(), max_bytes);
    Ok((buf, meta))
}

pub(crate) fn read_bounded_sized<R: Read>(
    reader: &mut R,
    file_len: u64,
    max_bytes: usize,
) -> Option<Vec<u8>> {
    let target = match usize::try_from(file_len) {
        Ok(len) if len > 0 && len < max_bytes => len,
        _ => max_bytes,
    };
    read_bounded_nonblocking(reader, target)
}

pub(crate) fn read_bounded_nonblocking<R: Read>(
    reader: &mut R,
    max_bytes: usize,
) -> Option<Vec<u8>> {
    let mut buffer = vec![0_u8; max_bytes];
    let mut total = 0_usize;
    while total < max_bytes {
        match reader.read(&mut buffer[total..]) {
            Ok(0) => break,
            Ok(n) => total += n,
            Err(err) if err.kind() == io::ErrorKind::Interrupted => {}
            Err(err) if err.kind() == io::ErrorKind::WouldBlock => break,
            Err(_) => return None,
        }
    }
    buffer.truncate(total);
    Some(buffer)
}

/// Return `true` when the first `1024` bytes of `buffer` contain only `identify` text bytes.
///
/// Matches `identify.identify.is_text`: allowed bytes are `{7..=13, 27, 0x20..=0x7E, 0x80..=0xFF}`.
#[must_use]
pub fn is_text_buffer(buffer: &[u8]) -> bool {
    let limit = buffer.len().min(TEXT_CHECK_BYTES);
    buffer[..limit]
        .iter()
        .all(|&b| matches!(b, 7..=13 | 27 | 0x20..=0x7E | 0x80..=0xFF))
}

/// OLE2 / Compound File Binary (`CFBF`) 8-byte envelope header (`\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1`).
const OLE2_MAGIC: &[u8] = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1";

/// Return `true` when `buffer` begins with a Zstandard skippable frame header whose
/// declared payload extends beyond `buffer` (avoiding 32-bit `usize` addition overflow
/// inside `infer`'s skippable-frame offset calculation).
#[must_use]
fn has_truncated_zstd_skippable_frame(buffer: &[u8]) -> bool {
    if buffer.len() < 8 || !matches!(buffer[0], 0x50..=0x5F) || &buffer[1..4] != b"\x2A\x4D\x18" {
        return false;
    }
    let frame_size = u64::from(u32::from_le_bytes([
        buffer[4], buffer[5], buffer[6], buffer[7],
    ]));
    let buf_len = u64::try_from(buffer.len()).unwrap_or(u64::MAX);
    8_u64.saturating_add(frame_size) >= buf_len
}

/// Match leading magic-number bytes via `infer`, returning `(mime_type, extension)` (#811).
///
/// Excludes `infer`'s naive two-byte `#!` -> `text/x-shellscript` (`sh`) rule, `no_std`
/// 8-byte `OLE2` -> `application/msword` (`doc`) catch-all, and truncated Zstandard skippable
/// frames so non-shell `#!` scripts, `.xls`/`.ppt`/`.msi` compound documents, and malformed
/// frames are never mislabeled or overflow-prone and fall through cleanly to downstream stages
/// (`infer,identify` / `puremagic`).
#[must_use]
pub fn infer_magic_signature(buffer: &[u8]) -> Option<(&'static str, &'static str)> {
    if buffer.starts_with(OLE2_MAGIC) || has_truncated_zstd_skippable_frame(buffer) {
        return None;
    }
    let kind = infer::get(buffer).filter(|k| k.mime_type() != "text/x-shellscript")?;
    Some((kind.mime_type(), kind.extension()))
}

#[cfg(test)]
#[path = "header_tests.rs"]
mod tests;

#[cfg(test)]
#[path = "infer_tests.rs"]
mod infer_tests;
