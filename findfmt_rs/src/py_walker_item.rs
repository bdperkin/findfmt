//! Materialization of `WalkYieldItem` records into Python `FileInfo` objects (#582, #588).

use std::collections::HashMap;

use pyo3::prelude::*;

use crate::classifier::RawClassifyInput;
#[cfg(not(unix))]
use crate::classifier::{RawClassifiedFile, chain_uses_python_mimetypes, classify_chain_nogil};
use crate::py_bridge::{FileInfoBuildCtx, OwnerCaches, build_py_file_info};
#[cfg(not(unix))]
use crate::py_paths::fetch_windows_pre_stat;
use crate::py_paths::{PyHandles, pathbuf_to_py_path};
use crate::tags::TagRegistry;
#[cfg(not(unix))]
use crate::walker_filter::resolve_relative_pathbuf;
use crate::walker_types::{WalkConfig, WalkYieldItem};

#[cfg(unix)]
type MaterializedItem<'py> = Bound<'py, PyAny>;
#[cfg(not(unix))]
type MaterializedItem<'py> = Option<Bound<'py, PyAny>>;

#[cfg(not(unix))]
fn refresh_windows_yield_item(
    py: Python<'_>,
    path_obj: &Bound<'_, PyAny>,
    walk_cfg: &WalkConfig,
    registry: &'static TagRegistry,
    item: WalkYieldItem,
) -> Option<(
    RawClassifyInput,
    RawClassifiedFile,
    std::path::PathBuf,
    Option<std::path::PathBuf>,
    bool,
)> {
    let mut pre = fetch_windows_pre_stat(py, path_obj, None, item.follow_symlinks);
    if item.has_entry
        && (!pre.0 || !item.follow_symlinks)
        && let Some(ref mut raw) = pre.4
    {
        raw.ino = Some(0);
        raw.dev = Some(0);
        if raw.is_reg() {
            raw.mode = 0o100_000
                | if (raw.mode & 0o200) == 0 {
                    0o444
                } else {
                    0o666
                };
        }
    }
    let pre_guessed_mime = chain_uses_python_mimetypes(&walk_cfg.classifiers)
        .then(|| walk_cfg.mime_snapshot.guess_mime_type(&item.str_path));
    let win_in = RawClassifyInput {
        path: item.path,
        str_path: item.str_path,
        filename: item.filename,
        follow_symlinks: item.follow_symlinks,
        accumulated_size: item.classified.accumulated_size,
        pre_stat: Some(pre),
        pre_guessed_mime,
    };
    let pathext_ref = walk_cfg.pathext_upper.as_deref();
    let refreshed =
        py.detach(|| classify_chain_nogil(&win_in, &walk_cfg.classifiers, registry, pathext_ref));
    let is_dir_item = refreshed.is_dir || refreshed.tags.contains("directory");
    if walk_cfg.scope.dirs_only && !is_dir_item {
        return None;
    }
    let rel_pb = resolve_relative_pathbuf(&win_in.path, &item.root_path, item.prefix.as_deref());
    if !walk_cfg
        .filter
        .matches(&refreshed.tags, refreshed.shebang.as_deref(), is_dir_item)
        || !walk_cfg
            .matcher
            .matches_classified_item(&rel_pb, is_dir_item, item.inherited_match)
    {
        return None;
    }
    Some((
        win_in,
        refreshed,
        item.root_path,
        item.prefix,
        item.has_entry,
    ))
}

pub(crate) fn materialize_yield_item<'py>(
    py: Python<'py>,
    handles: &PyHandles,
    walk_cfg: &WalkConfig,
    registry: &'static TagRegistry,
    uid_cache: &mut HashMap<u32, Py<PyAny>>,
    gid_cache: &mut HashMap<u32, Py<PyAny>>,
    item: WalkYieldItem,
) -> PyResult<MaterializedItem<'py>> {
    let path_obj = pathbuf_to_py_path(py, handles, &item.path)?;
    let root_obj = pathbuf_to_py_path(py, handles, &item.root_path)?;
    let prefix_obj = match item.prefix {
        Some(ref pfx) => Some(pathbuf_to_py_path(py, handles, pfx)?),
        None => None,
    };
    let is_abs = item.path.is_absolute();

    #[cfg(not(unix))]
    let (raw_input, raw_classified, root_pb, prefix_pb, has_entry) =
        match refresh_windows_yield_item(py, &path_obj, walk_cfg, registry, item) {
            Some(done) => done,
            None => return Ok(None),
        };

    #[cfg(unix)]
    let (raw_input, raw_classified, root_pb, prefix_pb, has_entry) = {
        let _ = (walk_cfg, registry);
        (
            RawClassifyInput {
                path: item.path,
                str_path: item.str_path,
                filename: item.filename,
                follow_symlinks: item.follow_symlinks,
                accumulated_size: item.classified.accumulated_size,
                pre_stat: None,
                pre_guessed_mime: None,
            },
            item.classified,
            item.root_path,
            item.prefix,
            item.has_entry,
        )
    };

    let mut caches = OwnerCaches {
        uid: uid_cache
            .iter()
            .map(|(&k, v)| (k, v.bind(py).clone()))
            .collect(),
        gid: gid_cache
            .iter()
            .map(|(&k, v)| (k, v.bind(py).clone()))
            .collect(),
    };
    let ctx = FileInfoBuildCtx {
        handles,
        path_obj: &path_obj,
        raw_input: &raw_input,
        is_abs,
        has_entry,
        root_pair: Some((&root_obj, &root_pb)),
        prefix_pair: prefix_obj.as_ref().zip(prefix_pb.as_deref()),
    };
    let info = build_py_file_info(py, &ctx, raw_classified, &mut caches)?;

    for (k, v) in caches.uid {
        uid_cache.entry(k).or_insert_with(|| v.unbind());
    }
    for (k, v) in caches.gid {
        gid_cache.entry(k).or_insert_with(|| v.unbind());
    }
    #[cfg(unix)]
    {
        Ok(info)
    }
    #[cfg(not(unix))]
    {
        Ok(Some(info))
    }
}
