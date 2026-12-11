use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use super::*;
use crate::classifier::{
    ClassifierKind, RawClassifyInput, SymlinkState, chain_uses_python_mimetypes,
    classify_chain_nogil,
};
#[cfg(any(not(unix), feature = "classifier-magika"))]
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

static MAGIKA_TEST_SEQ: AtomicU64 = AtomicU64::new(0);

fn make_raw_input(path: &Path, filename: &str) -> RawClassifyInput {
    #[cfg(unix)]
    let pre_stat = None;
    #[cfg(not(unix))]
    let pre_stat = {
        let raw_stat = fs::metadata(path)
            .ok()
            .map(|m| RawStat::from_std_metadata(&m));
        let exists = raw_stat.is_some();
        let is_file = raw_stat.as_ref().is_some_and(RawStat::is_reg);
        let size = raw_stat.as_ref().map_or(0, |s| s.size);
        Some((false, exists, is_file, size, raw_stat))
    };
    RawClassifyInput {
        path: path.to_path_buf(),
        str_path: path.to_string_lossy().into_owned(),
        filename: filename.to_owned(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat,
        pre_guessed_mime: None,
    }
}

fn scratch_dir() -> PathBuf {
    let seq = MAGIKA_TEST_SEQ.fetch_add(1, Ordering::Relaxed);
    let pid = std::process::id();
    let dir = std::env::temp_dir().join(format!("findfmt_magika_test_{pid}_{seq}"));
    let _ = fs::remove_dir_all(&dir);
    assert!(
        fs::create_dir_all(&dir).is_ok(),
        "failed to create scratch directory"
    );
    dir
}

#[test]
fn classifier_kind_and_generic_filters_cover_all_catch_alls() {
    assert_eq!(
        ClassifierKind::from_name("magika"),
        Some(ClassifierKind::Magika)
    );
    assert_eq!(
        ClassifierKind::from_name(" MAGIKA "),
        Some(ClassifierKind::Magika)
    );

    for generic_label in [
        "",
        "txt",
        "TXT",
        "unknown",
        "empty",
        "undefined",
        "unsupported",
        "directory",
        "symlink",
    ] {
        assert!(is_generic_magika_output(generic_label, "text/x-python"));
        assert_eq!(
            build_magika_match(generic_label, "text/x-python", &["py"], true),
            None
        );
    }
    for generic_mime in [
        "",
        "text/plain",
        "TEXT/PLAIN",
        "application/octet-stream",
        "inode/x-empty",
        "inode/directory",
        "inode/symlink",
    ] {
        assert!(is_generic_magika_output("python", generic_mime));
        assert_eq!(
            build_magika_match("python", generic_mime, &["py"], true),
            None
        );
    }

    let built = build_magika_match(" Python ", " text/x-python ", &[".PY", "pyi", ""], true);
    assert_eq!(
        built.map(MagikaMatch::into_tuple),
        Some((
            "text/x-python".to_owned(),
            "python".to_owned(),
            vec!["py".to_owned(), "pyi".to_owned()],
            true,
        ))
    );
}

#[test]
fn magika_stage_outcome_enriches_textual_and_binary_matches() {
    let json_match = MagikaMatch {
        mime_type: "application/json".to_owned(),
        label: "json".to_owned(),
        extensions: vec!["json".to_owned()],
        is_text: true,
    };
    let (tags, shebang, mime) =
        magika_stage_outcome(&json_match, true, &SymlinkState::NotSymlink, false, false);
    assert_eq!(shebang, None);
    assert_eq!(mime.as_deref(), Some("application/json"));
    for expected in [
        "file",
        "non-executable",
        "text",
        "json",
        "mime:application/json",
        "application",
    ] {
        assert!(tags.contains(expected), "missing {expected} in {tags:?}");
    }

    let bin_match = MagikaMatch {
        mime_type: "image/png".to_owned(),
        label: String::new(),
        extensions: vec![String::new(), ".png".to_owned()],
        is_text: false,
    };
    let (b_tags, _, b_mime) =
        magika_stage_outcome(&bin_match, true, &SymlinkState::NotSymlink, false, false);
    assert_eq!(b_mime.as_deref(), Some("image/png"));
    assert!(b_tags.contains("binary"));
    assert!(b_tags.contains("png"));
    assert!(b_tags.contains("mime:image/png"));
    assert!(b_tags.contains("image"));
}

#[cfg(not(feature = "classifier-magika"))]
#[test]
fn uncompiled_magika_stubs_and_standalone_fallback_behave_cleanly() {
    assert!(!is_magika_compiled());
    assert_eq!(magika_status_code(), "not_compiled");
    assert_eq!(classify_magika_buffer(b"def f():\n    return 1\n"), None);

    let dir = scratch_dir();
    let sample = dir.join("Makefile");
    let _ = fs::write(&sample, b"all:\n\techo ok\n");
    assert_eq!(classify_magika_path(&sample), None);
    assert!(matches!(
        scan_magika_path(&sample),
        MagikaPathScan::Unmatched
    ));
    assert_eq!(scan_magika_paths_batch(&[sample.as_path()]).len(), 1);

    assert!(chain_uses_python_mimetypes(&[ClassifierKind::Magika]));
    let reg = TagRegistry::sample_registry();
    let input = make_raw_input(&sample, "Makefile");
    let standalone = classify_chain_nogil(&input, &[ClassifierKind::Magika], &reg, None);
    assert!(standalone.tags.contains("makefile"));

    let chained = classify_chain_nogil(
        &input,
        &[ClassifierKind::Magika, ClassifierKind::Identify],
        &reg,
        None,
    );
    assert!(chained.tags.contains("makefile"));
    let _ = fs::remove_dir_all(&dir);
}

#[cfg(feature = "classifier-magika")]
#[path = "magika_backend_active_tests.rs"]
mod active_tests;
