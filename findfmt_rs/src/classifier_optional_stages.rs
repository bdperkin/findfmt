//! Optional-feature classifier stage runners (`tree_magic`, `mimetype_detector`, `file_format`, `magika`).

use crate::classifier::RawClassifyInput;
use crate::classifier_helpers::{ChainEntryState, check_executable, infer_stage_outcome};
use crate::classifier_stages::StageOutcome;
use crate::file_format_backend::{
    FileFormatPathScan, is_file_format_compiled, scan_file_format_path_with_header,
};
use crate::header::MIMETYPE_DETECTOR_HEADER_BYTES;
use crate::magika_backend::{
    MagikaPathScan, is_magika_compiled, magika_stage_outcome, scan_magika_path_opt,
};
use crate::metadata::RawStat;
use crate::mimetype_detector_backend::{
    classify_mimetype_detector_buffer, is_mimetype_detector_compiled,
    mimetype_detector_stage_outcome,
};
use crate::tree_magic::{classify_tree_magic_buffer, tree_magic_stage_outcome};

fn mark_non_regular_entry(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    opened: &std::fs::Metadata,
    pathext_upper: Option<&[String]>,
) {
    state.is_file = false;
    state.size_bytes = opened.len();
    state.raw_stat = Some(RawStat::from_std_metadata(opened));
    state.is_executable = check_executable(
        &input.filename,
        false,
        None,
        state.raw_stat.as_ref(),
        pathext_upper,
    );
}

pub(crate) fn run_tree_magic_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    pathext_upper: Option<&[String]>,
    tree_magic_active: bool,
) -> Option<StageOutcome> {
    if !tree_magic_active {
        return None;
    }
    state.ensure_header(header_limit, input, pathext_upper);
    let (mt, ancestors) = state
        .header_bytes()
        .filter(|_| state.is_file)
        .and_then(classify_tree_magic_buffer)?;
    Some(tree_magic_stage_outcome(
        &mt,
        &ancestors,
        state.exists && state.is_file,
        &state.symlink,
        state.is_executable,
        pathext_upper.is_some(),
    ))
}

pub(crate) fn run_mimetype_detector_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    pathext_upper: Option<&[String]>,
) -> Option<StageOutcome> {
    if !is_mimetype_detector_compiled() {
        return None;
    }
    state.ensure_header(header_limit, input, pathext_upper);
    let (mt, ext, ancestors) = state
        .header_bytes()
        .filter(|_| state.is_file)
        .and_then(|b| {
            classify_mimetype_detector_buffer(&b[..b.len().min(MIMETYPE_DETECTOR_HEADER_BYTES)])
        })?;
    Some(mimetype_detector_stage_outcome(
        &mt,
        &ext,
        &ancestors,
        state.exists && state.is_file,
        &state.symlink,
        state.is_executable,
        pathext_upper.is_some(),
    ))
}

pub(crate) fn run_file_format_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    pathext_upper: Option<&[String]>,
) -> Option<StageOutcome> {
    if !is_file_format_compiled() || !state.exists || !state.is_file || !state.follow_target(input)
    {
        return None;
    }
    let (scan, maybe_header) =
        scan_file_format_path_with_header(&input.path, header_limit, input.follow_symlinks);
    match scan {
        FileFormatPathScan::Matched(mt, ext) => Some(infer_stage_outcome(
            &mt,
            &ext,
            state.exists && state.is_file,
            &state.symlink,
            state.is_executable,
            pathext_upper.is_some(),
        )),
        FileFormatPathScan::NonRegular(opened) => {
            mark_non_regular_entry(input, state, &opened, pathext_upper);
            None
        }
        FileFormatPathScan::Unmatched => {
            if let Some(buf) = maybe_header {
                state.seed_header(buf);
            }
            None
        }
    }
}

pub(crate) fn is_eligible_for_magika_scan(
    input: &RawClassifyInput,
    state: &ChainEntryState,
) -> bool {
    is_magika_compiled() && state.exists && state.is_file && state.follow_target(input)
}

pub(crate) fn apply_magika_scan(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    pathext_upper: Option<&[String]>,
    scan: MagikaPathScan,
) -> Option<StageOutcome> {
    match scan {
        MagikaPathScan::Matched(matched) => Some(magika_stage_outcome(
            &matched,
            state.exists && state.is_file,
            &state.symlink,
            state.is_executable,
            pathext_upper.is_some(),
        )),
        MagikaPathScan::NonRegular(opened) => {
            mark_non_regular_entry(input, state, &opened, pathext_upper);
            None
        }
        MagikaPathScan::Unmatched => None,
    }
}

pub(crate) fn run_magika_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    pathext_upper: Option<&[String]>,
) -> Option<StageOutcome> {
    if !is_eligible_for_magika_scan(input, state) {
        return None;
    }
    apply_magika_scan(
        input,
        state,
        pathext_upper,
        scan_magika_path_opt(&input.path, input.follow_symlinks),
    )
}
