//! Two-phase batched classification with `magika` feature batching (#814).

use std::cell::OnceCell;
use std::path::Path;

use crate::classifier::{
    ClassifierKind, RawClassifiedFile, RawClassifyInput, finalize_classified_outcome,
};
use crate::classifier_helpers::ChainEntryState;
use crate::classifier_stages::{
    ChainEvalCtx, StageOutcome, apply_magika_scan, evaluate_stages_until_match,
    is_eligible_for_magika_scan,
};
use crate::magika_backend::scan_magika_paths_batch_opt;
use crate::tags::{FilterCriteria, TagRegistry};

type ItemBatchSlot = (
    ChainEntryState,
    OnceCell<Option<String>>,
    Option<StageOutcome>,
);

pub(crate) fn classify_batch_at_magika_stage(
    inputs: &[RawClassifyInput],
    active_chain: &[ClassifierKind],
    magika_pos: usize,
    ctx: &ChainEvalCtx<'_>,
    filter: Option<&FilterCriteria>,
) -> Vec<(usize, RawClassifiedFile)> {
    let prefix_stages = &active_chain[..magika_pos];
    let suffix_stages = &active_chain[magika_pos + 1..];

    let mut slots: Vec<ItemBatchSlot> = Vec::with_capacity(inputs.len());
    let mut eligible_indices: Vec<usize> = Vec::new();
    let mut batch_paths: Vec<(&Path, bool)> = Vec::new();

    for (idx, input) in inputs.iter().enumerate() {
        let mut state = ChainEntryState::from_input(input, ctx.pathext_upper);
        let cached_py_mime = OnceCell::new();
        let matched =
            evaluate_stages_until_match(prefix_stages, input, &mut state, &cached_py_mime, ctx);
        if matched.is_none() && is_eligible_for_magika_scan(input, &state) {
            eligible_indices.push(idx);
            batch_paths.push((&input.path, input.follow_symlinks));
        }
        slots.push((state, cached_py_mime, matched));
    }

    if !batch_paths.is_empty() {
        let scans = scan_magika_paths_batch_opt(&batch_paths);
        for (item_idx, scan) in eligible_indices.into_iter().zip(scans) {
            let slot = &mut slots[item_idx];
            slot.2 = apply_magika_scan(&inputs[item_idx], &mut slot.0, ctx.pathext_upper, scan);
        }
    }

    let mut results = Vec::with_capacity(inputs.len());
    for (idx, (mut state, cached_py_mime, mut matched)) in slots.into_iter().enumerate() {
        let input = &inputs[idx];
        if matched.is_none() && !suffix_stages.is_empty() {
            matched =
                evaluate_stages_until_match(suffix_stages, input, &mut state, &cached_py_mime, ctx);
        }
        let classified = finalize_classified_outcome(input, state, matched, ctx.pathext_upper);
        if filter.is_some_and(|crit| {
            !crit.matches(
                &classified.tags,
                classified.shebang.as_deref(),
                classified.is_dir,
            )
        }) {
            continue;
        }
        results.push((idx, classified));
    }
    results
}

pub(crate) fn build_eval_ctx<'a>(
    header_limit: usize,
    tree_magic_active: bool,
    registry: &'a TagRegistry,
    pathext_upper: Option<&'a [String]>,
) -> ChainEvalCtx<'a> {
    ChainEvalCtx {
        header_limit,
        tree_magic_active,
        registry,
        pathext_upper,
    }
}
