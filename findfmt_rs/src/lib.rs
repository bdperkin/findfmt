//! Native `PyO3` extension module for `findfmt._rust_ext`.

#![forbid(unsafe_code)]

pub mod classifier;
mod classifier_batch;
mod classifier_helpers;
mod classifier_optional_stages;
mod classifier_stages;
mod classifier_stat;
pub mod dockerignore;
mod dockerignore_nfa;
pub mod file_format_backend;
pub mod fuzz_entrypoints;
mod fuzz_entrypoints_patterns;
pub mod gitignore;
mod glob_case;
mod glob_fast;
mod glob_nfa;
mod glob_scratch;
mod glob_u32;
pub mod header;
mod ignore_git_config;
mod ignore_sources;
mod ignore_stack;
pub mod magika_backend;
pub mod metadata;
pub mod mime;
pub mod mimetype_detector_backend;
pub mod npm_files;
mod npm_json;
mod npm_json_str;
mod patterns;
mod py_bridge;
mod py_classifiers;
mod py_mime_cache;
mod py_paths;
mod py_walker;
mod py_walker_config;
mod py_walker_item;
mod py_walker_root;
pub mod shebang;
pub mod sorting;
pub mod tags;
pub mod tree_magic;
#[cfg(feature = "classifier-tree-magic")]
mod tree_magic_db;
mod walker;
mod walker_batch;
mod walker_descent;
mod walker_filter;
mod walker_prune;
mod walker_prune_inspect;
mod walker_sort;
mod walker_step;
mod walker_types;
#[cfg(feature = "classifier-file-format")]
mod zip_safety;

use pyo3::prelude::*;
use pyo3::types::PyList;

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
/// Validates configuration lazily on the first `next()` call and delegates `from_file`,
/// custom classifiers, Python-only classifiers, and custom ignore sources to pure Python.
///
/// Args:
///     `config`: Immutable traversal, ignore, pattern, tag, depth, and sorting configuration.
///     `on_error`: Optional callback invoked with an `OSError` when directory access fails.
///
/// Returns:
///     A streaming `RustFileIterator` yielding classified `FileInfo` records.
///
/// Raises:
///     `NegativeBoundError`: On negative `max_depth` or `file_limit` during lazy initialization.
///     `OverflowBoundError`: On bounds exceeding native integer limits during lazy initialization.
///     `InvalidPatternError`: On invalid `-P` / `-I` glob patterns during lazy initialization.
///     `UnsupportedClassifierError`: On unknown or unsupported classifier specifications.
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
///
/// Raises:
///     `NegativeBoundError`: On negative `max_depth` or `file_limit` during lazy initialization.
///     `OverflowBoundError`: On bounds exceeding native integer limits during lazy initialization.
///     `InvalidPatternError`: On invalid `-P` / `-I` glob patterns during lazy initialization.
///     `UnsupportedClassifierError`: On unknown or unsupported classifier specifications.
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
///     `classifiers`: Optional classifier backend name or priority chain (`"identify"`, `"infer"`,
///         `"file_format"`, `"mimetype_detector"`, `"tree_magic"`, `"magika"`, `"mimetypes"`,
///         `"mime_guess"`).
///
/// Returns:
///     Populated `FileInfo` model with tags, MIME type, shebang, and POSIX metadata.
///
/// Raises:
///     `NegativeBoundError`: If `accumulated_size` is negative.
///     `OverflowBoundError`: If `accumulated_size` exceeds `u64::MAX`.
///     `UnsupportedClassifierError`: If `classifiers` names an unknown or non-native backend.
///     `TypeError`: If `accumulated_size` or `classifiers` has an invalid type.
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
    accumulated_size: Option<&Bound<'py, PyAny>>,
    entry: Option<&Bound<'py, PyAny>>,
    follow_symlinks: bool,
    classifiers: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    py_bridge::classify_single_py(
        py,
        &py_bridge::SingleClassifyArgs {
            path,
            root_path,
            prefix,
            accumulated_size,
            entry,
            follow_symlinks,
            classifiers,
        },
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
///     `classifiers`: Optional classifier backend name or priority chain (`"identify"`, `"infer"`,
///         `"file_format"`, `"mimetype_detector"`, `"tree_magic"`, `"magika"`, `"mimetypes"`,
///         `"mime_guess"`).
///
/// Returns:
///     Populated `FileInfo` model with tags, MIME type, shebang, and POSIX metadata.
///
/// Raises:
///     `NegativeBoundError`: If `accumulated_size` is negative.
///     `OverflowBoundError`: If `accumulated_size` exceeds `u64::MAX`.
///     `UnsupportedClassifierError`: If `classifiers` names an unknown or non-native backend.
///     `TypeError`: If `accumulated_size` or `classifiers` has an invalid type.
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
    accumulated_size: Option<&Bound<'py, PyAny>>,
    entry: Option<&Bound<'py, PyAny>>,
    follow_symlinks: bool,
    classifiers: Option<&Bound<'py, PyAny>>,
) -> PyResult<Bound<'py, PyAny>> {
    py_bridge::classify_single_py(
        py,
        &py_bridge::SingleClassifyArgs {
            path,
            root_path,
            prefix,
            accumulated_size,
            entry,
            follow_symlinks,
            classifiers,
        },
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
///     `shebang_filter`: Optional case-sensitive substring matched against detected shebangs.
///     `classifiers`: Optional classifier backend name or priority chain (`"identify"`, `"infer"`,
///         `"file_format"`, `"mimetype_detector"`, `"tree_magic"`, `"magika"`, `"mimetypes"`,
///         `"mime_guess"`).
///
/// Returns:
///     List of `FileInfo` records that satisfied all active tag and shebang filters.
///
/// Raises:
///     `NegativeBoundError`: If any candidate's `accumulated_size` is negative.
///     `OverflowBoundError`: If any candidate's `accumulated_size` exceeds `u64::MAX`.
///     `UnsupportedClassifierError`: If `classifiers` names an unknown or non-native backend.
///     `TypeError`: If `candidates` or tag iterables have invalid types.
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
        py_bridge::BatchClassifyArgs {
            candidates,
            root_path,
            prefix,
            follow_symlinks,
            include_tags,
            exclude_tags,
            all_tags,
            shebang_filter,
            classifiers,
        },
    )
}

/// Native `PyO3` acceleration module for `findfmt` directory traversal and file classification.
#[pymodule(name = "_rust_ext")]
fn rust_ext(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_class::<RustFileIterator>()?;
    m.add_function(wrap_pyfunction!(backend_name, m)?)?;
    m.add_function(wrap_pyfunction!(rust_ext_version, m)?)?;
    py_classifiers::register_classifier_functions(m)?;
    m.add_function(wrap_pyfunction!(find_files_rs, m)?)?;
    m.add_function(wrap_pyfunction!(find_files, m)?)?;
    m.add_function(wrap_pyfunction!(classify_file_rs, m)?)?;
    m.add_function(wrap_pyfunction!(classify_file, m)?)?;
    m.add_function(wrap_pyfunction!(classify_batch_rs, m)?)?;
    Ok(())
}
