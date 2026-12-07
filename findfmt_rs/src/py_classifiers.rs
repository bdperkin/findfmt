//! `PyO3` `#[pyfunction]` wrappers for individual Rust classifier backends (#810-#813).

use pyo3::prelude::*;
use pyo3::types::PyString;

use crate::file_format_backend::{
    classify_file_format_buffer, classify_file_format_path, file_format_status_code,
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

/// Match leading magic-number bytes via `infer` with the GIL released, returning
/// `(mime_type, extension)` (#811).
///
/// Excludes `infer`'s two-byte `#!` (`text/x-shellscript`) and 8-byte `OLE2`
/// (`\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1`) catch-alls, returning `None` for both.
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

/// Match an in-memory byte slice via `file-format` with the GIL released, returning
/// `(mime_type, extension)` (#812).
///
/// Args:
///     `data`: Raw byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, extension)` tuple when a specific format matches, or `None` when empty,
///     uncompiled, or resolved only to `text/plain` / `application/octet-stream`.
#[pyfunction]
pub(crate) fn file_format_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<(String, String)> {
    py.detach(|| classify_file_format_buffer(data))
}

/// Inspect a filesystem path via `file-format` with `O_NONBLOCK` + `fstat` regular-file safety
/// and the GIL released, returning `(mime_type, extension)` (#812).
///
/// Args:
///     `path`: Target `pathlib.Path` or string filesystem path to inspect.
///
/// Returns:
///     `(mime_type, extension)` tuple when a specific format matches on a regular file, or `None`
///     for non-regular files (FIFOs, directories), missing paths, or generic catch-alls.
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

/// Match up to `3072` header bytes via `mimetype-detector` with the GIL released, returning
/// `(mime_type, extension, ancestor_mimes)` (#812).
///
/// Args:
///     `data`: Raw header byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, extension, ancestor_mimes)` tuple when a specific format matches, or `None`
///     when empty, uncompiled, or resolved only to `text/plain` / `application/octet-stream`.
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

/// Match `data` via `tree_magic_mini` with the GIL released, returning
/// `(mime_type, ancestor_mimes)` (#813).
///
/// Args:
///     `data`: Raw header byte slice (`bytes`) inspected in memory without disk I/O.
///
/// Returns:
///     `(mime_type, ancestor_mimes)` tuple when a specific MIME type matches, or `None`
///     when unavailable, empty, or resolved only to `text/plain` / `application/octet-stream`.
#[pyfunction]
pub(crate) fn tree_magic_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<(String, Vec<String>)> {
    py.detach(|| tree_magic::classify_tree_magic_buffer(data))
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
    Ok(())
}
