//! `PyO3` `#[pyfunction]` wrappers for individual Rust classifier backends (#810-#814).

use std::path::{Path, PathBuf};

use pyo3::prelude::*;
use pyo3::types::PyString;

use crate::file_format_backend::{
    classify_file_format_buffer, classify_file_format_path, file_format_status_code,
};
use crate::magika_backend::{
    MagikaMatch, MagikaPyTuple, classify_magika_buffer, classify_magika_path,
    classify_magika_paths_batch, magika_status_code,
};
use crate::mimetype_detector_backend::{
    classify_mimetype_detector_buffer, mimetype_detector_status_code,
};
use crate::py_paths::{get_handles, py_path_to_pathbuf};
use crate::{header, mime, tree_magic};

/// Return a deterministic static MIME type from `path`'s extension via `mime_guess` (#810).
///
/// Args:
///     `path`: Path string (including PEP 383 surrogate-escaped strings) matched without disk I/O.
///
/// Returns:
///     Static MIME type string (`type/subtype`) when recognized, or `None`.
#[pyfunction]
pub(crate) fn guess_mime_rs(path: &Bound<'_, PyString>) -> Option<&'static str> {
    mime::guess_static_mime_type(&path.to_string_lossy())
}

/// Match leading magic-number bytes via `infer` with the GIL released (#811).
///
/// Excludes `infer`'s two-byte `#!` (`text/x-shellscript`), 8-byte `OLE2`
/// (`\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1`), and truncated Zstandard skippable-frame catch-alls,
/// returning `None` for each.
///
/// Args:
///     `data`: Raw header byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, extension)` tuple when a signature matches, or `None`.
#[pyfunction]
pub(crate) fn infer_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<(&'static str, &'static str)> {
    py.detach(|| header::infer_magic_signature(data))
}

/// Inspect compile-time availability of the optional `file_format` backend (#812).
///
/// Returns:
///     `"active"` when Cargo feature `classifier-file-format` is compiled in, else `"not_compiled"`.
#[pyfunction]
pub(crate) fn file_format_status_rs() -> &'static str {
    file_format_status_code()
}

/// Match an in-memory byte slice via `file-format` with the GIL released (#812).
///
/// Args:
///     `data`: Raw byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, extension)` tuple when a specific format matches, or `None` when empty,
///     uncompiled, or resolved only to `text/plain`, `application/octet-stream`, or `inode/x-empty`.
#[pyfunction]
pub(crate) fn file_format_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<(String, String)> {
    py.detach(|| classify_file_format_buffer(data))
}

/// Inspect a filesystem path via `file-format` with `O_NONBLOCK` + `fstat` safety (#812).
///
/// Releases the GIL during inspection and follows symbolic links (`follow_symlinks=True`).
///
/// Args:
///     `path`: Target `os.PathLike` or string filesystem path to inspect.
///
/// Returns:
///     `(mime_type, extension)` tuple when a specific format matches on a regular file, or `None`
///     for non-regular files (FIFOs, directories), missing paths, or generic catch-alls.
///
/// Raises:
///     `TypeError`: If `path` is not a `str` or `os.PathLike` object.
#[pyfunction]
pub(crate) fn file_format_path_rs(
    py: Python<'_>,
    path: &Bound<'_, PyAny>,
) -> PyResult<Option<(String, String)>> {
    let handles = get_handles(py)?;
    let (target, _, _, _) = py_path_to_pathbuf(py, handles, path)?;
    Ok(py.detach(|| classify_file_format_path(&target)))
}

/// Inspect compile-time availability of the optional `mimetype_detector` backend (#812).
///
/// Returns:
///     `"active"` when Cargo feature `classifier-mimetype-detector` is compiled in, else `"not_compiled"`.
#[pyfunction]
pub(crate) fn mimetype_detector_status_rs() -> &'static str {
    mimetype_detector_status_code()
}

/// Match up to `3072` header bytes via `mimetype-detector` with the GIL released (#812).
///
/// Args:
///     `data`: Raw header byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, extension, ancestor_mimes)` tuple when a specific format matches, or `None`
///     when empty, uncompiled, or resolved only to `text/plain`, `application/octet-stream`,
///     `inode/x-empty`, or `application/x-empty`.
#[pyfunction]
pub(crate) fn mimetype_detector_buffer_rs(
    py: Python<'_>,
    data: &[u8],
) -> Option<(String, String, Vec<String>)> {
    py.detach(|| classify_mimetype_detector_buffer(data))
}

/// Inspect runtime availability of the optional `tree_magic` backend (#813).
///
/// Returns:
///     `(status_code, magic_db_path)` where `status_code` is `"active"`, `"missing_db"`,
///     or `"not_compiled"`.
#[pyfunction]
pub(crate) fn tree_magic_status_rs() -> (&'static str, Option<String>) {
    tree_magic::tree_magic_status().as_code_and_path()
}

/// Match `data` via `tree_magic_mini` with the GIL released (#813).
///
/// Args:
///     `data`: Raw header byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, ancestor_mimes)` tuple when a specific MIME type matches, or `None`
///     when unavailable, empty, or resolved only to `text/plain`, `application/octet-stream`,
///     `all/all`, or `all/allfiles`.
#[pyfunction]
pub(crate) fn tree_magic_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<(String, Vec<String>)> {
    py.detach(|| tree_magic::classify_tree_magic_buffer(data))
}

/// Inspect compile-time availability of the optional `magika` backend (#814).
///
/// Returns:
///     `"active"` when Cargo feature `classifier-magika` is compiled in, else `"not_compiled"`.
#[pyfunction]
pub(crate) fn magika_status_rs() -> &'static str {
    magika_status_code()
}

/// Classify an in-memory byte slice via `magika` with the GIL released (#814).
///
/// Args:
///     `data`: Raw byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, label, extensions, is_text)` tuple when a specific content type matches, or
///     `None` when empty, uncompiled, or resolved only to generic catch-all labels (`txt`,
///     `unknown`, `empty`, `undefined`, `unsupported`, `directory`, `symlink`) or generic MIME
///     types.
#[pyfunction]
pub(crate) fn magika_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<MagikaPyTuple> {
    py.detach(|| classify_magika_buffer(data).map(MagikaMatch::into_tuple))
}

/// Inspect a filesystem path via `magika` with `O_NONBLOCK` + `fstat` safety (#814).
///
/// Releases the GIL during inference and follows symbolic links (`follow_symlinks=True`).
///
/// Args:
///     `path`: Target `os.PathLike` or string filesystem path to inspect.
///
/// Returns:
///     `(mime_type, label, extensions, is_text)` tuple when a specific content type matches on a
///     regular file, or `None` for non-regular files, missing paths, or generic catch-alls.
///
/// Raises:
///     `TypeError`: If `path` is not a `str` or `os.PathLike` object.
#[pyfunction]
pub(crate) fn magika_path_rs(
    py: Python<'_>,
    path: &Bound<'_, PyAny>,
) -> PyResult<Option<MagikaPyTuple>> {
    let handles = get_handles(py)?;
    let (target, _, _, _) = py_path_to_pathbuf(py, handles, path)?;
    Ok(py.detach(|| classify_magika_path(&target).map(MagikaMatch::into_tuple)))
}

/// Inspect an iterable of filesystem paths via `magika` in one batched GIL-released pass (#814).
///
/// Follows symbolic links (`follow_symlinks=True`) with `O_NONBLOCK` + `fstat` regular-file safety.
///
/// Args:
///     `paths`: Iterable of `os.PathLike` or string filesystem paths to inspect.
///
/// Returns:
///     List of `(mime_type, label, extensions, is_text)` tuples or `None` per unmatched path.
///
/// Raises:
///     `TypeError`: If `paths` is not iterable or contains an invalid path object.
#[pyfunction]
pub(crate) fn magika_batch_paths_rs(
    py: Python<'_>,
    paths: &Bound<'_, PyAny>,
) -> PyResult<Vec<Option<MagikaPyTuple>>> {
    let handles = get_handles(py)?;
    let mut targets: Vec<PathBuf> = Vec::new();
    for item in paths.try_iter()? {
        let obj = item?;
        targets.push(py_path_to_pathbuf(py, handles, &obj)?.0);
    }
    Ok(py.detach(|| {
        let refs: Vec<&Path> = targets.iter().map(PathBuf::as_path).collect();
        classify_magika_paths_batch(&refs)
    }))
}

pub(crate) fn register_classifier_functions(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(guess_mime_rs, m)?)?;
    m.add_function(wrap_pyfunction!(infer_buffer_rs, m)?)?;
    m.add_function(wrap_pyfunction!(file_format_status_rs, m)?)?;
    m.add_function(wrap_pyfunction!(file_format_buffer_rs, m)?)?;
    m.add_function(wrap_pyfunction!(file_format_path_rs, m)?)?;
    m.add_function(wrap_pyfunction!(mimetype_detector_status_rs, m)?)?;
    m.add_function(wrap_pyfunction!(mimetype_detector_buffer_rs, m)?)?;
    m.add_function(wrap_pyfunction!(tree_magic_status_rs, m)?)?;
    m.add_function(wrap_pyfunction!(tree_magic_buffer_rs, m)?)?;
    m.add_function(wrap_pyfunction!(magika_status_rs, m)?)?;
    m.add_function(wrap_pyfunction!(magika_buffer_rs, m)?)?;
    m.add_function(wrap_pyfunction!(magika_path_rs, m)?)?;
    m.add_function(wrap_pyfunction!(magika_batch_paths_rs, m)?)?;
    Ok(())
}
