//! Subdirectory descent and resumable `--prune` poll progression for `NativeWalker` (#582).

use std::path::Path;
use std::sync::Arc;

use crate::ignore_stack::load_child_specs;
use crate::tags::TagRegistry;
use crate::walker_filter::is_valid_descent_dir;
use crate::walker_prune::{PrunePoll, PruneSearch};
use crate::walker_step::{
    ActiveRootState, DirEnterSpec, PendingSubdirPrune, drain_candidate_batch, enter_directory_state,
};
use crate::walker_types::{DirKey, WalkConfig, WalkEvent};

pub(crate) fn has_work_remaining(state: &ActiveRootState) -> bool {
    state.pending_batch.is_some() || state.pending_subdir_prune.is_some() || !state.stack.is_empty()
}

pub(crate) fn finish_subdir_descent(
    config: &WalkConfig,
    state: &mut ActiveRootState,
    subdir: &Path,
    enter: DirEnterSpec,
    events: &mut Vec<WalkEvent>,
) {
    let allow = if config.scope.follow_symlinks {
        DirKey::from_dir(subdir).is_some_and(|dk| state.visited_dirs.insert(dk))
    } else {
        true
    };
    if allow {
        enter_directory_state(config, state, subdir, enter, events);
    }
}

fn poll_subdir_prune(
    config: &WalkConfig,
    registry: &'static TagRegistry,
    state: &mut ActiveRootState,
    mut pending: PendingSubdirPrune,
    events: &mut Vec<WalkEvent>,
) {
    match pending.search.poll(
        &state.base_root,
        state.root_dev,
        config,
        registry,
        &mut state.prune_memo,
        events,
    ) {
        PrunePoll::Matched => finish_subdir_descent(
            config,
            state,
            &pending.subdir,
            DirEnterSpec {
                specs: pending.child_specs,
                load_child_ignore: false,
                depth: pending.child_depth,
                inherited_match: pending.child_inh,
            },
            events,
        ),
        PrunePoll::Empty => {}
        PrunePoll::YieldedError => state.pending_subdir_prune = Some(pending),
    }
}

pub(crate) fn advance_active_root(
    config: &WalkConfig,
    registry: &'static TagRegistry,
    mut state: ActiveRootState,
    events: &mut Vec<WalkEvent>,
    cap: usize,
) -> Option<ActiveRootState> {
    if state.pending_batch.is_some() {
        drain_candidate_batch(config, registry, &mut state, events, cap);
        return has_work_remaining(&state).then_some(state);
    }
    if let Some(pending) = state.pending_subdir_prune.take() {
        poll_subdir_prune(config, registry, &mut state, pending, events);
        return has_work_remaining(&state).then_some(state);
    }

    let top = state.stack.last_mut()?;
    if top.idx >= top.subdirs.len() {
        let popped = state.stack.pop()?;
        state.pending_batch = popped.deferred_batch;
        return has_work_remaining(&state).then_some(state);
    }

    let subdir = top.subdirs[top.idx].clone();
    top.idx += 1;
    let parent_specs = Arc::clone(&top.specs);
    let child_depth = top.depth + 1;
    let child_inh =
        config
            .matcher
            .should_inherit_match(&subdir, Some(&state.base_root), top.inherited_match);

    if config.scope.dirs_only && config.bounds.prune_empty {
        if !is_valid_descent_dir(&subdir, config.scope.follow_symlinks) {
            return has_work_remaining(&state).then_some(state);
        }
        let child_specs = load_child_specs(&subdir, &parent_specs, &config.active_ignore_sources);
        let search = PruneSearch::new(
            subdir.clone(),
            Arc::clone(&child_specs),
            child_depth,
            child_inh,
        );
        poll_subdir_prune(
            config,
            registry,
            &mut state,
            PendingSubdirPrune {
                subdir,
                child_specs,
                child_depth,
                child_inh,
                search,
            },
            events,
        );
    } else {
        finish_subdir_descent(
            config,
            &mut state,
            &subdir,
            DirEnterSpec {
                specs: parent_specs,
                load_child_ignore: true,
                depth: child_depth,
                inherited_match: child_inh,
            },
            events,
        );
    }

    has_work_remaining(&state).then_some(state)
}
