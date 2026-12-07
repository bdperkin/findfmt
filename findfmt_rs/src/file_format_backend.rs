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
}

#[cfg(feature = "classifier-file-format")]
mod imp {
    use std::io::{Cursor, Read, Seek};
    use std::path::Path;

    use file_format::FileFormat;

    use super::FileFormatPathScan;
    use crate::header::open_regular_nonblocking;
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
        let Some((maybe_file, meta)) = open_regular_nonblocking(path) else {
            return FileFormatPathScan::Unmatched;
        };
        let Some(file) = maybe_file else {
            return FileFormatPathScan::NonRegular(meta);
        };
        match classify_seekable_reader(file, meta.len()) {
            Some((mime, ext)) => FileFormatPathScan::Matched(mime, ext),
            None => FileFormatPathScan::Unmatched,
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
/// Never blocks on FIFOs, named pipes, sockets, or character devices, and returns `None` when
/// `classifier-file-format` is disabled, `path` is not a regular file, or detection resolves only
/// to generic `application/octet-stream`, `text/plain`, or `inode/x-empty`.
#[must_use]
pub fn classify_file_format_path(path: &Path) -> Option<(String, String)> {
    match imp::scan_path(path) {
        FileFormatPathScan::Matched(mime, ext) => Some((mime, ext)),
        FileFormatPathScan::NonRegular(_) | FileFormatPathScan::Unmatched => None,
    }
}

/// Scan `path` via `file-format` with `O_NONBLOCK` + `fstat` regular-file metadata reporting.
#[must_use]
pub fn scan_file_format_path(path: &Path) -> FileFormatPathScan {
    imp::scan_path(path)
}

#[cfg(test)]
#[path = "file_format_backend_tests.rs"]
mod tests;
