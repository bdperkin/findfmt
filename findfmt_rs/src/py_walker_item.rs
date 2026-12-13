//! Materialization of `WalkYieldItem` records into Python `FileInfo` objects (#582, #588).

use pyo3::prelude::*;

use crate::classifier::RawClassifyInput;
#[cfg(not(unix))]
use crate::classifier::{RawClassifiedFile, chain_uses_python_mimetypes, classify_chain_nogil};
#[cfg(not(unix))]
use crate::metadata::{RawStat, classification_indicator, format_filemode};
use crate::py_bridge::{FileInfoBuildCtx, build_py_file_info};
use crate::py_mime_cache::MaterializeCaches;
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
fn refresh_windows_stat_in_place(
    classified: &mut RawClassifiedFile,
    pre: &(bool, bool, bool, u64, Option<RawStat>),
) {
    let raw_stat = pre.4.as_ref();
    let is_dir = raw_stat.is_some_and(RawStat::is_dir);
    classified.size_bytes = classified.accumulated_size.unwrap_or(pre.3);
    classified.permissions_str = raw_stat.map(|st| format_filemode(st.mode));
    classified.uid = raw_stat.and_then(|st| st.uid);
    classified.gid = raw_stat.and_then(|st| st.gid);
    classified.inode = raw_stat.and_then(|st| st.ino);
    classified.device = raw_stat.and_then(|st| st.dev);
    classified.mtime = raw_stat.and_then(|st| st.mtime);
    classified.ctime = raw_stat.and_then(|st| st.ctime);
    classified.indicator = classification_indicator(
        is_dir,
        classified.is_symlink(),
        classified.is_executable,
        raw_stat,
    );
}

#[cfg(not(unix))]
fn refresh_windows_yield_item(
    py: Python<'_>,
    path_obj: &Bound<'_, PyAny>,
    walk_cfg: &WalkConfig,
    registry: &'static TagRegistry,
    mut item: WalkYieldItem,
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
    let same_kind = pre.1 == item.classified.exists
        && pre.0 == item.classified.is_symlink()
        && pre.4.as_ref().is_some_and(RawStat::is_dir) == item.classified.is_dir
        && (item.classified.is_dir || pre.3 == item.classified.size_bytes);
    let pathext_ref = walk_cfg.pathext_upper.as_deref();
    let (win_in, refreshed) = if same_kind {
        refresh_windows_stat_in_place(&mut item.classified, &pre);
        let win_in = RawClassifyInput {
            path: item.path,
            str_path: item.str_path,
            filename: item.filename,
            follow_symlinks: item.follow_symlinks,
            accumulated_size: item.classified.accumulated_size,
            pre_stat: None,
            pre_guessed_mime: None,
        };
        (win_in, item.classified)
    } else {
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
        let re = py
            .detach(|| classify_chain_nogil(&win_in, &walk_cfg.classifiers, registry, pathext_ref));
        (win_in, re)
    };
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
    caches: &mut MaterializeCaches,
    item: WalkYieldItem,
) -> PyResult<MaterializedItem<'py>> {
    let path_obj = pathbuf_to_py_path(py, handles, &item.path)?;
    let root_obj = caches.get_or_build_root_obj(py, handles, &item.root_path)?;
    let prefix_obj = caches.get_or_build_prefix_obj(py, handles, item.prefix.as_deref())?;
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

    let ctx = FileInfoBuildCtx {
        handles,
        path_obj: &path_obj,
        raw_input: &raw_input,
        is_abs,
        has_entry,
        root_pair: Some((&root_obj, &root_pb)),
        prefix_pair: prefix_obj.as_ref().zip(prefix_pb.as_deref()),
    };
    let info = build_py_file_info(py, &ctx, raw_classified, caches)?;

    #[cfg(unix)]
    {
        Ok(info)
    }
    #[cfg(not(unix))]
    {
        Ok(Some(info))
    }
}

#[cfg(all(test, not(unix)))]
mod tests {
    use std::collections::BTreeSet;

    use super::*;
    use crate::classifier_stat::SymlinkState;

    #[test]
    fn refresh_windows_yield_item_reclassifies_when_kind_changes() -> PyResult<()> {
        Python::initialize();
        Python::attach(|py| {
            let path_cls = py.import("pathlib")?.getattr("Path")?;
            let missing_pb = std::env::temp_dir().join("findfmt_win_vanished_toctou_911.py");
            let path_obj = path_cls.call1((missing_pb.to_string_lossy().as_ref(),))?;
            let cfg = crate::walker::tests::base_walk_cfg();
            let reg = Box::leak(Box::new(TagRegistry::sample_registry()));
            let stale_item = WalkYieldItem {
                path: missing_pb.clone(),
                str_path: missing_pb.to_string_lossy().into_owned(),
                filename: "findfmt_win_vanished_toctou_911.py".to_owned(),
                root_path: std::env::temp_dir(),
                prefix: None,
                follow_symlinks: false,
                has_entry: true,
                inherited_match: false,
                classified: RawClassifiedFile {
                    tags: BTreeSet::from(["file".to_owned()]),
                    shebang: None,
                    mime_type: None,
                    is_executable: false,
                    is_dir: false,
                    exists: true,
                    symlink: SymlinkState::NotSymlink,
                    size_bytes: 0,
                    permissions_str: None,
                    uid: None,
                    gid: None,
                    inode: None,
                    device: None,
                    accumulated_size: None,
                    mtime: None,
                    ctime: None,
                    indicator: None,
                },
            };
            let res = refresh_windows_yield_item(py, &path_obj, &cfg, reg, stale_item);
            assert!(res.is_some());
            Ok(())
        })
    }
}
