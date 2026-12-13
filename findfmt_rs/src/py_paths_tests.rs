//! Unit tests for `findfmt_rs::py_paths` error-delivery and pre-stat fallbacks (#590).

use pyo3::types::PyList;

use super::*;

fn build_test_handles(py: Python<'_>, os_strerror: Py<PyAny>) -> PyResult<PyHandles> {
    let builtins = py.import("builtins")?;
    #[cfg(unix)]
    let os_mod = py.import("os")?;
    let pathlib = py.import("pathlib")?;
    let path_cls = pathlib.getattr("Path")?;
    let none = || py.None();
    Ok(PyHandles {
        path_home: path_cls.getattr("home")?.unbind(),
        path_cls: path_cls.unbind(),
        file_info_cls: none(),
        #[cfg(unix)]
        fsencode: os_mod.getattr("fsencode")?.unbind(),
        #[cfg(unix)]
        fsdecode: os_mod.getattr("fsdecode")?.unbind(),
        os_strerror,
        sorted_fn: builtins.getattr("sorted")?.unbind(),
        resolve_user_name: none(),
        resolve_group_name: none(),
        resolve_relative: none(),
        compute_relative_prefix: none(),
        trav_ignore_mod: none(),
        orig_find_global_gitignore: none(),
        orig_find_git_config_excludes: none(),
        orig_shutil_which: none(),
        i18n_gettext: builtins.getattr("str")?.unbind(),
        make_negative_bound_error: none(),
        make_overflow_bound_error: none(),
        make_invalid_pattern_error: none(),
        unsupported_classifier_error_cls: none(),
        normalize_classifier_chain: none(),
        ingest_from_file: none(),
        fallback_find_files: none(),
        unicode_major: 16,
        #[cfg(unix)]
        fs_encoding_is_utf8: true,
    })
}

#[test]
fn deliver_walk_os_error_handles_missing_and_invalid_errno() -> PyResult<()> {
    Python::initialize();
    Python::attach(|py| {
        let builtins = py.import("builtins")?;
        let os_mod = py.import("os")?;
        let handles = build_test_handles(py, os_mod.getattr("strerror")?.unbind())?;

        let captured = PyList::empty(py);
        let append_cb = captured.getattr("append")?.unbind();

        for code in [None, Some(2), Some(999_999_999), Some(-999_999)] {
            deliver_walk_os_error(
                py,
                &handles,
                &append_cb,
                &WalkOsError {
                    raw_errno: code,
                    path: PathBuf::from("/tmp/os_err_case"),
                },
            )?;
        }

        let bad_handles = build_test_handles(py, builtins.getattr("len")?.unbind())?;
        deliver_walk_os_error(
            py,
            &bad_handles,
            &append_cb,
            &WalkOsError {
                raw_errno: Some(1),
                path: PathBuf::from("/tmp/broken_strerror"),
            },
        )?;
        assert_eq!(captured.len(), 5);

        #[cfg(unix)]
        {
            use std::ffi::OsStr;
            use std::os::unix::ffi::OsStrExt;
            let bad_pb = PathBuf::from(OsStr::from_bytes(b"bad_\xff.py"));
            let decoded = pathbuf_to_py_str(py, &handles, &bad_pb)?;
            assert!(!decoded.is_none());
        }

        #[cfg(not(unix))]
        {
            let types_mod = py.import("types")?;
            let sns = types_mod.getattr("SimpleNamespace")?;
            let missing = handles
                .path_cls
                .bind(py)
                .call1(("nonexistent_findfmt_win_stat_target.py",))?;
            assert!(!fetch_windows_pre_stat(py, &missing, None, false).1);

            let bad_ent_kw = PyDict::new(py);
            bad_ent_kw.set_item("is_symlink", builtins.getattr("bool")?)?;
            bad_ent_kw.set_item("stat", builtins.getattr("int")?)?;
            let bad_ent = sns.call((), Some(&bad_ent_kw))?;
            assert!(!fetch_windows_pre_stat(py, &missing, Some(&bad_ent), false).1);
        }

        Ok(())
    })
}
