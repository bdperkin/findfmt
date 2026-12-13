//! Pure-Rust fuzzing entrypoints for `-P`/`-I` patterns, multi-source ignores, and archive prechecks (#789).

use std::fs;
use std::path::Path;

use crate::classifier::ClassifierKind;
use crate::dockerignore::DockerignoreMatcher;
use crate::file_format_backend::classify_file_format_buffer;
use crate::fuzz_entrypoints::{
    create_private_scratch_dir_in, shared_registry, write_exclusive_sample,
};
use crate::glob_u32::GlobSpecU32;
use crate::header::{infer_magic_signature, is_text_buffer};
use crate::ignore_sources::NativeIgnoreSource;
use crate::mimetype_detector_backend::classify_mimetype_detector_buffer;
use crate::npm_files::PackageJsonFilesMatcher;
use crate::patterns::{PatternMatcher, split_pattern_alternations};
use crate::tags::FilterCriteria;
use crate::walker::NativeWalker;
use crate::walker_types::{
    GlobalIgnoreResolution, RootTarget, WalkBounds, WalkConfig, WalkScope, WalkSort, WalkSortKey,
};

fn build_walker_config(
    flags: u8,
    ignore_case: bool,
    matcher: PatternMatcher,
    include_sources: Vec<NativeIgnoreSource>,
) -> WalkConfig {
    let sort_by = match (flags >> 5) & 3 {
        0 => WalkSortKey::Name,
        1 => WalkSortKey::Version,
        2 => WalkSortKey::Size,
        _ => WalkSortKey::None,
    };
    WalkConfig {
        active_ignore_sources: include_sources,
        custom_gitignore_file: None,
        ignore_files: Vec::new(),
        scope: WalkScope {
            include_hidden: (flags & 1) != 0,
            follow_symlinks: false,
            dirs_only: (flags & 2) != 0,
        },
        bounds: WalkBounds {
            one_file_system: false,
            prune_empty: (flags & 4) != 0,
            accumulate_size: (flags & 8) != 0,
            max_depth: Some(3),
            file_limit: ((flags & 16) != 0).then_some(8),
        },
        sort: WalkSort {
            sort_by,
            reverse_sort: (flags & 128) != 0,
            dirs_first: (flags & 1) != 0,
            ignore_case,
        },
        filter: FilterCriteria::default(),
        matcher,
        home_dir: None,
        pathext_upper: None,
        unicode_major: 16,
        mime_snapshot: std::sync::Arc::default(),
        classifiers: vec![ClassifierKind::Identify],
    }
}

fn populate_multi_source_scratch(dir: &Path, ignore_bytes: &[u8], payload: &[u8]) {
    let _ = write_exclusive_sample(dir, ".gitignore", ignore_bytes);
    let _ = write_exclusive_sample(dir, ".dockerignore", ignore_bytes);
    let _ = write_exclusive_sample(dir, "package.json", ignore_bytes);
    let _ = write_exclusive_sample(dir, "root.txt", payload);
    let sub = dir.join("sub");
    let _ = fs::create_dir(&sub);
    let _ = write_exclusive_sample(&sub, ".gitignore", b"*.skip\n");
    let _ = write_exclusive_sample(&sub, "keep.py", payload);
    let _ = write_exclusive_sample(&sub, "drop.skip", b"ignored");
}

/// Fuzz `-P`/`-I` pattern alternation, `GlobSpecU32`, `.dockerignore`, `package.json`, and multi-source walks.
///
/// Returns the number of items evaluated across pattern checks and native traversal.
#[must_use]
pub fn fuzz_patterns_and_ignore_bytes(data: &[u8]) -> usize {
    fuzz_patterns_and_ignore_in(data, &std::env::temp_dir())
}

pub(crate) fn fuzz_patterns_and_ignore_in(data: &[u8], scratch_base: &Path) -> usize {
    let third = data.len() / 3;
    let (glob_bytes, rest) = data.split_at(third);
    let (ignore_bytes, candidate_bytes) = rest.split_at(rest.len() / 2);

    let flags = data.first().copied().unwrap_or(0);
    let ignore_case = (flags & 1) != 0;
    let match_dirs = (flags & 2) != 0;

    let glob_text = String::from_utf8_lossy(glob_bytes);
    let raw_patterns: Vec<String> = glob_text.lines().take(8).map(ToOwned::to_owned).collect();
    let mut split_lines = Vec::new();
    for pat in &raw_patterns {
        split_lines.extend(split_pattern_alternations(pat));
    }
    let compiled_spec = GlobSpecU32::try_from_lines_with_unicode(&split_lines, ignore_case, 16)
        .ok()
        .flatten();

    let (inc_pats, exc_pats) = raw_patterns.split_at(raw_patterns.len() / 2);
    let matcher =
        PatternMatcher::try_new_for_unicode(inc_pats, exc_pats, ignore_case, match_dirs, 16)
            .unwrap_or_default();

    let root = Path::new("/fuzz_pat_root");
    let doc_matcher = DockerignoreMatcher::from_bytes_lossy(root, ignore_bytes);
    let npm_matcher = std::str::from_utf8(ignore_bytes)
        .ok()
        .and_then(|text| PackageJsonFilesMatcher::from_text(root, text));

    let candidate_text = String::from_utf8_lossy(candidate_bytes);
    let mut evaluated: usize = 0;
    for candidate in candidate_text.split(['\n', '\0']).take(16) {
        let is_dir = candidate.ends_with('/');
        let joined = root.join(candidate);
        let exc_a = matcher.should_exclude(&joined, is_dir, Some(root));
        let exc_b = matcher.should_exclude(&joined, is_dir, Some(root));
        let file_match_a = matcher.matches_file(&joined, Some(root), false);
        let file_match_b = matcher.matches_file(&joined, Some(root), false);
        let dir_inherit_a = matcher.should_inherit_match(&joined, Some(root), false);
        let dir_inherit_b = matcher.should_inherit_match(&joined, Some(root), false);
        debug_assert_eq!(exc_a, exc_b);
        debug_assert_eq!(file_match_a, file_match_b);
        debug_assert_eq!(dir_inherit_a, dir_inherit_b);

        if let Some(ref spec) = compiled_spec {
            let m1 = spec.matches_path(&joined, Some(root), is_dir);
            let m2 = spec.matches_path(&joined, Some(root), is_dir);
            debug_assert_eq!(m1, m2);
        }
        if let Some(ref dm) = doc_matcher {
            let _ = dm.check_scoped(&joined, is_dir);
        }
        if let Some(ref nm) = npm_matcher {
            let _ = nm.check_scoped(&joined, is_dir);
        }
        evaluated += 1;
    }

    if let Some(dir) = create_private_scratch_dir_in(scratch_base) {
        populate_multi_source_scratch(&dir, ignore_bytes, candidate_bytes);
        let walk_cfg = build_walker_config(
            flags,
            ignore_case,
            matcher,
            vec![
                NativeIgnoreSource::Gitignore,
                NativeIgnoreSource::Docker,
                NativeIgnoreSource::Npm,
            ],
        );
        let target = RootTarget {
            resolved_root: Some(dir.clone()),
            prefix: None,
            global_gitignore: GlobalIgnoreResolution::Unresolved,
            initial_error: None,
        };
        let mut walker = NativeWalker::new(walk_cfg, shared_registry(), vec![target]);
        evaluated += walker.next_batch(32).len();
        let _ = fs::remove_dir_all(&dir);
    }

    evaluated
}

/// Fuzz buffer-level magic, `file-format` ZIP/ZIP64 prechecks, and `mimetype-detector` for determinism.
///
/// Returns `true` when repeated evaluations produce identical results.
#[must_use]
pub fn fuzz_zip_precheck_bytes(data: &[u8]) -> bool {
    let text_a = is_text_buffer(data);
    let text_b = is_text_buffer(data);
    let magic_a = infer_magic_signature(data);
    let magic_b = infer_magic_signature(data);
    let ff_a = classify_file_format_buffer(data);
    let ff_b = classify_file_format_buffer(data);
    let md_a = classify_mimetype_detector_buffer(data);
    let md_b = classify_mimetype_detector_buffer(data);

    text_a == text_b && magic_a == magic_b && ff_a == ff_b && md_a == md_b
}
