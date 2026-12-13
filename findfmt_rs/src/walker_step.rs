//! Per-directory entry partitioning and bounded-chunk candidate emission (#582).

use std::collections::{HashMap, HashSet, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::classifier::classify_chain_nogil;
use crate::ignore_sources::ScopedIgnoreSpec;
use crate::ignore_stack::{load_child_specs, load_child_specs_from_entries};
use crate::metadata::RawStat;
use crate::tags::TagRegistry;
use crate::walker_batch::drain_file_candidate_batch;
use crate::walker_filter::{
    EntryKind, FilteredEntry, build_raw_classify_input, filter_entry_nogil, is_valid_descent_dir,
    resolve_relative_pathbuf, should_skip_dir,
};
use crate::walker_prune::{PrunePoll, PruneSearch};
use crate::walker_sort::collect_and_sort_entries;
use crate::walker_types::{DirKey, PruneCache, PruneMemoKey, WalkConfig, WalkEvent, WalkYieldItem};

pub(crate) struct DirEnterSpec {
    pub specs: Arc<[ScopedIgnoreSpec]>,
    pub load_child_ignore: bool,
    pub depth: usize,
    pub inherited_match: bool,
}

#[derive(Clone, Debug)]
pub(crate) struct BatchTarget {
    pub path: PathBuf,
    pub is_symlink: bool,
    pub known_regular: bool,
    pub cached_stat: Option<RawStat>,
}

#[derive(Clone, Debug)]
pub(crate) struct CandidateBatch {
    pub targets: VecDeque<BatchTarget>,
    pub active_prune: Option<(BatchTarget, PruneSearch)>,
    pub specs: Arc<[ScopedIgnoreSpec]>,
    pub depth: usize,
    pub inherited_match: bool,
}

#[derive(Clone, Debug)]
pub(crate) struct PendingSubdirPrune {
    pub subdir: PathBuf,
    pub child_specs: Arc<[ScopedIgnoreSpec]>,
    pub child_depth: usize,
    pub child_inh: bool,
    pub search: PruneSearch,
}

pub(crate) struct WalkFrame {
    pub subdirs: Vec<PathBuf>,
    pub idx: usize,
    pub specs: Arc<[ScopedIgnoreSpec]>,
    pub depth: usize,
    pub inherited_match: bool,
    pub deferred_batch: Option<CandidateBatch>,
}

pub(crate) struct ActiveRootState {
    pub base_root: PathBuf,
    pub prefix: Option<PathBuf>,
    pub root_dev: Option<u64>,
    pub visited_dirs: HashSet<DirKey>,
    pub accumulated_sizes: Option<HashMap<PathBuf, u64>>,
    pub prune_memo: HashMap<PruneMemoKey, PruneCache>,
    pub stack: Vec<WalkFrame>,
    pub pending_batch: Option<CandidateBatch>,
    pub pending_subdir_prune: Option<PendingSubdirPrune>,
}

pub(crate) fn partition_filtered_entry(
    subdirs: &mut Vec<PathBuf>,
    files: &mut Vec<BatchTarget>,
    file_name: &std::ffi::OsStr,
    include_hidden: bool,
    filtered: FilteredEntry,
) {
    match filtered.kind {
        EntryKind::Dir => {
            if !should_skip_dir(file_name, include_hidden) {
                subdirs.push(filtered.path);
            }
        }
        EntryKind::RegularFile => files.push(BatchTarget {
            path: filtered.path,
            is_symlink: false,
            known_regular: true,
            cached_stat: filtered.cached_stat,
        }),
        EntryKind::SymlinkFile => files.push(BatchTarget {
            path: filtered.path,
            is_symlink: true,
            known_regular: false,
            cached_stat: filtered.cached_stat,
        }),
        EntryKind::Other => {}
    }
}

pub(crate) fn enter_directory_state(
    config: &WalkConfig,
    state: &mut ActiveRootState,
    curr_dir: &Path,
    enter: DirEnterSpec,
    events: &mut Vec<WalkEvent>,
) {
    let Some(entries) = collect_and_sort_entries(curr_dir, config, events) else {
        return;
    };
    let specs = if enter.load_child_ignore {
        load_child_specs_from_entries(
            curr_dir,
            &entries,
            &enter.specs,
            &config.active_ignore_sources,
        )
    } else {
        enter.specs
    };
    let current_depth = enter.depth;
    let inherited_match = enter.inherited_match;
    let mut subdirs = Vec::new();
    let mut files = Vec::new();

    for entry in entries {
        let Some(filtered) =
            filter_entry_nogil(&entry, config, &specs, state.root_dev, &state.base_root)
        else {
            continue;
        };
        partition_filtered_entry(
            &mut subdirs,
            &mut files,
            &entry.file_name,
            config.scope.include_hidden,
            filtered,
        );
    }

    let raw_targets: VecDeque<BatchTarget> = if config.scope.dirs_only {
        subdirs
            .iter()
            .cloned()
            .map(|path| BatchTarget {
                path,
                is_symlink: false,
                known_regular: false,
                cached_stat: None,
            })
            .collect()
    } else {
        VecDeque::from(files)
    };
    let batch = (!raw_targets.is_empty()).then(|| CandidateBatch {
        targets: raw_targets,
        active_prune: None,
        specs: Arc::clone(&specs),
        depth: current_depth,
        inherited_match,
    });

    let can_descend = config
        .bounds
        .max_depth
        .is_none_or(|max_d| current_depth < max_d)
        && !subdirs.is_empty();

    if config.sort.dirs_first && can_descend {
        state.stack.push(WalkFrame {
            subdirs,
            idx: 0,
            specs,
            depth: current_depth,
            inherited_match,
            deferred_batch: batch,
        });
        return;
    }

    state.pending_batch = batch;
    if can_descend {
        state.stack.push(WalkFrame {
            subdirs,
            idx: 0,
            specs,
            depth: current_depth,
            inherited_match,
            deferred_batch: None,
        });
    }
}

enum BatchStep {
    Ready(PathBuf),
    Skip,
    PauseOrDone,
}

fn next_batch_candidate(
    batch: &mut CandidateBatch,
    config: &WalkConfig,
    registry: &TagRegistry,
    state: &mut ActiveRootState,
    events: &mut Vec<WalkEvent>,
) -> BatchStep {
    if let Some((cand, mut search)) = batch.active_prune.take() {
        return match search.poll(
            &state.base_root,
            state.root_dev,
            config,
            registry,
            &mut state.prune_memo,
            events,
        ) {
            PrunePoll::Matched => BatchStep::Ready(cand.path),
            PrunePoll::Empty => BatchStep::Skip,
            PrunePoll::YieldedError => {
                batch.active_prune = Some((cand, search));
                BatchStep::PauseOrDone
            }
        };
    }

    let Some(cand) = batch.targets.pop_front() else {
        return BatchStep::PauseOrDone;
    };
    if !config.bounds.prune_empty {
        return BatchStep::Ready(cand.path);
    }
    if !is_valid_descent_dir(&cand.path, config.scope.follow_symlinks) {
        return BatchStep::Skip;
    }
    let child_specs = load_child_specs(&cand.path, &batch.specs, &config.active_ignore_sources);
    let child_inh = config.matcher.should_inherit_match(
        &cand.path,
        Some(&state.base_root),
        batch.inherited_match,
    );
    let mut search = PruneSearch::new(cand.path.clone(), child_specs, batch.depth + 1, child_inh);
    match search.poll(
        &state.base_root,
        state.root_dev,
        config,
        registry,
        &mut state.prune_memo,
        events,
    ) {
        PrunePoll::Matched => BatchStep::Ready(cand.path),
        PrunePoll::Empty => BatchStep::Skip,
        PrunePoll::YieldedError => {
            batch.active_prune = Some((cand, search));
            BatchStep::PauseOrDone
        }
    }
}

pub(crate) fn drain_candidate_batch(
    config: &WalkConfig,
    registry: &TagRegistry,
    state: &mut ActiveRootState,
    events: &mut Vec<WalkEvent>,
    cap: usize,
) {
    let Some(mut batch) = state.pending_batch.take() else {
        return;
    };
    if !config.scope.dirs_only {
        state.pending_batch =
            drain_file_candidate_batch(batch, config, registry, state, events, cap);
        return;
    }

    while events.len() < cap {
        let cand_path = match next_batch_candidate(&mut batch, config, registry, state, events) {
            BatchStep::Ready(p) => p,
            BatchStep::Skip => continue,
            BatchStep::PauseOrDone => break,
        };

        let rel_pb =
            resolve_relative_pathbuf(&cand_path, &state.base_root, state.prefix.as_deref());
        let accum = state
            .accumulated_sizes
            .as_ref()
            .and_then(|m| m.get(&cand_path).copied());
        let raw_in = build_raw_classify_input(
            cand_path.clone(),
            config.scope.follow_symlinks,
            accum,
            config,
        );
        let classified = classify_chain_nogil(
            &raw_in,
            &config.classifiers,
            registry,
            config.pathext_upper.as_deref(),
        );
        let is_dir_item = classified.is_dir || classified.tags.contains("directory");
        if !config
            .filter
            .matches(&classified.tags, classified.shebang.as_deref(), is_dir_item)
            || !config
                .matcher
                .matches_classified_item(&rel_pb, is_dir_item, batch.inherited_match)
        {
            continue;
        }

        events.push(WalkEvent::Item(Box::new(WalkYieldItem {
            path: cand_path,
            str_path: raw_in.str_path,
            filename: raw_in.filename,
            root_path: state.base_root.clone(),
            prefix: state.prefix.clone(),
            has_entry: false,
            follow_symlinks: config.scope.follow_symlinks,
            #[cfg(not(unix))]
            inherited_match: batch.inherited_match,
            classified,
        })));
    }
    if batch.active_prune.is_some() || !batch.targets.is_empty() {
        state.pending_batch = Some(batch);
    }
}
