//! Native `PyO3` extension module for `findfmt._rust_ext`.

#![forbid(unsafe_code)]

pub mod classifier;
mod classifier_helpers;
pub mod fuzz_entrypoints;
pub mod gitignore;
mod glob_case;
mod glob_nfa;
mod glob_u32;
pub mod header;
mod ignore_stack;
pub mod metadata;
pub mod mime;
mod patterns;
mod py_bridge;
mod py_paths;
mod py_walker;
mod py_walker_config;
mod py_walker_item;
mod py_walker_root;
pub mod shebang;
pub mod sorting;
pub mod tags;
pub mod tree_magic;
mod walker;
mod walker_descent;
mod walker_filter;
mod walker_prune;
mod walker_prune_inspect;
mod walker_sort;
mod walker_step;
mod walker_types;

use pyo3::prelude::*;
use pyo3::types::{PyList, PyString};

use crate::py_walker::RustFileIterator;

/// Return the identifier of the active native backend (`"rust"`).
///
/// Returns:
///     The literal backend identifier string `"rust"`.
#[pyfunction]
fn backend_name() -> &'static str {
    "rust"
}

/// Return the Cargo package version of `findfmt_rs`.
///
/// Returns:
///     The compiled semantic version string from `Cargo.toml`.
#[pyfunction]
fn rust_ext_version() -> &'static str {
    env!("CARGO_PKG_VERSION")
}

/// Discover and classify files via the GIL-released native Rust directory walker (#582).
///
/// Args:
///     `config`: Immutable traversal, ignore, pattern, tag, depth, and sorting configuration.
///     `on_error`: Optional callback invoked with an `OSError` when directory access fails.
///
/// Returns:
///     A streaming `RustFileIterator` yielding classified `FileInfo` records.
#[pyfunction]
#[pyo3(signature = (config, *, on_error=None))]
fn find_files_rs(
    config: &Bound<'_, PyAny>,
    on_error: Option<&Bound<'_, PyAny>>,
) -> RustFileIterator {
    py_walker::find_files_py(config, on_error)
}

/// Gateway alias for `find_files_rs` dispatched by `src/findfmt/core.py` (#578, #582).
///
/// Args:
///     `config`: Immutable traversal, ignore, pattern, tag, depth, and sorting configuration.
///     `on_error`: Optional callback invoked with an `OSError` when directory access fails.
///
/// Returns:
///     A streaming `RustFileIterator` yielding classified `FileInfo` records.
#[pyfunction]
#[pyo3(signature = (config, *, on_error=None))]
fn find_files(config: &Bound<'_, PyAny>, on_error: Option<&Bound<'_, PyAny>>) -> RustFileIterator {
    py_walker::find_files_py(config, on_error)
}

/// Classify a single file path via the GIL-released native Rust inspection engine (#583).
///
/// Args:
///     `path`: Target filesystem path to inspect.
///     `root_path`: Optional traversal root used to compute `relative_path`.
///     `prefix`: Optional display prefix prepended to `relative_path`.
///     `accumulated_size`: Optional precomputed directory subtree byte total.
///     `entry`: Optional `os.DirEntry` handle supplying cached directory entry metadata.
///     `follow_symlinks`: Whether to dereference symbolic links during stat and header reads.
///     `classifiers`: Optional classifier backend name or priority chain (`"identify"`, `"infer"`, `"mimetypes"`, `"mime_guess"`).
///
/// Returns:
///     Populated `FileInfo` model with tags, MIME type, shebang, and POSIX metadata.
#[pyfunction]
#[allow(
    clippy::too_many_arguments,
    reason = "PyO3 single-file entry point mirrors Python classify_file signature"
)]
#[pyo3(
    signature = (
        path,
        root_path=None,
        prefix=None,
        accumulated_size=None,
        *,
        entry=None,
        follow_symlinks=false,
        classifiers=None,
    )
)]
fn classify_file_rs<'py>(
    py: Python<'py>,
    path: &Bound<'py, PyAny>,
    root_path: Option<&Bound<'py, PyAny>>,
    prefix: Option<&Bound<'py, PyAny>>,
    accumulated_size: Option<u64>,
    entry: Option<&Bound<'py, PyAny>>,
    follow_symlinks: bool,
    classifiers: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    py_bridge::classify_single_py(
        py,
        path,
        root_path,
        prefix,
        accumulated_size,
        entry,
        follow_symlinks,
        classifiers,
    )
}

/// Gateway alias for `classify_file_rs` dispatched by `src/findfmt/core.py` (#578, #583).
///
/// Args:
///     `path`: Target filesystem path to inspect.
///     `root_path`: Optional traversal root used to compute `relative_path`.
///     `prefix`: Optional display prefix prepended to `relative_path`.
///     `accumulated_size`: Optional precomputed directory subtree byte total.
///     `entry`: Optional `os.DirEntry` handle supplying cached directory entry metadata.
///     `follow_symlinks`: Whether to dereference symbolic links during stat and header reads.
///     `classifiers`: Optional classifier backend name or priority chain (`"identify"`, `"infer"`, `"mimetypes"`, `"mime_guess"`).
///
/// Returns:
///     Populated `FileInfo` model with tags, MIME type, shebang, and POSIX metadata.
#[pyfunction]
#[allow(
    clippy::too_many_arguments,
    reason = "PyO3 single-file entry point mirrors Python classify_file signature"
)]
#[pyo3(
    signature = (
        path,
        root_path=None,
        prefix=None,
        accumulated_size=None,
        *,
        entry=None,
        follow_symlinks=false,
        classifiers=None,
    )
)]
fn classify_file<'py>(
    py: Python<'py>,
    path: &Bound<'py, PyAny>,
    root_path: Option<&Bound<'py, PyAny>>,
    prefix: Option<&Bound<'py, PyAny>>,
    accumulated_size: Option<u64>,
    entry: Option<&Bound<'py, PyAny>>,
    follow_symlinks: bool,
    classifiers: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    py_bridge::classify_single_py(
        py,
        path,
        root_path,
        prefix,
        accumulated_size,
        entry,
        follow_symlinks,
        classifiers,
    )
}

/// Classify and filter a batch of `(path, entry, accumulated_size)` items in one GIL-free pass.
///
/// Args:
///     `candidates`: Iterable of `(path, entry, accumulated_size)` candidate tuples.
///     `root_path`: Optional traversal root used to compute `relative_path`.
///     `prefix`: Optional display prefix prepended to `relative_path`.
///     `follow_symlinks`: Whether to dereference symbolic links during stat and header reads.
///     `include_tags`: Optional iterable of required format or MIME tags.
///     `exclude_tags`: Optional iterable of excluded format or MIME tags.
///     `all_tags`: When `True`, require every tag in `include_tags` rather than any tag.
///     `shebang_filter`: Optional substring or glob expression matched against detected shebangs.
///     `classifiers`: Optional classifier backend name or priority chain (`"identify"`, `"infer"`, `"mimetypes"`, `"mime_guess"`).
///
/// Returns:
///     List of `FileInfo` records that satisfied all active tag and shebang filters.
#[pyfunction]
#[allow(
    clippy::too_many_arguments,
    reason = "PyO3 batch entry point mirrors Python gateway keyword parameters"
)]
#[pyo3(
    signature = (
        candidates,
        *,
        root_path=None,
        prefix=None,
        follow_symlinks=false,
        include_tags=None,
        exclude_tags=None,
        all_tags=false,
        shebang_filter=None,
        classifiers=None,
    )
)]
fn classify_batch_rs<'py>(
    py: Python<'py>,
    candidates: &Bound<'py, PyAny>,
    root_path: Option<&Bound<'py, PyAny>>,
    prefix: Option<&Bound<'py, PyAny>>,
    follow_symlinks: bool,
    include_tags: Option<&Bound<'py, PyAny>>,
    exclude_tags: Option<&Bound<'py, PyAny>>,
    all_tags: bool,
    shebang_filter: Option<String>,
    classifiers: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyList>> {
    py_bridge::classify_batch_py(
        py,
        candidates,
        root_path,
        prefix,
        follow_symlinks,
        include_tags,
        exclude_tags,
        all_tags,
        shebang_filter,
        classifiers,
    )
}

/// Return a deterministic static MIME type from `path`'s extension via `mime_guess` (#810).
///
/// Args:
///     `path`: Path string (including PEP 383 surrogate-escaped strings) matched without disk I/O.
///
/// Returns:
///     Static MIME type string (`type/subtype`) when recognized, or `None`.
#[pyfunction]
fn guess_mime_rs(path: &Bound<'_, PyString>) -> Option<&'static str> {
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
fn infer_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<(&'static str, &'static str)> {
    py.detach(|| header::infer_magic_signature(data))
}

/// Inspect runtime availability of the optional `tree_magic` backend (#813).
///
/// Returns:
///     `(status_code, magic_db_path)` where `status_code` is `"active"`, `"missing_db"`,
///     or `"not_compiled"`.
#[pyfunction]
fn tree_magic_status_rs() -> (&'static str, Option<String>) {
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
fn tree_magic_buffer_rs(py: Python<'_>, data: &[u8]) -> Option<(String, Vec<String>)> {
    py.detach(|| tree_magic::classify_tree_magic_buffer(data))
}

/// Native `PyO3` acceleration module for `findfmt` directory traversal and file classification.
#[pymodule(name = "_rust_ext")]
fn rust_ext(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<RustFileIterator>()?;
    m.add_function(wrap_pyfunction!(backend_name, m)?)?;
    m.add_function(wrap_pyfunction!(rust_ext_version, m)?)?;
    m.add_function(wrap_pyfunction!(guess_mime_rs, m)?)?;
    m.add_function(wrap_pyfunction!(infer_buffer_rs, m)?)?;
    m.add_function(wrap_pyfunction!(tree_magic_status_rs, m)?)?;
    m.add_function(wrap_pyfunction!(tree_magic_buffer_rs, m)?)?;
    m.add_function(wrap_pyfunction!(find_files_rs, m)?)?;
    m.add_function(wrap_pyfunction!(find_files, m)?)?;
    m.add_function(wrap_pyfunction!(classify_file_rs, m)?)?;
    m.add_function(wrap_pyfunction!(classify_file, m)?)?;
    m.add_function(wrap_pyfunction!(classify_batch_rs, m)?)?;
    Ok(())
}
