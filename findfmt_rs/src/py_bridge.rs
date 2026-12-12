//! `PyO3` FFI bridge converting GIL-free Rust classification outputs into `FileInfo` (#583).

use std::collections::{BTreeSet, HashMap};
use std::path::Path;

use pyo3::prelude::*;
use pyo3::types::{PyDict, PyFrozenSet, PyList};

use crate::classifier::{
    ClassifierKind, RawClassifiedFile, RawClassifyInput, chain_uses_python_mimetypes,
    classify_batch_nogil_with_chain, classify_chain_nogil,
};
#[cfg(not(unix))]
use crate::py_paths::fetch_windows_pre_stat;
use crate::py_paths::{
    PyHandles, compute_relative_py, get_handles, pathbuf_to_py_str, py_path_to_pathbuf,
    windows_pathext_upper,
};
use crate::tags::{FilterCriteria, LiveMimeDb, TagRegistry};

pub(crate) struct OwnerCaches<'py> {
    pub uid: HashMap<u32, Bound<'py, PyAny>>,
    pub gid: HashMap<u32, Bound<'py, PyAny>>,
}

impl OwnerCaches<'_> {
    pub(crate) fn new() -> Self {
        Self {
            uid: HashMap::new(),
            gid: HashMap::new(),
        }
    }
}

pub(crate) struct FileInfoBuildCtx<'a, 'py> {
    pub handles: &'a PyHandles,
    pub path_obj: &'a Bound<'py, PyAny>,
    pub raw_input: &'a RawClassifyInput,
    pub is_abs: bool,
    pub has_entry: bool,
    pub root_pair: Option<(&'a Bound<'py, PyAny>, &'a Path)>,
    pub prefix_pair: Option<(&'a Bound<'py, PyAny>, &'a Path)>,
}

pub(crate) struct SingleClassifyArgs<'a, 'py> {
    pub path: &'a Bound<'py, PyAny>,
    pub root_path: Option<&'a Bound<'py, PyAny>>,
    pub prefix: Option<&'a Bound<'py, PyAny>>,
    pub accumulated_size: Option<u64>,
    pub entry: Option<&'a Bound<'py, PyAny>>,
    pub follow_symlinks: bool,
    pub classifiers: Option<&'a Bound<'py, PyAny>>,
}

pub(crate) struct BatchClassifyArgs<'a, 'py> {
    pub candidates: &'a Bound<'py, PyAny>,
    pub root_path: Option<&'a Bound<'py, PyAny>>,
    pub prefix: Option<&'a Bound<'py, PyAny>>,
    pub follow_symlinks: bool,
    pub include_tags: Option<&'a Bound<'py, PyAny>>,
    pub exclude_tags: Option<&'a Bound<'py, PyAny>>,
    pub all_tags: bool,
    pub shebang_filter: Option<String>,
    pub classifiers: Option<&'a Bound<'py, PyAny>>,
}

fn resolve_owner_cached<'py>(
    py: Python<'py>,
    id_opt: Option<u32>,
    cache: &mut HashMap<u32, Bound<'py, PyAny>>,
    resolver: &Py<PyAny>,
) -> PyResult<Option<Bound<'py, PyAny>>> {
    let Some(id) = id_opt else {
        return Ok(None);
    };
    if let Some(cached) = cache.get(&id) {
        return Ok(Some(cached.clone()));
    }
    let owner_name = resolver.bind(py).call1((id,))?;
    cache.insert(id, owner_name.clone());
    Ok(Some(owner_name))
}

pub(crate) fn build_py_file_info<'py>(
    py: Python<'py>,
    ctx: &FileInfoBuildCtx<'_, 'py>,
    raw_res: RawClassifiedFile,
    caches: &mut OwnerCaches<'py>,
) -> PyResult<Bound<'py, PyAny>> {
    let is_symlink = raw_res.is_symlink();
    let resolved_path = if !ctx.has_entry && !is_symlink && raw_res.exists && !ctx.is_abs {
        ctx.path_obj.call_method0("resolve")?
    } else {
        ctx.path_obj.clone()
    };
    let relative_path = compute_relative_py(
        py,
        ctx.handles,
        ctx.path_obj,
        &ctx.raw_input.path,
        ctx.root_pair,
        ctx.prefix_pair,
    )?;
    let py_tags = PyFrozenSet::new(py, raw_res.tags.iter().map(String::as_str))?;

    let symlink_target_py: Option<Bound<'py, PyAny>> = match raw_res.symlink_target() {
        Some(t_pb) => {
            let decoded = pathbuf_to_py_str(py, ctx.handles, t_pb)?;
            Some(decoded.call_method1("removeprefix", (r"\\?\",))?)
        }
        None => None,
    };

    let owner_user = resolve_owner_cached(
        py,
        raw_res.uid,
        &mut caches.uid,
        &ctx.handles.resolve_user_name,
    )?;
    let owner_group = resolve_owner_cached(
        py,
        raw_res.gid,
        &mut caches.gid,
        &ctx.handles.resolve_group_name,
    )?;

    let kwargs = PyDict::new(py);
    kwargs.set_item("path", resolved_path)?;
    kwargs.set_item("relative_path", relative_path)?;
    kwargs.set_item("tags", py_tags)?;
    kwargs.set_item("shebang", raw_res.shebang)?;
    kwargs.set_item("mime_type", raw_res.mime_type)?;
    kwargs.set_item("is_executable", raw_res.is_executable)?;
    kwargs.set_item("is_symlink", is_symlink)?;
    kwargs.set_item("symlink_target", symlink_target_py)?;
    kwargs.set_item("size_bytes", raw_res.size_bytes)?;
    kwargs.set_item("permissions_str", raw_res.permissions_str)?;
    kwargs.set_item("owner_user", owner_user)?;
    kwargs.set_item("owner_group", owner_group)?;
    kwargs.set_item("inode", raw_res.inode)?;
    kwargs.set_item("device", raw_res.device)?;
    kwargs.set_item("accumulated_size", raw_res.accumulated_size)?;
    kwargs.set_item("mtime", raw_res.mtime)?;
    kwargs.set_item("ctime", raw_res.ctime)?;
    kwargs.set_item("indicator", raw_res.indicator)?;

    ctx.handles.file_info_cls.bind(py).call((), Some(&kwargs))
}

pub(crate) fn extract_classifier_chain<'py>(
    py: Python<'py>,
    handles: &PyHandles,
    classifiers_obj: Option<&Bound<'py, PyAny>>,
) -> PyResult<Vec<ClassifierKind>> {
    let Some(raw) = classifiers_obj else {
        return Ok(vec![ClassifierKind::Identify]);
    };
    let normalized = handles.normalize_classifier_chain.bind(py).call1((raw,))?;
    let mut chain = Vec::new();
    for item in normalized.try_iter()? {
        let name: String = item?.extract()?;
        let Some(kind) = ClassifierKind::from_name(&name) else {
            let err = handles
                .unsupported_classifier_error_cls
                .bind(py)
                .call1((
                    name,
                    "file_format, identify, infer, magika, mime_guess, mimetype_detector, mimetypes, tree_magic",
                ))?;
            return Err(PyErr::from_value(err));
        };
        chain.push(kind);
    }
    Ok(chain)
}

fn optional_live_mime_db<'py>(
    py: Python<'py>,
    chain: &[ClassifierKind],
) -> PyResult<Option<LiveMimeDb<'py>>> {
    if chain_uses_python_mimetypes(chain) {
        Ok(Some(LiveMimeDb::from_python(py)?))
    } else {
        Ok(None)
    }
}

/// Execute single-file native classification (`classify_file` and `classify_file_rs`).
pub(crate) fn classify_single_py<'py>(
    py: Python<'py>,
    args: &SingleClassifyArgs<'_, 'py>,
) -> PyResult<Bound<'py, PyAny>> {
    let handles = get_handles(py)?;
    let chain = extract_classifier_chain(py, handles, args.classifiers)?;
    let registry = TagRegistry::global_from_python(py)?;
    let mime_db = optional_live_mime_db(py, &chain)?;
    let (pb, str_path, filename, is_abs) = py_path_to_pathbuf(py, handles, args.path)?;
    let pre_guessed_mime = mime_db.as_ref().map(|db| db.guess_mime_type(&str_path));
    let root_decoded = match args.root_path {
        Some(rp) => Some((rp, py_path_to_pathbuf(py, handles, rp)?.0)),
        None => None,
    };
    let prefix_decoded = match args.prefix {
        Some(pf) => Some((pf, py_path_to_pathbuf(py, handles, pf)?.0)),
        None => None,
    };
    #[cfg(not(unix))]
    let pre_stat = Some(fetch_windows_pre_stat(
        py,
        args.path,
        args.entry,
        args.follow_symlinks,
    ));
    #[cfg(unix)]
    let pre_stat = None;

    let raw_input = RawClassifyInput {
        path: pb,
        str_path,
        filename,
        follow_symlinks: args.follow_symlinks,
        accumulated_size: args.accumulated_size,
        pre_stat,
        pre_guessed_mime,
    };
    let pathext = windows_pathext_upper();
    let raw_res =
        py.detach(|| classify_chain_nogil(&raw_input, &chain, registry, pathext.as_deref()));

    let mut caches = OwnerCaches::new();
    let ctx = FileInfoBuildCtx {
        handles,
        path_obj: args.path,
        raw_input: &raw_input,
        is_abs,
        has_entry: args.entry.is_some(),
        root_pair: root_decoded.as_ref().map(|(o, p)| (*o, p.as_path())),
        prefix_pair: prefix_decoded.as_ref().map(|(o, p)| (*o, p.as_path())),
    };
    build_py_file_info(py, &ctx, raw_res, &mut caches)
}

pub(crate) fn extract_tag_set(opt: Option<&Bound<'_, PyAny>>) -> PyResult<BTreeSet<String>> {
    let Some(obj) = opt else {
        return Ok(BTreeSet::new());
    };
    obj.try_iter()?
        .map(|item| Ok(item?.extract::<String>()?.trim().to_lowercase()))
        .collect()
}

/// Execute combined batch header classification + tag/shebang filtering in a single GIL-released pass.
pub(crate) fn classify_batch_py<'py>(
    py: Python<'py>,
    args: BatchClassifyArgs<'_, 'py>,
) -> PyResult<Bound<'py, PyList>> {
    let handles = get_handles(py)?;
    let chain = extract_classifier_chain(py, handles, args.classifiers)?;
    let registry = TagRegistry::global_from_python(py)?;
    let mime_db = optional_live_mime_db(py, &chain)?;
    let root_decoded = match args.root_path {
        Some(rp) => Some((rp, py_path_to_pathbuf(py, handles, rp)?.0)),
        None => None,
    };
    let prefix_decoded = match args.prefix {
        Some(pf) => Some((pf, py_path_to_pathbuf(py, handles, pf)?.0)),
        None => None,
    };

    let mut py_items: Vec<(Bound<'py, PyAny>, bool, bool)> = Vec::new();
    let mut raw_inputs: Vec<RawClassifyInput> = Vec::new();
    for elem in args.candidates.try_iter()? {
        let tup = elem?;
        let path_obj = tup.get_item(0)?;
        let entry_obj = tup.get_item(1)?;
        let has_entry = !entry_obj.is_none();
        let accum_opt: Option<u64> = tup.get_item(2)?.extract()?;
        let (pb, str_path, filename, is_abs) = py_path_to_pathbuf(py, handles, &path_obj)?;
        let pre_guessed_mime = mime_db.as_ref().map(|db| db.guess_mime_type(&str_path));
        #[cfg(not(unix))]
        let pre_stat = Some(fetch_windows_pre_stat(
            py,
            &path_obj,
            has_entry.then_some(&entry_obj),
            args.follow_symlinks,
        ));
        #[cfg(unix)]
        let pre_stat = None;

        py_items.push((path_obj, is_abs, has_entry));
        raw_inputs.push(RawClassifyInput {
            path: pb,
            str_path,
            filename,
            follow_symlinks: args.follow_symlinks,
            accumulated_size: accum_opt,
            pre_stat,
            pre_guessed_mime,
        });
    }

    let criteria = FilterCriteria {
        include_tags: extract_tag_set(args.include_tags)?,
        exclude_tags: extract_tag_set(args.exclude_tags)?,
        all_tags: args.all_tags,
        shebang_filter: args.shebang_filter,
    };
    let filter_ref = criteria.is_active().then_some(&criteria);
    let pathext = windows_pathext_upper();

    let matched = py.detach(|| {
        classify_batch_nogil_with_chain(
            &raw_inputs,
            &chain,
            filter_ref,
            registry,
            pathext.as_deref(),
        )
    });

    let out = PyList::empty(py);
    let mut caches = OwnerCaches::new();
    for (idx, raw_res) in matched {
        let (ref path_obj, is_abs, has_entry) = py_items[idx];
        let ctx = FileInfoBuildCtx {
            handles,
            path_obj,
            raw_input: &raw_inputs[idx],
            is_abs,
            has_entry,
            root_pair: root_decoded.as_ref().map(|(o, p)| (*o, p.as_path())),
            prefix_pair: prefix_decoded.as_ref().map(|(o, p)| (*o, p.as_path())),
        };
        out.append(build_py_file_info(py, &ctx, raw_res, &mut caches)?)?;
    }
    Ok(out)
}
