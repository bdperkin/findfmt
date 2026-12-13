//! Unit tests for `findfmt_rs::walker_filter` (#582, #590).

use std::env;
use std::ffi::OsString;
use std::fs;
use std::path::Path;

use super::*;
use crate::metadata::{has_windows_exec_suffix, parse_pathext_upper};

#[test]
fn windows_exec_suffix_and_pathext_parsing() {
    assert!(has_windows_exec_suffix(".exe"));
    assert!(has_windows_exec_suffix(".CMD"));
    assert!(has_windows_exec_suffix("tool.EXE"));
    assert!(has_windows_exec_suffix("é.bat"));
    assert!(has_windows_exec_suffix("legacy.CoM"));
    assert!(!has_windows_exec_suffix("exe"));
    assert!(!has_windows_exec_suffix("script.py"));

    assert_eq!(
        parse_pathext_upper(" .com ; exe ;; .Py "),
        vec![".COM", ".EXE", ".PY"]
    );
}

#[test]
fn filter_helpers_cover_missing_dirs_relative_fallbacks_and_untyped_entries()
-> Result<(), Box<dyn std::error::Error>> {
    let tmp = env::temp_dir().join(format!("findfmt_rs_wf_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    fs::create_dir_all(&tmp)?;
    let reg_file = tmp.join("a.py");
    fs::write(&reg_file, b"x = 1\n")?;

    assert!(is_valid_descent_dir(&tmp.join("vanished_dir"), false));
    assert!(!is_valid_descent_dir(&reg_file, false));
    assert_eq!(
        resolve_relative_pathbuf(Path::new("/outside/a.py"), Path::new("/root"), None),
        Path::new("/outside/a.py")
    );
    assert_eq!(
        resolve_relative_pathbuf(&tmp, &tmp, Some(Path::new("pfx"))),
        Path::new("pfx/.")
    );
    assert!(matches!(
        check_entry_device_and_stat(&reg_file, false, false, None, None),
        DeviceCheck::Keep(_)
    ));

    let cfg = WalkConfig {
        active_ignore_sources: Vec::new(),
        custom_gitignore_file: None,
        ignore_files: Vec::new(),
        scope: crate::walker_types::WalkScope {
            include_hidden: true,
            follow_symlinks: false,
            dirs_only: false,
        },
        bounds: crate::walker_types::WalkBounds {
            one_file_system: false,
            prune_empty: false,
            accumulate_size: false,
            max_depth: None,
            file_limit: None,
        },
        sort: crate::walker_types::WalkSort {
            sort_by: crate::walker_types::WalkSortKey::Name,
            reverse_sort: false,
            dirs_first: false,
            ignore_case: false,
        },
        filter: crate::tags::FilterCriteria::default(),
        matcher: crate::patterns::PatternMatcher::default(),
        home_dir: None,
        pathext_upper: None,
        unicode_major: 16,
        mime_snapshot: std::sync::Arc::default(),
        classifiers: vec![crate::classifier::ClassifierKind::Identify],
    };

    let untyped_file = ScannedEntry {
        path: reg_file.clone(),
        file_name: OsString::from("a.py"),
        file_type: None,
        cached_stat: None,
    };
    let filtered = filter_entry_nogil(&untyped_file, &cfg, &[], None, &tmp);
    assert!(filtered.is_some_and(|f| f.kind == EntryKind::RegularFile));

    let actual_dev = resolve_device_id(&reg_file, false, false).ok_or("dev")?;
    let mut xdev_cfg = cfg.clone();
    xdev_cfg.bounds.one_file_system = true;
    assert!(
        filter_entry_nogil(&untyped_file, &xdev_cfg, &[], Some(actual_dev ^ 1), &tmp).is_none()
    );
    let cached_untyped = ScannedEntry {
        path: reg_file.clone(),
        file_name: OsString::from("a.py"),
        file_type: None,
        cached_stat: Some(RawStat::from_std_metadata(&fs::symlink_metadata(
            &reg_file,
        )?)),
    };
    assert!(filter_entry_nogil(&cached_untyped, &xdev_cfg, &[], Some(actual_dev), &tmp).is_some());
    assert!(matches!(
        check_entry_device_and_stat(&reg_file, true, false, Some(actual_dev), None),
        DeviceCheck::Keep(_)
    ));

    assert!(resolve_device_id(&reg_file, false, false).is_some());
    assert!(resolve_device_id(&reg_file, true, false).is_some());
    let missing_in = build_raw_classify_input(tmp.join("missing.py"), false, None, &cfg);
    assert_eq!(missing_in.filename, "missing.py");
    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}

#[test]
fn filter_untyped_dir_other_and_missing_device() -> Result<(), Box<dyn std::error::Error>> {
    let guard = crate::walker_prune::tests::TestDirGuard::new("findfmt_rs_wfu");
    fs::create_dir_all(&guard.path)?;
    let cfg = crate::walker::tests::base_walk_cfg();
    assert!(matches!(
        check_entry_device_and_stat(
            &guard.path.join("never_created"),
            false,
            false,
            Some(1),
            None,
        ),
        DeviceCheck::Excluded
    ));
    let untyped_dir = ScannedEntry {
        path: guard.path.clone(),
        file_name: OsString::from("sub"),
        file_type: None,
        cached_stat: None,
    };
    assert!(
        filter_entry_nogil(&untyped_dir, &cfg, &[], None, &guard.path)
            .is_some_and(|f| f.kind == EntryKind::Dir)
    );
    #[cfg(unix)]
    assert!(
        filter_entry_nogil(
            &ScannedEntry {
                path: PathBuf::from("/dev/null"),
                file_name: OsString::from("null"),
                file_type: None,
                cached_stat: None,
            },
            &cfg,
            &[],
            None,
            Path::new("/dev"),
        )
        .is_some_and(|f| f.kind == EntryKind::Other)
    );
    Ok(())
}

#[test]
fn filter_symlink_and_device_edges() -> Result<(), Box<dyn std::error::Error>> {
    let guard = crate::walker_prune::tests::TestDirGuard::new("findfmt_rs_wfs");
    let tmp = &guard.path;
    fs::create_dir_all(tmp)?;
    let reg_file = tmp.join("a.py");
    fs::write(&reg_file, b"x = 1\n")?;
    let cfg = WalkConfig {
        active_ignore_sources: Vec::new(),
        custom_gitignore_file: None,
        ignore_files: Vec::new(),
        scope: crate::walker_types::WalkScope {
            include_hidden: true,
            follow_symlinks: false,
            dirs_only: false,
        },
        bounds: crate::walker_types::WalkBounds {
            one_file_system: false,
            prune_empty: false,
            accumulate_size: false,
            max_depth: None,
            file_limit: None,
        },
        sort: crate::walker_types::WalkSort {
            sort_by: crate::walker_types::WalkSortKey::Name,
            reverse_sort: false,
            dirs_first: false,
            ignore_case: false,
        },
        filter: crate::tags::FilterCriteria::default(),
        matcher: crate::patterns::PatternMatcher::default(),
        home_dir: None,
        pathext_upper: None,
        unicode_major: 16,
        mime_snapshot: std::sync::Arc::default(),
        classifiers: vec![crate::classifier::ClassifierKind::Identify],
    };

    #[cfg(windows)]
    {
        let broken = tmp.join("broken_win.py");
        if std::os::windows::fs::symlink_file(tmp.join("no_target.py"), &broken).is_ok() {
            let broken_in = build_raw_classify_input(broken.clone(), true, None, &cfg);
            assert!(broken_in.pre_stat.is_some_and(|s| s.0 && !s.1));
            let mut follow_cfg = cfg.clone();
            follow_cfg.scope.follow_symlinks = true;
            let untyped_broken = ScannedEntry {
                path: broken,
                file_name: OsString::from("broken_win.py"),
                file_type: None,
                cached_stat: None,
            };
            assert!(filter_entry_nogil(&untyped_broken, &follow_cfg, &[], None, tmp).is_none());
        }
        let sym_ok = tmp.join("sym_ok.py");
        if std::os::windows::fs::symlink_file(&reg_file, &sym_ok).is_ok() {
            let untyped_sym = ScannedEntry {
                path: sym_ok,
                file_name: OsString::from("sym_ok.py"),
                file_type: None,
                cached_stat: None,
            };
            let sym_res = filter_entry_nogil(&untyped_sym, &cfg, &[], None, tmp);
            assert!(sym_res.is_some_and(|f| f.kind == EntryKind::SymlinkFile));
        }
    }

    #[cfg(unix)]
    {
        use std::os::unix::fs::symlink;
        let sym = tmp.join("sym.py");
        symlink(&reg_file, &sym)?;
        assert!(resolve_device_id(&sym, true, false).is_some());
        let untyped_sym = ScannedEntry {
            path: sym,
            file_name: OsString::from("sym.py"),
            file_type: None,
            cached_stat: None,
        };
        let sym_res = filter_entry_nogil(&untyped_sym, &cfg, &[], None, tmp);
        assert!(sym_res.is_some_and(|f| f.kind == EntryKind::SymlinkFile));
    }
    Ok(())
}

#[test]
fn walker_mimetypes_chain_bypasses_identify_prefilter() -> Result<(), Box<dyn std::error::Error>> {
    use std::collections::{HashMap, HashSet, VecDeque};
    use std::sync::Arc;

    use crate::patterns::PatternMatcher;
    use crate::tags::TagRegistry;
    use crate::walker::NativeWalker;
    use crate::walker_prune::PruneSearch;
    use crate::walker_prune_inspect::{PruneInspectCtx, inspect_prune_dir};
    use crate::walker_step::{ActiveRootState, BatchTarget, CandidateBatch, drain_candidate_batch};
    use crate::walker_types::{GlobalIgnoreResolution, RootTarget, WalkEvent};

    let guard = crate::walker_prune::tests::TestDirGuard::new("findfmt_rs_wkm");
    let tmp = &guard.path;
    fs::create_dir_all(tmp)?;
    fs::write(tmp.join("hit.py"), b"x = 1\n")?;
    let reg = Box::leak(Box::new(TagRegistry::sample_registry()));
    let specs: Arc<[ScopedIgnoreSpec]> = Arc::from([]);

    let mut mime_cfg = crate::walker::tests::base_walk_cfg();
    mime_cfg.classifiers = vec![crate::classifier::ClassifierKind::Mimetypes];
    Arc::make_mut(&mut mime_cfg.mime_snapshot)
        .strict
        .insert(".py".into(), "text/x-python".into());
    mime_cfg.filter.include_tags.insert("text".into());
    mime_cfg.filter.exclude_tags.insert("python".into());
    assert!(!mime_cfg.is_default_identify_only());
    let mut mime_walker = NativeWalker::new(
        mime_cfg.clone(),
        reg,
        vec![RootTarget {
            resolved_root: Some(tmp.clone()),
            prefix: None,
            global_gitignore: GlobalIgnoreResolution::ResolvedNone,
            initial_error: None,
        }],
    );
    let batch = mime_walker.next_batch(8);
    assert!(matches!(
        batch.first(),
        Some(WalkEvent::Item(item))
            if item.filename == "hit.py"
                && item.classified.mime_type.as_deref() == Some("text/x-python")
    ));

    mime_cfg.scope.dirs_only = true;
    mime_cfg.bounds.prune_empty = true;
    let mut mime_memo = HashMap::new();
    let mut pevs = Vec::new();
    let mut mime_search = PruneSearch::new(tmp.clone(), Arc::clone(&specs), 1, false);
    let mut mime_ctx = PruneInspectCtx {
        base_root: tmp,
        root_dev: None,
        config: &mime_cfg,
        registry: reg,
        memo: &mut mime_memo,
        events: &mut pevs,
    };
    assert!(inspect_prune_dir(
        &mut mime_search,
        tmp,
        &specs,
        1,
        false,
        &mut mime_ctx,
    ));

    let swapped_entry = tmp.join("swapped_to_dir.py");
    fs::create_dir(&swapped_entry)?;
    let mut excl_cfg = crate::walker::tests::base_walk_cfg();
    excl_cfg.matcher =
        PatternMatcher::try_new_for_unicode(&[], &["swapped_to_dir.py/".into()], false, false, 16)
            .unwrap_or_default();
    let swapped_target = BatchTarget {
        path: swapped_entry,
        is_symlink: false,
        known_regular: false,
        cached_stat: None,
    };
    let mut toctou_state = ActiveRootState {
        base_root: tmp.clone(),
        prefix: None,
        root_dev: None,
        visited_dirs: HashSet::new(),
        accumulated_sizes: None,
        prune_memo: HashMap::new(),
        stack: Vec::new(),
        pending_batch: Some(CandidateBatch {
            targets: VecDeque::from([swapped_target]),
            active_prune: None,
            specs: Arc::clone(&specs),
            depth: 0,
            inherited_match: false,
        }),
        pending_subdir_prune: None,
    };
    let mut excl_evs = Vec::new();
    drain_candidate_batch(&excl_cfg, reg, &mut toctou_state, &mut excl_evs, 4);
    assert!(excl_evs.is_empty());
    Ok(())
}
