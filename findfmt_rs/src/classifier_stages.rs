//! Per-stage runners and header-limit selection for `classify_chain_nogil` (#583, #810-#814).

use std::cell::OnceCell;
use std::collections::BTreeSet;

use crate::classifier::{ClassifierKind, RawClassifyInput};
use crate::classifier_helpers::{
    ChainEntryState, augment_symlink_and_mime_tags, check_executable, identify_tags_from_buffer,
    identify_tags_without_buffer, infer_stage_outcome, mime_stage_outcome,
};
pub(crate) use crate::classifier_optional_stages::{
    apply_magika_scan, is_eligible_for_magika_scan,
};
use crate::classifier_optional_stages::{
    run_file_format_stage, run_magika_stage, run_mimetype_detector_stage, run_tree_magic_stage,
};
use crate::file_format_backend::is_file_format_compiled;
use crate::header::{
    INFER_HEADER_BYTES, MAX_HEADER_BYTES, MIMETYPE_DETECTOR_HEADER_BYTES, infer_magic_signature,
};
use crate::magika_backend::is_magika_compiled;
use crate::mime::guess_static_mime_type;
use crate::mimetype_detector_backend::is_mimetype_detector_compiled;
use crate::shebang::{extract_shebang_from_buffer, parse_shebang_tokens};
use crate::tags::TagRegistry;

fn extract_shebang_info(
    buffer: &[u8],
    registry: &TagRegistry,
) -> (Option<String>, Vec<String>, BTreeSet<String>) {
    let Some(raw_sb) = extract_shebang_from_buffer(buffer) else {
        return (None, Vec::new(), BTreeSet::new());
    };
    let parts = parse_shebang_tokens(buffer);
    let mut sb_tags = BTreeSet::new();
    for part in &parts {
        sb_tags.extend(registry.tags_from_interpreter(part));
    }
    (Some(raw_sb), parts, sb_tags)
}
use crate::tree_magic::{TreeMagicStatus, tree_magic_status};

pub(crate) type StageOutcome = (BTreeSet<String>, Option<String>, Option<String>);

pub(crate) struct ChainEvalCtx<'a> {
    pub header_limit: usize,
    pub tree_magic_active: bool,
    pub registry: &'a TagRegistry,
    pub pathext_upper: Option<&'a [String]>,
}

pub(crate) fn is_standalone_unavailable(chain: &[ClassifierKind], tree_magic_active: bool) -> bool {
    chain.is_empty()
        || (chain == [ClassifierKind::TreeMagic] && !tree_magic_active)
        || (chain == [ClassifierKind::FileFormat] && !is_file_format_compiled())
        || (chain == [ClassifierKind::MimetypeDetector] && !is_mimetype_detector_compiled())
        || (chain == [ClassifierKind::Magika] && !is_magika_compiled())
}

pub(crate) fn select_chain_and_header_limit(
    chain: &[ClassifierKind],
) -> (&[ClassifierKind], usize, bool) {
    let tree_magic_active = matches!(tree_magic_status(), TreeMagicStatus::Active(_));
    let active_chain = if is_standalone_unavailable(chain, tree_magic_active) {
        &[ClassifierKind::Identify][..]
    } else {
        chain
    };
    let needs_8k = active_chain.iter().any(|k| {
        matches!(k, ClassifierKind::Infer)
            || (tree_magic_active && matches!(k, ClassifierKind::TreeMagic))
    });
    let header_limit = if needs_8k {
        INFER_HEADER_BYTES
    } else if is_mimetype_detector_compiled()
        && active_chain
            .iter()
            .any(|k| matches!(k, ClassifierKind::MimetypeDetector))
    {
        MIMETYPE_DETECTOR_HEADER_BYTES
    } else {
        MAX_HEADER_BYTES
    };
    (active_chain, header_limit, tree_magic_active)
}

pub(crate) fn first_stage_reads_header(
    active_chain: &[ClassifierKind],
    tree_magic_active: bool,
) -> bool {
    match active_chain.first().copied() {
        Some(ClassifierKind::Identify | ClassifierKind::Infer) => true,
        Some(ClassifierKind::MimetypeDetector) => is_mimetype_detector_compiled(),
        Some(ClassifierKind::TreeMagic) => tree_magic_active,
        _ => false,
    }
}

pub(crate) fn run_infer_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    pathext_upper: Option<&[String]>,
) -> Option<StageOutcome> {
    state.ensure_header(header_limit, input, pathext_upper);
    let (mt, ext) = state
        .header_bytes()
        .filter(|_| state.is_file)
        .and_then(infer_magic_signature)?;
    Some(infer_stage_outcome(
        mt,
        ext,
        state.exists && state.is_file,
        &state.symlink,
        state.is_executable,
        pathext_upper.is_some(),
    ))
}

pub(crate) fn run_identify_stage(
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    header_limit: usize,
    resolved_mime: Option<&str>,
    registry: &TagRegistry,
    pathext_upper: Option<&[String]>,
) -> StageOutcome {
    let follow_target = state.follow_target(input);
    let is_symlink = state.symlink.is_symlink();
    state.ensure_header(header_limit, input, pathext_upper);
    let (shebang, parsed_shebang, shebang_tags) = match state.header_bytes() {
        Some(b) if state.is_file && follow_target => {
            extract_shebang_info(&b[..b.len().min(MAX_HEADER_BYTES)], registry)
        }
        _ => (None, Vec::new(), BTreeSet::new()),
    };

    state.is_executable = check_executable(
        &input.filename,
        state.exists && follow_target,
        shebang.as_deref(),
        state.raw_stat.as_ref(),
        pathext_upper,
    );

    let mut tags = if state.exists && (state.is_file || is_symlink) {
        if let Some(b) = state.header_bytes() {
            identify_tags_from_buffer(
                &input.filename,
                &b[..b.len().min(MAX_HEADER_BYTES)],
                state.is_executable,
                &parsed_shebang,
                registry,
            )
        } else {
            identify_tags_without_buffer(
                &input.path,
                &input.filename,
                state.exists,
                state.is_file || is_symlink,
                state.is_executable,
                registry,
            )
        }
    } else {
        registry.tags_from_filename(&input.filename)
    };
    tags.extend(shebang_tags);

    augment_symlink_and_mime_tags(
        &mut tags,
        input,
        &state.symlink,
        state.is_executable,
        pathext_upper.is_some(),
        resolved_mime,
        registry,
    );
    (tags, shebang, resolved_mime.map(str::to_owned))
}

pub(crate) fn evaluate_stages_until_match(
    stages: &[ClassifierKind],
    input: &RawClassifyInput,
    state: &mut ChainEntryState,
    cached_py_mime: &OnceCell<Option<String>>,
    ctx: &ChainEvalCtx<'_>,
) -> Option<StageOutcome> {
    let resolve_py_mime = || -> Option<&str> {
        cached_py_mime
            .get_or_init(|| match input.pre_guessed_mime {
                Some(ref pre) => pre.clone(),
                None => ctx.registry.guess_mime_type(&input.str_path),
            })
            .as_deref()
    };

    for &stage in stages {
        let candidate = match stage {
            ClassifierKind::MimeGuess => guess_static_mime_type(&input.str_path).map(|mt| {
                mime_stage_outcome(
                    mt,
                    state.exists && state.is_file,
                    &state.symlink,
                    state.is_executable,
                    ctx.pathext_upper.is_some(),
                )
            }),
            ClassifierKind::Mimetypes => resolve_py_mime().map(|mt| {
                mime_stage_outcome(
                    mt,
                    state.exists && state.is_file,
                    &state.symlink,
                    state.is_executable,
                    ctx.pathext_upper.is_some(),
                )
            }),
            ClassifierKind::Infer => {
                run_infer_stage(input, state, ctx.header_limit, ctx.pathext_upper)
            }
            ClassifierKind::FileFormat => {
                run_file_format_stage(input, state, ctx.header_limit, ctx.pathext_upper)
            }
            ClassifierKind::MimetypeDetector => {
                run_mimetype_detector_stage(input, state, ctx.header_limit, ctx.pathext_upper)
            }
            ClassifierKind::TreeMagic => run_tree_magic_stage(
                input,
                state,
                ctx.header_limit,
                ctx.pathext_upper,
                ctx.tree_magic_active,
            ),
            ClassifierKind::Magika => run_magika_stage(input, state, ctx.pathext_upper),
            ClassifierKind::Identify => Some(run_identify_stage(
                input,
                state,
                ctx.header_limit,
                resolve_py_mime(),
                ctx.registry,
                ctx.pathext_upper,
            )),
        };
        if candidate.is_some() {
            return candidate;
        }
    }
    None
}
