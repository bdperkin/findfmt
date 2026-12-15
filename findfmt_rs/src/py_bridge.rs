//! `PyO3` FFI bridge converting GIL-free Rust classification outputs into `FileInfo` (#583).

use std::collections::{BTreeSet, HashMap};
use std::path::Path;

use pyo3::prelude::*;
use pyo3::types::{PyList, PyTuple};

use crate::classifier::{
    ClassifierKind, RawClassifiedFile, RawClassifyInput, classify_batch_nogil_with_chain,
    classify_chain_nogil,
};
use crate::py_mime_cache::{MaterializeCaches, optional_mime_snapshot};
#[cfg(not(unix))]
use crate::py_paths::fetch_windows_pre_stat;
use crate::py_paths::{
    PyHandles, compute_relative_py, get_handles, pathbuf_to_py_str, py_path_to_pathbuf,
    windows_pathext_upper,
};
use crate::py_walker_config::extract_optional_u64;
use crate::tags::{FilterCriteria, TagRegistry};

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
    pub accumulated_size: Option<&'a Bound<'py, PyAny>>,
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
    cache: &mut HashMap<u32, Py<PyAny>>,
    resolver: &Py<PyAny>,
) -> PyResult<Bound<'py, PyAny>> {
    let Some(id) = id_opt else {
        return Ok(py.None().into_bound(py));
    };
    if let Some(cached) = cache.get(&id) {
        return Ok(cached.bind(py).clone());
    }
    let owner_name = resolver.bind(py).call1((id,))?;
    cache.insert(id, owner_name.clone().unbind());
    Ok(owner_name)
}

pub(crate) fn build_py_file_info<'py>(
    py: Python<'py>,
    ctx: &FileInfoBuildCtx<'_, 'py>,
    raw_res: RawClassifiedFile,
    caches: &mut MaterializeCaches,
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
    let py_tags = caches.get_or_build_tags(py, raw_res.tags)?;

    let symlink_target_py = match raw_res.symlink.target() {
        Some(t_pb) => {
            let decoded = pathbuf_to_py_str(py, ctx.handles, t_pb)?;
            decoded.call_method1("removeprefix", (r"\\?\",))?
        }
        None => py.None().into_bound(py),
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
    let perms_py = caches.get_or_build_perms(py, raw_res.permissions_str.as_deref());

    // Field order MUST match `dataclasses.fields(FileInfo)` in `src/findfmt/models.py`.
    let positional = [
        resolved_path,
        relative_path,
        py_tags,
        raw_res.shebang.into_pyobject(py)?.into_any(),
        raw_res.mime_type.into_pyobject(py)?.into_any(),
        raw_res
            .is_executable
            .into_pyobject(py)?
            .to_owned()
            .into_any(),
        is_symlink.into_pyobject(py)?.to_owned().into_any(),
        symlink_target_py,
        raw_res.size_bytes.into_pyobject(py)?.into_any(),
        perms_py,
        owner_user,
        owner_group,
        raw_res.inode.into_pyobject(py)?.into_any(),
        raw_res.device.into_pyobject(py)?.into_any(),
        raw_res.accumulated_size.into_pyobject(py)?.into_any(),
        raw_res.mtime.into_pyobject(py)?.into_any(),
        raw_res.ctime.into_pyobject(py)?.into_any(),
        raw_res.indicator.into_pyobject(py)?.into_any(),
    ];
    let args = PyTuple::new(py, positional)?;
    ctx.handles.file_info_cls.bind(py).call(&args, None)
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

/// Execute single-file native classification (`classify_file` and `classify_file_rs`).
pub(crate) fn classify_single_py<'py>(
    py: Python<'py>,
    args: &SingleClassifyArgs<'_, 'py>,
) -> PyResult<Bound<'py, PyAny>> {
    let handles = get_handles(py)?;
    let accumulated_size =
        extract_optional_u64(py, handles, args.accumulated_size, "accumulated_size")?;
    let chain = extract_classifier_chain(py, handles, args.classifiers)?;
    let registry = TagRegistry::global_from_python(py)?;
    let mime_snap = optional_mime_snapshot(py, &chain)?;
    let (pb, str_path, filename, is_abs) = py_path_to_pathbuf(py, handles, args.path)?;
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

    let mut raw_input = RawClassifyInput {
        path: pb,
        str_path,
        filename,
        follow_symlinks: args.follow_symlinks,
        accumulated_size,
        pre_stat,
        pre_guessed_mime: None,
    };
    let pathext = windows_pathext_upper();
    let raw_res = py.detach(|| {
        if let Some(ref snap) = mime_snap {
            raw_input.pre_guessed_mime = Some(snap.guess_mime_type(&raw_input.str_path));
        }
        classify_chain_nogil(&raw_input, &chain, registry, pathext.as_deref())
    });

    let mut caches = MaterializeCaches::new();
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
    let mime_snap = optional_mime_snapshot(py, &chain)?;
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
        let accum_obj = tup.get_item(2)?;
        let accum_opt = extract_optional_u64(py, handles, Some(&accum_obj), "accumulated_size")?;
        let (pb, str_path, filename, is_abs) = py_path_to_pathbuf(py, handles, &path_obj)?;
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
            pre_guessed_mime: None,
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
        if let Some(ref snap) = mime_snap {
            for raw_in in &mut raw_inputs {
                raw_in.pre_guessed_mime = Some(snap.guess_mime_type(&raw_in.str_path));
            }
        }
        classify_batch_nogil_with_chain(
            &raw_inputs,
            &chain,
            filter_ref,
            registry,
            pathext.as_deref(),
        )
    });

    let out = PyList::empty(py);
    let mut caches = MaterializeCaches::new();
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
