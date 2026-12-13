//! Single-directory candidate inspection for resumable `PruneSearch` (#582).

use std::collections::HashMap;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::Arc;

use crate::classifier::classify_chain_nogil_with_hint;
use crate::ignore_sources::ScopedIgnoreSpec;
use crate::patterns::{can_skip_entry_by_tags, tag_prefilter_requirements};
use crate::tags::TagRegistry;
use crate::walker_filter::{
    EntryKind, FilteredEntry, PrefilterMime, build_raw_classify_input_with_hints,
    filter_entry_nogil, resolve_relative_pathbuf, should_skip_dir,
};
use crate::walker_prune::{PruneFrame, PruneSearch, make_memo_key};
use crate::walker_sort::collect_scanned_entries;
use crate::walker_types::{
    DirKey, PruneCache, PruneMemoKey, ScannedEntry, WalkConfig, WalkEvent, WalkOsError,
    cmp_surrogateescape_osstr,
};

fn scan_sorted_for_prune(
    directory: &Path,
    file_limit: Option<usize>,
    events: &mut Vec<WalkEvent>,
) -> Option<Vec<ScannedEntry>> {
    let rd = match fs::read_dir(directory) {
        Ok(r) => r,
        Err(err) => {
            events.push(WalkEvent::Error(WalkOsError::from_io(&err, directory)));
            return None;
        }
    };
    let mapped = rd.map(|res| {
        res.map(|ent| ScannedEntry {
            path: ent.path(),
            file_name: ent.file_name(),
            file_type: ent.file_type().ok(),
            cached_stat: None,
        })
    });
    let mut entries = collect_scanned_entries(directory, mapped, file_limit, events)?;
    entries.sort_by(|a, b| cmp_surrogateescape_osstr(&a.file_name, &b.file_name));
    Some(entries)
}

fn check_prune_memo(
    memo: &HashMap<PruneMemoKey, PruneCache>,
    memo_key: &PruneMemoKey,
    current_depth: usize,
    max_depth: Option<usize>,
) -> Option<bool> {
    let &cached = memo.get(memo_key)?;
    match cached {
        PruneCache::Matched {
            searched_from_depth,
        } if max_depth.is_none() || current_depth <= searched_from_depth => Some(true),
        PruneCache::Empty {
            searched_from_depth,
            had_cycle_skip,
        } if !had_cycle_skip && (max_depth.is_none() || current_depth >= searched_from_depth) => {
            Some(false)
        }
        _ => None,
    }
}

fn prune_candidate_matches(
    entry: &ScannedEntry,
    filtered: FilteredEntry,
    inherited_match: bool,
    base_root: &Path,
    config: &WalkConfig,
    registry: &TagRegistry,
) -> bool {
    let (tag_active, needs_mime) = if config.is_default_identify_only() {
        tag_prefilter_requirements(&config.filter, registry)
    } else {
        (false, false)
    };
    let is_symlink = filtered.kind == EntryKind::SymlinkFile;
    let known_regular = filtered.kind == EntryKind::RegularFile;
    let mut pre_guessed_mime = PrefilterMime::Uncomputed;
    if tag_active {
        let filename = entry.file_name.to_string_lossy();
        let guessed_opt = needs_mime.then(|| {
            let str_path = filtered.path.to_string_lossy();
            config.mime_snapshot.guess_mime_type(&str_path)
        });
        let guessed_ref = guessed_opt.as_ref().and_then(Option::as_deref);
        if can_skip_entry_by_tags(
            &filename,
            is_symlink,
            config.scope.follow_symlinks,
            &config.filter,
            registry,
            guessed_ref,
        ) {
            return false;
        }
        pre_guessed_mime = guessed_opt.map_or(PrefilterMime::Uncomputed, PrefilterMime::Resolved);
    }
    let rel_pb = resolve_relative_pathbuf(&filtered.path, base_root, None);
    let raw_in = build_raw_classify_input_with_hints(
        filtered.path,
        config.scope.follow_symlinks,
        None,
        config,
        pre_guessed_mime,
        is_symlink,
        filtered.cached_stat,
    );
    let classified = classify_chain_nogil_with_hint(
        &raw_in,
        &config.classifiers,
        registry,
        config.pathext_upper.as_deref(),
        known_regular,
    );
    let is_dir_item = classified.is_dir || classified.tags.contains("directory");
    config
        .filter
        .matches(&classified.tags, classified.shebang.as_deref(), is_dir_item)
        && config
            .matcher
            .matches_classified_item(&rel_pb, is_dir_item, inherited_match)
}

pub(crate) struct PruneInspectCtx<'a> {
    pub base_root: &'a Path,
    pub root_dev: Option<u64>,
    pub config: &'a WalkConfig,
    pub registry: &'a TagRegistry,
    pub memo: &'a mut HashMap<PruneMemoKey, PruneCache>,
    pub events: &'a mut Vec<WalkEvent>,
}

pub(crate) fn inspect_prune_dir(
    search: &mut PruneSearch,
    directory: &Path,
    specs: &Arc<[ScopedIgnoreSpec]>,
    current_depth: usize,
    inherited_match: bool,
    ctx: &mut PruneInspectCtx<'_>,
) -> bool {
    let Some(dir_key) = DirKey::from_valid_descent_dir(directory, ctx.config.scope.follow_symlinks)
    else {
        return false;
    };
    if search.visited.contains(&dir_key) {
        if let Some(parent) = search.frames.last_mut() {
            parent.had_incomplete_child = true;
        }
        return false;
    }
    let memo_key = make_memo_key(&dir_key, directory, ctx.base_root, specs, ctx.config);
    if let Some(hit) = check_prune_memo(
        ctx.memo,
        &memo_key,
        current_depth,
        ctx.config.bounds.max_depth,
    ) {
        return hit;
    }

    let Some(entries) = scan_sorted_for_prune(directory, ctx.config.bounds.file_limit, ctx.events)
    else {
        if let Some(parent) = search.frames.last_mut() {
            parent.had_incomplete_child = true;
        }
        ctx.memo.insert(
            memo_key,
            PruneCache::Empty {
                searched_from_depth: 0,
                had_cycle_skip: false,
            },
        );
        return false;
    };

    let mut subdirs: Vec<PathBuf> = Vec::new();
    for entry in &entries {
        let Some(filtered) =
            filter_entry_nogil(entry, ctx.config, specs, ctx.root_dev, ctx.base_root)
        else {
            continue;
        };
        if filtered.kind == EntryKind::Dir {
            if !should_skip_dir(&entry.file_name, ctx.config.scope.include_hidden) {
                subdirs.push(filtered.path);
            }
        } else if matches!(
            filtered.kind,
            EntryKind::RegularFile | EntryKind::SymlinkFile
        ) && prune_candidate_matches(
            entry,
            filtered,
            inherited_match,
            ctx.base_root,
            ctx.config,
            ctx.registry,
        ) {
            ctx.memo.insert(
                memo_key,
                PruneCache::Matched {
                    searched_from_depth: usize::MAX,
                },
            );
            return true;
        }
    }

    if subdirs.is_empty() {
        ctx.memo.insert(
            memo_key,
            PruneCache::Empty {
                searched_from_depth: 0,
                had_cycle_skip: false,
            },
        );
        return false;
    }
    if ctx
        .config
        .bounds
        .max_depth
        .is_some_and(|max_d| current_depth >= max_d)
    {
        if let Some(parent) = search.frames.last_mut() {
            parent.had_incomplete_child = true;
        }
        return false;
    }

    search.visited.insert(dir_key.clone());
    search.frames.push(PruneFrame {
        dir_key,
        memo_key,
        subdirs,
        idx: 0,
        specs: Arc::clone(specs),
        depth: current_depth,
        inherited_match,
        had_incomplete_child: false,
    });
    false
}
