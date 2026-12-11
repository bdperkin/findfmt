//! Resumable, memoized iterative `--prune` descendant search mirroring `_descendants.py` (#582).

use std::collections::{HashMap, HashSet};
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::ignore_sources::ScopedIgnoreSpec;
use crate::ignore_stack::load_child_specs;
use crate::tags::TagRegistry;
use crate::walker_filter::{is_valid_descent_dir, resolve_relative_pathbuf};
use crate::walker_prune_inspect::{PruneInspectCtx, inspect_prune_dir};
use crate::walker_types::{DirKey, PruneCache, PruneMemoKey, WalkConfig, WalkEvent};

/// Outcome of advancing a resumable `PruneSearch` up to the next completion or `on_error` pause.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub(crate) enum PrunePoll {
    Matched,
    Empty,
    YieldedError,
}

#[derive(Clone, Debug)]
pub(crate) struct PruneFrame {
    pub dir_key: DirKey,
    pub memo_key: PruneMemoKey,
    pub subdirs: Vec<PathBuf>,
    pub idx: usize,
    pub specs: Arc<[ScopedIgnoreSpec]>,
    pub depth: usize,
    pub inherited_match: bool,
    pub had_incomplete_child: bool,
}

/// Resumable iterative descendant search state that pauses immediately at any directory error.
#[derive(Clone, Debug)]
pub(crate) struct PruneSearch {
    initial_target: Option<(PathBuf, Arc<[ScopedIgnoreSpec]>, usize, bool)>,
    pub(crate) visited: HashSet<DirKey>,
    pub(crate) frames: Vec<PruneFrame>,
}

pub(crate) fn make_memo_key(
    dir_key: &DirKey,
    directory: &Path,
    base_root: &Path,
    specs: &[ScopedIgnoreSpec],
    config: &WalkConfig,
) -> PruneMemoKey {
    let scoped_path = (config.scope.follow_symlinks
        && (config.matcher.is_active()
            || !specs.is_empty()
            || !config.active_ignore_sources.is_empty()
            || config.custom_gitignore_file.is_some()
            || !config.ignore_files.is_empty()))
    .then(|| resolve_relative_pathbuf(directory, base_root, None));
    (dir_key.clone(), scoped_path)
}

impl PruneSearch {
    /// Create a new resumable `--prune` search rooted at `directory`.
    pub(crate) fn new(
        directory: PathBuf,
        specs: Arc<[ScopedIgnoreSpec]>,
        current_depth: usize,
        inherited_match: bool,
    ) -> Self {
        Self {
            initial_target: Some((directory, specs, current_depth, inherited_match)),
            visited: HashSet::new(),
            frames: Vec::new(),
        }
    }

    /// Advance the search without holding the GIL, pausing immediately if an I/O error is emitted.
    pub(crate) fn poll(
        &mut self,
        base_root: &Path,
        root_dev: Option<u64>,
        config: &WalkConfig,
        registry: &TagRegistry,
        memo: &mut HashMap<PruneMemoKey, PruneCache>,
        events: &mut Vec<WalkEvent>,
    ) -> PrunePoll {
        if let Some((dir, specs, depth, inherited)) = self.initial_target.take() {
            let err_before = events.len();
            let mut ctx = PruneInspectCtx {
                base_root,
                root_dev,
                config,
                registry,
                memo,
                events,
            };
            if inspect_prune_dir(self, &dir, &specs, depth, inherited, &mut ctx) {
                return PrunePoll::Matched;
            }
            if events.len() > err_before {
                return PrunePoll::YieldedError;
            }
        }

        while let Some(mut top) = self.frames.pop() {
            if top.idx >= top.subdirs.len() {
                self.visited.remove(&top.dir_key);
                if let Some(parent) = self.frames.last_mut().filter(|_| top.had_incomplete_child) {
                    parent.had_incomplete_child = true;
                }
                if !top.had_incomplete_child && config.bounds.max_depth.is_none() {
                    memo.insert(
                        top.memo_key,
                        PruneCache::Empty {
                            searched_from_depth: top.depth,
                            had_cycle_skip: false,
                        },
                    );
                }
                continue;
            }
            let subdir = top.subdirs[top.idx].clone();
            top.idx += 1;
            if !is_valid_descent_dir(&subdir, config.scope.follow_symlinks) {
                self.frames.push(top);
                continue;
            }
            let parent_specs = Arc::clone(&top.specs);
            let child_depth = top.depth + 1;
            let parent_inh = top.inherited_match;
            self.frames.push(top);
            let child_specs =
                load_child_specs(&subdir, &parent_specs, &config.active_ignore_sources);
            let child_inh =
                config
                    .matcher
                    .should_inherit_match(&subdir, Some(base_root), parent_inh);

            let err_before = events.len();
            let mut ctx = PruneInspectCtx {
                base_root,
                root_dev,
                config,
                registry,
                memo,
                events,
            };
            if inspect_prune_dir(
                self,
                &subdir,
                &child_specs,
                child_depth,
                child_inh,
                &mut ctx,
            ) {
                if config.bounds.max_depth.is_none() {
                    for frame in &self.frames {
                        memo.insert(
                            frame.memo_key.clone(),
                            PruneCache::Matched {
                                searched_from_depth: frame.depth,
                            },
                        );
                    }
                }
                self.frames.clear();
                self.visited.clear();
                return PrunePoll::Matched;
            }
            if events.len() > err_before {
                return PrunePoll::YieldedError;
            }
        }
        PrunePoll::Empty
    }
}

#[cfg(test)]
#[path = "walker_prune_tests.rs"]
pub(crate) mod tests;
