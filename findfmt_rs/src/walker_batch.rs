//! Batched file-candidate draining for `NativeWalker` directory batches (#582, #814).

use std::path::PathBuf;

use crate::classifier::{RawClassifyInput, classify_batch_nogil_with_chain};
use crate::patterns::tag_prefilter_requirements;
use crate::tags::TagRegistry;
use crate::walker_filter::{build_raw_classify_input, resolve_relative_pathbuf};
use crate::walker_step::{ActiveRootState, CandidateBatch, passes_file_prefilter};
use crate::walker_types::{WalkConfig, WalkEvent, WalkYieldItem};

pub(crate) fn drain_file_candidate_batch(
    mut batch: CandidateBatch,
    config: &WalkConfig,
    registry: &TagRegistry,
    state: &mut ActiveRootState,
    events: &mut Vec<WalkEvent>,
    cap: usize,
) -> Option<CandidateBatch> {
    let prefilter = if config.is_default_identify_only() {
        tag_prefilter_requirements(&config.filter)
    } else {
        (false, false, false)
    };

    while events.len() < cap && !batch.targets.is_empty() {
        let chunk_limit = cap - events.len();
        let mut meta_items: Vec<(PathBuf, PathBuf)> =
            Vec::with_capacity(chunk_limit.min(batch.targets.len()));
        let mut raw_inputs: Vec<RawClassifyInput> = Vec::with_capacity(meta_items.capacity());

        while raw_inputs.len() < chunk_limit {
            let Some((cand_path, is_symlink)) = batch.targets.pop_front() else {
                break;
            };
            let rel_pb =
                resolve_relative_pathbuf(&cand_path, &state.base_root, state.prefix.as_deref());
            if !passes_file_prefilter(
                &cand_path,
                &rel_pb,
                is_symlink,
                batch.inherited_match,
                prefilter,
                config,
                registry,
            ) {
                continue;
            }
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
            meta_items.push((cand_path, rel_pb));
            raw_inputs.push(raw_in);
        }

        if raw_inputs.is_empty() {
            break;
        }

        let classified_items = classify_batch_nogil_with_chain(
            &raw_inputs,
            &config.classifiers,
            Some(&config.filter),
            registry,
            config.pathext_upper.as_deref(),
        );
        for (idx, classified) in classified_items {
            let (ref cand_path, ref rel_pb) = meta_items[idx];
            let is_dir_item = classified.is_dir || classified.tags.contains("directory");
            if !config
                .matcher
                .matches_classified_item(rel_pb, is_dir_item, batch.inherited_match)
            {
                continue;
            }
            let raw_in = &raw_inputs[idx];
            events.push(WalkEvent::Item(Box::new(WalkYieldItem {
                path: cand_path.clone(),
                str_path: raw_in.str_path.clone(),
                filename: raw_in.filename.clone(),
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
