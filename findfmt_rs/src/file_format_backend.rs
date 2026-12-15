//! Optional `file-format` deep container & magic-signature backend (#812).
//!
//! Uses zero-dependency `file-format` (`MIT OR Apache-2.0`, `#![forbid(unsafe_code)]`) with
//! curated container readers (`reader-cfb`, `reader-ebml`, `reader-exe`, `reader-mp4`,
//! `reader-pdf`, `reader-txt`, `reader-xml`, `reader-zip`) while preserving non-blocking
//! `O_NONBLOCK` + `fstat` regular-file verification before seeking or reading streams.

use std::fs::Metadata;
use std::path::Path;

/// Outcome of scanning a filesystem path via `file-format` with `O_NONBLOCK` + `fstat` safety.
#[derive(Debug)]
pub enum FileFormatPathScan {
    /// Target path opened as a non-regular entry (directory, FIFO, socket, or device).
    NonRegular(Metadata),
    /// Regular file matched a specific format `(mime_type, extension)`.
    Matched(String, String),
    /// Missing/unreadable path or generic catch-all (`application/octet-stream`, `text/plain`, empty).
    Unmatched,
}

/// Return `true` when the `classifier-file-format` Cargo feature is compiled into this build.
#[must_use]
pub const fn is_file_format_compiled() -> bool {
    cfg!(feature = "classifier-file-format")
}

/// Return `"active"` when `classifier-file-format` is compiled in, else `"not_compiled"`.
#[must_use]
pub const fn file_format_status_code() -> &'static str {
    if is_file_format_compiled() {
        "active"
    } else {
        "not_compiled"
    }
}

#[cfg(not(feature = "classifier-file-format"))]
mod imp {
    use std::path::Path;

    use super::FileFormatPathScan;

    pub(super) const fn classify_buffer(_buffer: &[u8]) -> Option<(String, String)> {
        None
    }

    pub(super) const fn scan_path(_path: &Path) -> FileFormatPathScan {
        FileFormatPathScan::Unmatched
    }

    pub(super) const fn scan_path_with_header(
        _path: &Path,
        _header_limit: usize,
        _follow_symlinks: bool,
    ) -> (FileFormatPathScan, Option<Vec<u8>>) {
        (FileFormatPathScan::Unmatched, None)
    }
}

#[cfg(feature = "classifier-file-format")]
mod imp {
    use std::io::{Cursor, Read, Seek, SeekFrom};
    use std::path::Path;

    use file_format::FileFormat;

    use super::FileFormatPathScan;
    use crate::header::{open_regular_nonblocking_opt, read_bounded_sized};
    use crate::zip_safety::{ZipPrecheck, precheck_zip_mimetype};

    fn map_detected_format(fmt: FileFormat) -> Option<(String, String)> {
        if matches!(
            fmt,
            FileFormat::ArbitraryBinaryData | FileFormat::Empty | FileFormat::PlainText
        ) {
            return None;
        }
        Some((fmt.media_type().to_owned(), fmt.extension().to_owned()))
    }

    fn classify_seekable_reader<R: Read + Seek>(
        mut reader: R,
        stream_len: u64,
    ) -> Option<(String, String)> {
        match precheck_zip_mimetype(&mut reader, stream_len) {
            ZipPrecheck::CorruptMimetype => None,
            ZipPrecheck::OversizedGenericZip => {
                Some(("application/zip".to_owned(), "zip".to_owned()))
            }
            ZipPrecheck::Proceed => FileFormat::from_reader(reader)
                .ok()
                .and_then(map_detected_format),
        }
    }

    pub(super) fn classify_buffer(buffer: &[u8]) -> Option<(String, String)> {
        if buffer.is_empty() {
            return None;
        }
        let len = u64::try_from(buffer.len()).unwrap_or(u64::MAX);
        classify_seekable_reader(Cursor::new(buffer), len)
    }

    pub(super) fn scan_path(path: &Path) -> FileFormatPathScan {
        scan_path_with_header(path, 0, true).0
    }

    pub(super) fn scan_path_with_header(
        path: &Path,
        header_limit: usize,
        follow_symlinks: bool,
    ) -> (FileFormatPathScan, Option<Vec<u8>>) {
        let Some((maybe_file, meta)) = open_regular_nonblocking_opt(path, follow_symlinks) else {
            return (FileFormatPathScan::Unmatched, None);
        };
        let Some(mut file) = maybe_file else {
            return (FileFormatPathScan::NonRegular(meta), None);
        };
        if let Some((mime, ext)) = classify_seekable_reader(&mut file, meta.len()) {
            (FileFormatPathScan::Matched(mime, ext), None)
        } else {
            let header = if header_limit > 0 && file.seek(SeekFrom::Start(0)).is_ok() {
                read_bounded_sized(&mut file, meta.len(), header_limit)
            } else {
                None
            };
            (FileFormatPathScan::Unmatched, header)
        }
    }
}

/// Classify an in-memory byte slice via `file-format`, returning `(mime_type, extension)` (#812).
///
/// Returns `None` when `classifier-file-format` is disabled, `buffer` is empty, or detection
/// resolves only to generic `application/octet-stream`, `text/plain`, or `inode/x-empty`.
#[must_use]
pub fn classify_file_format_buffer(buffer: &[u8]) -> Option<(String, String)> {
    imp::classify_buffer(buffer)
}

/// Classify a filesystem path via `file-format` after `O_NONBLOCK` + `fstat` regular-file checks (#812).
///
/// Follows symbolic links (`follow_symlinks = true`), never blocks on FIFOs, named pipes, sockets,
/// or character devices, and returns `None` when `classifier-file-format` is disabled, `path` is
/// not a regular file, or detection resolves only to generic `application/octet-stream`,
/// `text/plain`, or `inode/x-empty`.
#[must_use]
pub fn classify_file_format_path(path: &Path) -> Option<(String, String)> {
    match imp::scan_path(path) {
        FileFormatPathScan::Matched(mime, ext) => Some((mime, ext)),
        FileFormatPathScan::NonRegular(_) | FileFormatPathScan::Unmatched => None,
    }
}

/// Scan `path` via `file-format` (following symlinks) with `O_NONBLOCK` + `fstat` metadata reporting.
#[must_use]
pub fn scan_file_format_path(path: &Path) -> FileFormatPathScan {
    imp::scan_path(path)
}

/// Scan `path` via `file-format`, honoring `follow_symlinks` (`O_NOFOLLOW` on Unix when `false`)
/// and capturing up to `header_limit` leading bytes when unmatched.
pub(crate) fn scan_file_format_path_with_header(
    path: &Path,
    header_limit: usize,
    follow_symlinks: bool,
) -> (FileFormatPathScan, Option<Vec<u8>>) {
    imp::scan_path_with_header(path, header_limit, follow_symlinks)
}

#[cfg(test)]
#[path = "file_format_backend_tests.rs"]
mod tests;
