//! Unit tests for `walker`, `walker_descent`, `walker_prune_inspect`, and `walker_step` (#590).

use std::collections::{BTreeSet, HashMap, HashSet};
use std::fs;
use std::sync::Arc;

use super::*;
use crate::classifier::classify_one_nogil;
use crate::ignore_sources::ScopedIgnoreSpec;
use crate::patterns::PatternMatcher;
use crate::tags::{FilterCriteria, TagRegistry};
use crate::walker_prune::tests::TestDirGuard;
use crate::walker_prune::{PruneFrame, PrunePoll, PruneSearch};
use crate::walker_prune_inspect::{PruneInspectCtx, inspect_prune_dir};
use crate::walker_step::{ActiveRootState, drain_candidate_batch, partition_filtered_entry};
use crate::walker_types::{
    GlobalIgnoreResolution, MimeSnapshot, PruneCache, WalkBounds, WalkConfig, WalkOsError,
    WalkScope, WalkSort, WalkSortKey,
};

pub(crate) fn base_walk_cfg() -> WalkConfig {
    WalkConfig {
        active_ignore_sources: Vec::new(),
        custom_gitignore_file: None,
        ignore_files: Vec::new(),
        scope: WalkScope {
            include_hidden: false,
            follow_symlinks: false,
            dirs_only: false,
        },
        bounds: WalkBounds {
            one_file_system: false,
            prune_empty: false,
            accumulate_size: false,
            max_depth: None,
            file_limit: None,
        },
        sort: WalkSort {
            sort_by: WalkSortKey::Name,
            reverse_sort: false,
            dirs_first: false,
            ignore_case: false,
        },
        filter: FilterCriteria::default(),
        matcher: PatternMatcher::default(),
        home_dir: None,
        pathext_upper: None,
        unicode_major: 16,
        mime_snapshot: MimeSnapshot::default(),
        classifiers: vec![crate::classifier::ClassifierKind::Identify],
    }
}

fn make_root(resolved_root: Option<PathBuf>, initial_error: Option<WalkOsError>) -> RootTarget {
    RootTarget {
        resolved_root,
        prefix: None,
        global_gitignore: GlobalIgnoreResolution::ResolvedNone,
        initial_error,
    }
}

#[test]
fn walker_overflow_single_file_root_errors_and_drain_noop() -> Result<(), Box<dyn std::error::Error>>
{
    let guard = TestDirGuard::new("findfmt_rs_wk1");
    let tmp = &guard.path;
    fs::create_dir_all(tmp)?;
    let f1 = tmp.join("a.py");
    let f2 = tmp.join("b.txt");
    fs::write(&f1, b"print(1)\n")?;
    fs::write(&f2, b"hello\n")?;

    let reg = Box::leak(Box::new(TagRegistry::sample_registry()));
    let cfg = base_walk_cfg();
    let err_root = make_root(
        None,
        Some(WalkOsError {
            path: tmp.join("missing"),
            raw_errno: Some(2),
        }),
    );
    let ok_root = make_root(
        Some(f1.clone()),
        Some(WalkOsError {
            path: tmp.clone(),
            raw_errno: None,
        }),
    );
    let vanished_root = make_root(Some(tmp.join("vanished_dir")), None);
    let dir_root = make_root(Some(tmp.clone()), None);

    let mut walker = NativeWalker::new(
        cfg.clone(),
        reg,
        vec![err_root, ok_root, vanished_root, dir_root],
    );
    let b1 = walker.next_batch(1);
    assert!(matches!(b1.as_slice(), [WalkEvent::Error(_)]));
    let _ = walker.next_batch(1);
    let _ = walker.next_batch(8);

    walker
        .overflow
        .push_back(WalkEvent::Item(Box::new(WalkYieldItem {
            path: f1.clone(),
            str_path: f1.to_string_lossy().into_owned(),
            filename: "a.py".into(),
            root_path: tmp.clone(),
            prefix: None,
            has_entry: false,
            follow_symlinks: false,
            #[cfg(not(unix))]
            inherited_match: false,
            classified: classify_one_nogil(
                &build_raw_classify_input(f1, false, None, &cfg),
                reg,
                None,
            ),
        })));
    walker.overflow.push_back(WalkEvent::Error(WalkOsError {
        path: tmp.clone(),
        raw_errno: None,
    }));
    let drained = walker.next_batch(4);
    assert_eq!(drained.len(), 2);
    Ok(())
}

#[test]
fn walker_single_file_roots_and_non_candidate_partition() -> Result<(), Box<dyn std::error::Error>>
{
    let guard = TestDirGuard::new("findfmt_rs_wk1b");
    let tmp = guard.path.clone();
    fs::create_dir_all(&tmp)?;
    let f1 = tmp.join("hit.py");
    fs::write(&f1, b"print(1)\n")?;

    let reg = Box::leak(Box::new(TagRegistry::sample_registry()));
    let mut cfg = base_walk_cfg();
    cfg.scope.dirs_only = true;
    let mut dirs_walker =
        NativeWalker::new(cfg.clone(), reg, vec![make_root(Some(f1.clone()), None)]);
    assert_eq!(dirs_walker.next_batch(4).len(), 0);

    cfg.scope.dirs_only = false;
    cfg.filter.include_tags = BTreeSet::from(["rust".to_owned()]);
    let mut filt_walker =
        NativeWalker::new(cfg.clone(), reg, vec![make_root(Some(f1.clone()), None)]);
    assert_eq!(filt_walker.next_batch(4).len(), 0);

    let mut empty_state = ActiveRootState {
        base_root: tmp.clone(),
        prefix: None,
        root_dev: None,
        visited_dirs: HashSet::new(),
        accumulated_sizes: None,
        prune_memo: HashMap::new(),
        stack: Vec::new(),
        pending_batch: None,
        pending_subdir_prune: None,
    };
    let mut evs = Vec::new();
    drain_candidate_batch(&cfg, reg, &mut empty_state, &mut evs, 4);
    assert_eq!(evs.len(), 0);

    let mut non_cand_files = Vec::new();
    partition_filtered_entry(
        &mut Vec::new(),
        &mut non_cand_files,
        std::ffi::OsStr::new("pipe"),
        true,
        (tmp.join("pipe"), false, false, false),
    );
    assert_eq!(non_cand_files.len(), 0);
    Ok(())
}

#[test]
fn walker_portable_prune_inspect_and_poll_resume() -> Result<(), Box<dyn std::error::Error>> {
    let mut guard = TestDirGuard::new("findfmt_rs_wkp");
    let tmp = guard.path.clone();
    let sub_a = tmp.join("a_sub");
    let locked_init = sub_a.join("a_locked");
    let peer_hit_dir = sub_a.join("z_ok");
    fs::create_dir_all(&locked_init)?;
    fs::create_dir_all(&peer_hit_dir)?;
    fs::write(peer_hit_dir.join("ok.py"), b"1\n")?;
    guard.lock_dir(&locked_init)?;

    let reg = Box::leak(Box::new(TagRegistry::sample_registry()));
    let mut pcfg = base_walk_cfg();
    pcfg.scope.dirs_only = true;
    pcfg.bounds.prune_empty = true;
    pcfg.custom_gitignore_file = Some(tmp.join("custom.ign"));
    let specs: Arc<[ScopedIgnoreSpec]> = Arc::from([]);
    let dk_sub = DirKey::from_dir(&sub_a).ok_or("dk_sub")?;
    let mk_sub = crate::walker_prune::make_memo_key(&dk_sub, &sub_a, &tmp, &specs, &pcfg);

    let mut search = PruneSearch::new(locked_init.clone(), Arc::clone(&specs), 2, false);
    search.frames.push(PruneFrame {
        dir_key: dk_sub,
        memo_key: mk_sub,
        subdirs: vec![peer_hit_dir.clone()],
        idx: 0,
        specs: Arc::clone(&specs),
        depth: 1,
        inherited_match: false,
        had_incomplete_child: false,
    });
    let mut memo = HashMap::new();
    let mut pevs = Vec::new();
    assert!(matches!(
        search.poll(&tmp, None, &pcfg, reg, &mut memo, &mut pevs),
        PrunePoll::YieldedError
    ));
    assert!(matches!(
        search.poll(&tmp, None, &pcfg, reg, &mut memo, &mut pevs),
        PrunePoll::Matched
    ));

    let mut ctx = PruneInspectCtx {
        base_root: &tmp,
        root_dev: None,
        config: &pcfg,
        registry: reg,
        memo: &mut memo,
        events: &mut pevs,
    };
    assert!(!inspect_prune_dir(
        &mut search,
        &peer_hit_dir.join("ok.py"),
        &specs,
        1,
        false,
        &mut ctx,
    ));
    assert!(!inspect_prune_dir(
        &mut search,
        &tmp.join("does_not_exist"),
        &specs,
        1,
        false,
        &mut ctx,
    ));
    pcfg.bounds.max_depth = Some(5);
    let dk = DirKey::from_dir(&peer_hit_dir).ok_or("dk")?;
    let mk = crate::walker_prune::make_memo_key(&dk, &peer_hit_dir, &tmp, &specs, &pcfg);
    memo.insert(
        mk,
        PruneCache::Empty {
            searched_from_depth: 10,
            had_cycle_skip: false,
        },
    );
    let mut ctx = PruneInspectCtx {
        base_root: &tmp,
        root_dev: None,
        config: &pcfg,
        registry: reg,
        memo: &mut memo,
        events: &mut pevs,
    };
    let _ = inspect_prune_dir(&mut search, &peer_hit_dir, &specs, 2, false, &mut ctx);
    Ok(())
}

#[test]
fn walker_mimetypes_chain_bypasses_identify_prefilter() -> Result<(), Box<dyn std::error::Error>> {
    let guard = TestDirGuard::new("findfmt_rs_wkm");
    let tmp = &guard.path;
    fs::create_dir_all(tmp)?;
    fs::write(tmp.join("hit.py"), b"x = 1\n")?;
    let reg = Box::leak(Box::new(TagRegistry::sample_registry()));
    let specs: Arc<[ScopedIgnoreSpec]> = Arc::from([]);

    let mut mime_cfg = base_walk_cfg();
    mime_cfg.classifiers = vec![crate::classifier::ClassifierKind::Mimetypes];
    mime_cfg
        .mime_snapshot
        .strict
        .insert(".py".into(), "text/x-python".into());
    mime_cfg.filter.include_tags.insert("text".into());
    mime_cfg.filter.exclude_tags.insert("python".into());
    assert!(!mime_cfg.is_default_identify_only());
    let mut mime_walker = NativeWalker::new(
        mime_cfg.clone(),
        reg,
        vec![make_root(Some(tmp.clone()), None)],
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
    let mut excl_cfg = base_walk_cfg();
    excl_cfg.matcher =
        PatternMatcher::try_new_for_unicode(&[], &["swapped_to_dir.py/".into()], false, false, 16)
            .unwrap_or_default();
    let mut toctou_state = ActiveRootState {
        base_root: tmp.clone(),
        prefix: None,
        root_dev: None,
        visited_dirs: HashSet::new(),
        accumulated_sizes: None,
        prune_memo: HashMap::new(),
        stack: Vec::new(),
        pending_batch: Some(crate::walker_step::CandidateBatch {
            targets: VecDeque::from([(swapped_entry, false)]),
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
