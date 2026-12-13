//! Batched file-candidate draining for `NativeWalker` directory batches (#582, #814).

use std::mem;
use std::path::{Path, PathBuf};

use crate::classifier::{RawClassifyInput, classify_batch_nogil_with_hints};
use crate::patterns::{can_skip_entry_by_tags, tag_prefilter_requirements};
use crate::tags::TagRegistry;
use crate::walker_filter::{
    PrefilterMime, build_raw_classify_input_with_hints, resolve_relative_pathbuf,
};
use crate::walker_step::{ActiveRootState, CandidateBatch};
use crate::walker_types::{WalkConfig, WalkEvent, WalkYieldItem};

fn passes_file_prefilter(
    cand_path: &Path,
    rel_pb: Option<&Path>,
    is_symlink: bool,
    inherited_match: bool,
    prefilter: (bool, bool),
    config: &WalkConfig,
    registry: &TagRegistry,
) -> Option<PrefilterMime> {
    if let Some(rel) = rel_pb
        && !config.matcher.matches_file(rel, None, inherited_match)
    {
        return None;
    }
    let (tag_active, needs_mime) = prefilter;
    if !tag_active {
        return Some(PrefilterMime::Uncomputed);
    }
    let filename = cand_path
        .file_name()
        .map_or_else(String::new, |n| n.to_string_lossy().into_owned());
    let guessed_opt = needs_mime.then(|| {
        let str_path = cand_path.to_string_lossy();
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
        return None;
    }
    Some(match guessed_opt {
        Some(m) => PrefilterMime::Resolved(m),
        None => PrefilterMime::Uncomputed,
    })
}

pub(crate) fn drain_file_candidate_batch(
    mut batch: CandidateBatch,
    config: &WalkConfig,
    registry: &TagRegistry,
    state: &mut ActiveRootState,
    events: &mut Vec<WalkEvent>,
    cap: usize,
) -> Option<CandidateBatch> {
    let prefilter = if config.is_default_identify_only() {
        tag_prefilter_requirements(&config.filter, registry)
    } else {
        (false, false)
    };
    let matcher_active = config.matcher.is_active();

    while events.len() < cap && !batch.targets.is_empty() {
        let chunk_limit = cap - events.len();
        let cap_hint = chunk_limit.min(batch.targets.len());
        let mut rel_paths: Vec<Option<PathBuf>> = if matcher_active {
            Vec::with_capacity(cap_hint)
        } else {
            Vec::new()
        };
        let mut raw_inputs: Vec<RawClassifyInput> = Vec::with_capacity(cap_hint);
        let mut known_regulars: Vec<bool> = Vec::with_capacity(cap_hint);

        while raw_inputs.len() < chunk_limit {
            let Some(target) = batch.targets.pop_front() else {
                break;
            };
            let rel_pb = matcher_active.then(|| {
                resolve_relative_pathbuf(&target.path, &state.base_root, state.prefix.as_deref())
            });
            let Some(pre_guessed_mime) = passes_file_prefilter(
                &target.path,
                rel_pb.as_deref(),
                target.is_symlink,
                batch.inherited_match,
                prefilter,
                config,
                registry,
            ) else {
                continue;
            };
            let accum = state
                .accumulated_sizes
                .as_ref()
                .and_then(|m| m.get(&target.path).copied());
            let raw_in = build_raw_classify_input_with_hints(
                target.path,
                config.scope.follow_symlinks,
                accum,
                config,
                pre_guessed_mime,
                target.is_symlink,
                target.cached_stat,
            );
            if matcher_active {
                rel_paths.push(rel_pb);
            }
            known_regulars.push(target.known_regular);
            raw_inputs.push(raw_in);
        }

        if raw_inputs.is_empty() {
            break;
        }

        let classified_items = classify_batch_nogil_with_hints(
            &raw_inputs,
            Some(&known_regulars),
            &config.classifiers,
            Some(&config.filter),
            registry,
            config.pathext_upper.as_deref(),
        );
        for (idx, classified) in classified_items {
            if matcher_active {
                let is_dir_item = classified.is_dir || classified.tags.contains("directory");
                if is_dir_item
                    && let Some(rel_pb) = rel_paths[idx].as_deref()
                    && !config
                        .matcher
                        .matches_classified_item(rel_pb, true, batch.inherited_match)
                {
                    continue;
                }
            }
            let raw_in = &mut raw_inputs[idx];
            events.push(WalkEvent::Item(Box::new(WalkYieldItem {
                path: mem::take(&mut raw_in.path),
                str_path: mem::take(&mut raw_in.str_path),
                filename: mem::take(&mut raw_in.filename),
                root_path: state.base_root.clone(),
                prefix: state.prefix.clone(),
                has_entry: true,
                follow_symlinks: config.scope.follow_symlinks,
                #[cfg(not(unix))]
                inherited_match: batch.inherited_match,
                classified,
            })));
        }
    }

    (!batch.targets.is_empty()).then_some(batch)
}
