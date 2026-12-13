//! Cached `Arc<MimeSnapshot>` and per-iterator Python object caches for `PyO3` FFI (#911).

use std::collections::{BTreeSet, HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::{Arc, Mutex, PoisonError};

use pyo3::gc::{PyTraverseError, PyVisit};
use pyo3::prelude::*;
use pyo3::types::{PyDict, PyFrozenSet, PyString, PyTuple};

use crate::classifier::{ClassifierKind, chain_uses_python_mimetypes};
use crate::py_paths::{PyHandles, pathbuf_to_py_path};
use crate::walker_types::MimeSnapshot;

#[derive(Clone, Copy, Eq, PartialEq)]
struct MimeDbKey {
    db_ptr: usize,
    strict_ptr: usize,
    strict_len: usize,
    suffix_ptr: usize,
    suffix_len: usize,
    enc_ptr: usize,
    enc_len: usize,
}

static MIME_SNAPSHOT_CACHE: Mutex<Option<(MimeDbKey, Arc<MimeSnapshot>)>> = Mutex::new(None);

fn py_str_map_matches(py_dict: &Bound<'_, PyDict>, cached: &HashMap<String, String>) -> bool {
    py_dict
        .iter()
        .filter_map(|(k, v)| {
            let ks = k.cast::<PyString>().ok().and_then(|s| s.to_str().ok());
            let vs = v.cast::<PyString>().ok().and_then(|s| s.to_str().ok());
            ks.zip(vs)
                .map(|(k_s, v_s)| cached.get(k_s).map(String::as_str) == Some(v_s))
        })
        .try_fold(0usize, |acc, ok| ok.then_some(acc + 1))
        == Some(cached.len())
}

fn py_str_set_matches(py_dict: &Bound<'_, PyDict>, cached: &HashSet<String>) -> bool {
    py_dict
        .iter()
        .filter_map(|(k, _)| {
            k.cast::<PyString>()
                .ok()
                .and_then(|s| s.to_str().ok())
                .map(|k_s| cached.contains(k_s))
        })
        .try_fold(0usize, |acc, ok| ok.then_some(acc + 1))
        == Some(cached.len())
}

/// Return a cached `Arc<MimeSnapshot>` synchronized with Python's live `mimetypes._db`.
pub(crate) fn cached_mime_snapshot(py: Python<'_>) -> PyResult<Arc<MimeSnapshot>> {
    let mime_mod = py.import("mimetypes")?;
    if mime_mod.getattr("_db")?.is_none() {
        mime_mod.call_method0("init")?;
    }
    let db = mime_mod.getattr("_db")?;
    let types_map_tuple = db.getattr("types_map")?.cast_into::<PyTuple>()?;
    let strict_py = types_map_tuple.get_item(1)?.cast_into::<PyDict>()?;
    let suffix_py = db.getattr("suffix_map")?.cast_into::<PyDict>()?;
    let enc_py = db.getattr("encodings_map")?.cast_into::<PyDict>()?;

    let key = MimeDbKey {
        db_ptr: db.as_ptr() as usize,
        strict_ptr: strict_py.as_ptr() as usize,
        strict_len: strict_py.len(),
        suffix_ptr: suffix_py.as_ptr() as usize,
        suffix_len: suffix_py.len(),
        enc_ptr: enc_py.as_ptr() as usize,
        enc_len: enc_py.len(),
    };

    let candidate = {
        let guard = MIME_SNAPSHOT_CACHE
            .lock()
            .unwrap_or_else(PoisonError::into_inner);
        guard
            .as_ref()
            .filter(|(cached_key, _)| *cached_key == key)
            .map(|(_, snap)| Arc::clone(snap))
    };
    if let Some(snap) = candidate
        && py_str_map_matches(&strict_py, &snap.strict)
        && py_str_map_matches(&suffix_py, &snap.suffixes)
        && py_str_set_matches(&enc_py, &snap.encodings)
    {
        return Ok(snap);
    }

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
    let built = Arc::new(MimeSnapshot {
        strict,
        suffixes,
        encodings,
    });
    let mut guard = MIME_SNAPSHOT_CACHE
        .lock()
        .unwrap_or_else(PoisonError::into_inner);
    *guard = Some((key, Arc::clone(&built)));
    Ok(built)
}

/// Return a cached `Arc<MimeSnapshot>` only when `chain` requires Python `mimetypes._db`.
pub(crate) fn optional_mime_snapshot(
    py: Python<'_>,
    chain: &[ClassifierKind],
) -> PyResult<Option<Arc<MimeSnapshot>>> {
    if chain_uses_python_mimetypes(chain) {
        Ok(Some(cached_mime_snapshot(py)?))
    } else {
        Ok(None)
    }
}

#[cfg(windows)]
pub(crate) fn windows_pathext_upper() -> Option<Vec<String>> {
    const DEFAULT_PATHEXT: &str = ".COM;.EXE;.BAT;.CMD;.VBS;.JS;.WS;.MSC";
    let env_val = std::env::var("PATHEXT").ok();
    Some(crate::metadata::parse_pathext_upper(
        env_val.as_deref().unwrap_or(DEFAULT_PATHEXT),
    ))
}

#[cfg(not(windows))]
pub(crate) const fn windows_pathext_upper() -> Option<Vec<String>> {
    None
}

/// Reusable per-iterator Python object caches (owners, permissions, tag frozensets, root/prefix).
#[derive(Default)]
pub(crate) struct MaterializeCaches {
    pub uid: HashMap<u32, Py<PyAny>>,
    pub gid: HashMap<u32, Py<PyAny>>,
    pub perms: HashMap<String, Py<PyAny>>,
    pub tags: HashMap<BTreeSet<String>, Py<PyAny>>,
    pub root_path: Option<(PathBuf, Py<PyAny>)>,
    pub prefix_path: Option<(PathBuf, Py<PyAny>)>,
}

impl MaterializeCaches {
    pub(crate) fn new() -> Self {
        Self::default()
    }

    pub(crate) fn visit_gc(&self, visit: &PyVisit<'_>) -> Result<(), PyTraverseError> {
        for obj in self.uid.values() {
            visit.call(obj)?;
        }
        for obj in self.gid.values() {
            visit.call(obj)?;
        }
        for obj in self.perms.values() {
            visit.call(obj)?;
        }
        for obj in self.tags.values() {
            visit.call(obj)?;
        }
        for (_, obj) in self.root_path.iter().chain(self.prefix_path.iter()) {
            visit.call(obj)?;
        }
        Ok(())
    }

    pub(crate) fn get_or_build_root_obj<'py>(
        &mut self,
        py: Python<'py>,
        handles: &PyHandles,
        root: &Path,
    ) -> PyResult<Bound<'py, PyAny>> {
        if let Some((ref cached_pb, ref obj)) = self.root_path
            && cached_pb == root
        {
            return Ok(obj.bind(py).clone());
        }
        let built = pathbuf_to_py_path(py, handles, root)?;
        self.root_path = Some((root.to_path_buf(), built.clone().unbind()));
        Ok(built)
    }

    pub(crate) fn get_or_build_prefix_obj<'py>(
        &mut self,
        py: Python<'py>,
        handles: &PyHandles,
        prefix: Option<&Path>,
    ) -> PyResult<Option<Bound<'py, PyAny>>> {
        let Some(pfx) = prefix else {
            return Ok(None);
        };
        if let Some((ref cached_pb, ref obj)) = self.prefix_path
            && cached_pb == pfx
        {
            return Ok(Some(obj.bind(py).clone()));
        }
        let built = pathbuf_to_py_path(py, handles, pfx)?;
        self.prefix_path = Some((pfx.to_path_buf(), built.clone().unbind()));
        Ok(Some(built))
    }

    pub(crate) fn get_or_build_perms<'py>(
        &mut self,
        py: Python<'py>,
        perms_opt: Option<&str>,
    ) -> Bound<'py, PyAny> {
        let Some(perms) = perms_opt else {
            return py.None().into_bound(py);
        };
        if let Some(cached) = self.perms.get(perms) {
            return cached.bind(py).clone();
        }
        let py_str = PyString::new(py, perms).into_any();
        self.perms.insert(perms.to_owned(), py_str.clone().unbind());
        py_str
    }

    pub(crate) fn get_or_build_tags<'py>(
        &mut self,
        py: Python<'py>,
        tags: BTreeSet<String>,
    ) -> PyResult<Bound<'py, PyAny>> {
        if let Some(cached) = self.tags.get(&tags) {
            return Ok(cached.bind(py).clone());
        }
        let py_set = PyFrozenSet::new(py, tags.iter().map(String::as_str))?.into_any();
        self.tags.insert(tags, py_set.clone().unbind());
        Ok(py_set)
    }
}
