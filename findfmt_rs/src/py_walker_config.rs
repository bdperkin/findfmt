//! Python `TraversalConfig` extraction and live `mimetypes` snapshotting (#582, #588).

use std::collections::{HashMap, HashSet, VecDeque};
use std::path::PathBuf;

use pyo3::exceptions::PyOverflowError;
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyTuple};

use crate::classifier::{ClassifierKind, chain_uses_python_mimetypes};
use crate::ignore_sources::{NativeIgnoreSource, resolve_active_sources};
use crate::patterns::PatternMatcher;
use crate::py_bridge::extract_tag_set;
use crate::py_paths::{PyHandles, py_path_to_pathbuf, windows_pathext_upper};
use crate::tags::FilterCriteria;
use crate::walker_types::{MimeSnapshot, WalkBounds, WalkConfig, WalkScope, WalkSort, WalkSortKey};

pub(crate) type PreparedWalk = (WalkConfig, VecDeque<Py<PyAny>>, bool);

pub(crate) enum WalkPrep {
    Native(Box<PreparedWalk>),
    FromFile,
    PythonFallback,
}

fn extract_optional_non_negative(
    py: Python<'_>,
    handles: &PyHandles,
    config_obj: &Bound<'_, PyAny>,
    attr_name: &str,
) -> PyResult<Option<usize>> {
    let val_obj = config_obj.getattr(attr_name)?;
    if val_obj.is_none() {
        return Ok(None);
    }
    if val_obj.lt(0)? {
        let err = handles
            .make_negative_bound_error
            .bind(py)
            .call1((attr_name, &val_obj))?;
        return Err(PyErr::from_value(err));
    }
    match val_obj.extract::<usize>() {
        Ok(val) => Ok(Some(val)),
        Err(err) if err.is_instance_of::<PyOverflowError>(py) => {
            let localized = handles
                .make_overflow_bound_error
                .bind(py)
                .call1((attr_name,))?;
            Err(PyErr::from_value(localized))
        }
        Err(err) => Err(err),
    }
}

fn extract_string_vec(obj: &Bound<'_, PyAny>) -> PyResult<Vec<String>> {
    obj.try_iter()?
        .map(|item| item?.extract::<String>())
        .collect()
}

fn extract_sort_key(config_obj: &Bound<'_, PyAny>) -> PyResult<WalkSortKey> {
    let sort_obj = config_obj.getattr("sort_by")?;
    let val_str: String = if let Ok(v) = sort_obj.getattr("value") {
        v.extract()?
    } else {
        sort_obj.extract()?
    };
    Ok(match val_str.trim().to_ascii_lowercase().as_str() {
        "version" => WalkSortKey::Version,
        "time" | "mtime" => WalkSortKey::Time,
        "ctime" => WalkSortKey::Ctime,
        "size" => WalkSortKey::Size,
        "none" | "unsorted" => WalkSortKey::None,
        _ => WalkSortKey::Name,
    })
}

fn snapshot_live_mime_db(py: Python<'_>) -> PyResult<MimeSnapshot> {
    let mime_mod = py.import("mimetypes")?;
    if mime_mod.getattr("_db")?.is_none() {
        mime_mod.call_method0("init")?;
    }
    let db = mime_mod.getattr("_db")?;
    let types_map_tuple = db.getattr("types_map")?.cast_into::<PyTuple>()?;
    let strict_py = types_map_tuple.get_item(1)?.cast_into::<PyDict>()?;
    let suffix_py = db.getattr("suffix_map")?.cast_into::<PyDict>()?;
    let enc_py = db.getattr("encodings_map")?.cast_into::<PyDict>()?;

    let strict: HashMap<String, String> = strict_py
        .iter()
        .filter_map(|(k, v)| Some((k.extract().ok()?, v.extract().ok()?)))
        .collect();
    let suffixes: HashMap<String, String> = suffix_py
        .iter()
        .filter_map(|(k, v)| Some((k.extract().ok()?, v.extract().ok()?)))
        .collect();
    let encodings: HashSet<String> = enc_py
        .iter()
        .filter_map(|(k, _)| k.extract().ok())
        .collect();
    Ok(MimeSnapshot {
        strict,
        suffixes,
        encodings,
    })
}

fn extract_config_classifiers(
    py: Python<'_>,
    handles: &PyHandles,
    config_obj: &Bound<'_, PyAny>,
) -> PyResult<Option<Vec<ClassifierKind>>> {
    let has_custom_cb = config_obj
        .getattr_opt("custom_classifier")?
        .is_some_and(|cb| !cb.is_none());
    match config_obj
        .getattr_opt("classifiers")?
        .filter(|a| !a.is_none())
    {
        None => Ok((!has_custom_cb).then(|| vec![ClassifierKind::Identify])),
        Some(attr) => {
            let normalized = handles
                .normalize_classifier_chain
                .bind(py)
                .call1((&attr,))?;
            let mut chain = Vec::new();
            for item in normalized.try_iter()? {
                let name: String = item?.extract()?;
                let Some(kind) = ClassifierKind::from_name(&name) else {
                    return Ok(None);
                };
                chain.push(kind);
            }
            Ok((!has_custom_cb).then_some(chain))
        }
    }
}

fn extract_pattern_matcher(
    py: Python<'_>,
    handles: &PyHandles,
    config_obj: &Bound<'_, PyAny>,
    ignore_case: bool,
    match_dirs: bool,
) -> PyResult<PatternMatcher> {
    let include_patterns = extract_string_vec(&config_obj.getattr("include_patterns")?)?;
    let exclude_patterns = extract_string_vec(&config_obj.getattr("exclude_patterns")?)?;
    match PatternMatcher::try_new_for_unicode(
        &include_patterns,
        &exclude_patterns,
        ignore_case,
        match_dirs,
        handles.unicode_major,
    ) {
        Ok(m) => Ok(m),
        Err(bad_pat) => {
            let err = handles
                .make_invalid_pattern_error
                .bind(py)
                .call1((bad_pat,))?;
            Err(PyErr::from_value(err))
        }
    }
}

fn extract_active_ignore_sources(
    config_obj: &Bound<'_, PyAny>,
    respect_gitignore: bool,
) -> PyResult<Option<Vec<NativeIgnoreSource>>> {
    let mut parsed_types = Vec::new();
    if let Some(attr) = config_obj
        .getattr_opt("ignore_types")?
        .filter(|a| !a.is_none())
    {
        for item in attr.try_iter()? {
            let name: String = item?.extract()?;
            let Some(src) = NativeIgnoreSource::from_name(&name) else {
                return Ok(None);
            };
            parsed_types.push(src);
        }
    }
    Ok(Some(resolve_active_sources(
        respect_gitignore,
        &parsed_types,
    )))
}

fn extract_ignore_files(
    py: Python<'_>,
    handles: &PyHandles,
    config_obj: &Bound<'_, PyAny>,
) -> PyResult<Vec<PathBuf>> {
    let mut files = Vec::new();
    if let Some(attr) = config_obj
        .getattr_opt("ignore_files")?
        .filter(|a| !a.is_none())
    {
        for item in attr.try_iter()? {
            files.push(py_path_to_pathbuf(py, handles, &item?)?.0);
        }
    }
    Ok(files)
}

/// Extract native `WalkConfig` or signal delegation when `from_file` or Tier 4 Python hooks are set.
pub(crate) fn prepare_walk_from_py_config<'py>(
    py: Python<'py>,
    handles: &PyHandles,
    config_obj: &Bound<'py, PyAny>,
) -> PyResult<WalkPrep> {
    let max_depth = extract_optional_non_negative(py, handles, config_obj, "max_depth")?;
    let file_limit = extract_optional_non_negative(py, handles, config_obj, "file_limit")?;
    let Some(classifiers) = extract_config_classifiers(py, handles, config_obj)? else {
        return Ok(WalkPrep::PythonFallback);
    };

    if !config_obj.getattr("from_file")?.is_none() {
        return Ok(WalkPrep::FromFile);
    }

    let respect_gitignore: bool = config_obj.getattr("respect_gitignore")?.extract()?;
    let Some(active_ignore_sources) = extract_active_ignore_sources(config_obj, respect_gitignore)?
    else {
        return Ok(WalkPrep::PythonFallback);
    };
    let custom_gi_obj = config_obj.getattr("gitignore_file")?;
    let custom_gitignore_file = if custom_gi_obj.is_none() {
        None
    } else {
        Some(py_path_to_pathbuf(py, handles, &custom_gi_obj)?.0)
    };
    let ignore_files = extract_ignore_files(py, handles, config_obj)?;
    let include_hidden: bool = config_obj.getattr("include_hidden")?.extract()?;
    let follow_symlinks: bool = config_obj.getattr("follow_symlinks")?.extract()?;
    let dirs_only: bool = config_obj.getattr("dirs_only")?.extract()?;
    let one_file_system: bool = config_obj.getattr("one_file_system")?.extract()?;
    let prune_empty: bool = config_obj.getattr("prune_empty")?.extract()?;
    let ignore_case: bool = config_obj.getattr("ignore_case")?.extract()?;
    let match_dirs: bool = config_obj.getattr("match_dirs")?.extract()?;
    let relative_prefix: bool = config_obj.getattr("relative_prefix")?.extract()?;
    let accumulate_size: bool = config_obj.getattr("accumulate_size")?.extract()?;
    let sort_by = extract_sort_key(config_obj)?;
    let reverse_sort: bool = config_obj.getattr("reverse_sort")?.extract()?;
    let dirs_first: bool = config_obj.getattr("dirs_first")?.extract()?;
    let matcher = extract_pattern_matcher(py, handles, config_obj, ignore_case, match_dirs)?;

    let filter = FilterCriteria {
        include_tags: extract_tag_set(Some(&config_obj.getattr("include_tags")?))?,
        exclude_tags: extract_tag_set(Some(&config_obj.getattr("exclude_tags")?))?,
        all_tags: config_obj.getattr("all_tags")?.extract()?,
        shebang_filter: config_obj.getattr("shebang_filter")?.extract()?,
    };

    let home_dir: Option<PathBuf> = handles
        .path_home
        .bind(py)
        .call0()
        .ok()
        .and_then(|h| py_path_to_pathbuf(py, handles, &h).ok().map(|t| t.0));

    let raw_roots_obj = config_obj.getattr("root_paths")?;
    let ordered_roots = if sort_by == WalkSortKey::None {
        raw_roots_obj
    } else {
        handles.sorted_fn.bind(py).call1((raw_roots_obj,))?
    };

    let mut pending_roots = VecDeque::new();
    for item_res in ordered_roots.try_iter()? {
        pending_roots.push_back(item_res?.unbind());
    }

    let walk_cfg = WalkConfig {
        active_ignore_sources,
        custom_gitignore_file,
        ignore_files,
        scope: WalkScope {
            include_hidden,
            follow_symlinks,
            dirs_only,
        },
        bounds: WalkBounds {
            one_file_system,
            prune_empty,
            accumulate_size,
            max_depth,
            file_limit,
        },
        sort: WalkSort {
            sort_by,
            reverse_sort,
            dirs_first,
            ignore_case,
        },
        filter,
        matcher,
        home_dir,
        pathext_upper: windows_pathext_upper(),
        unicode_major: handles.unicode_major,
        mime_snapshot: if chain_uses_python_mimetypes(&classifiers) {
            snapshot_live_mime_db(py)?
        } else {
            MimeSnapshot::default()
        },
        classifiers,
    };
    Ok(WalkPrep::Native(Box::new((
        walk_cfg,
        pending_roots,
        relative_prefix,
    ))))
}
