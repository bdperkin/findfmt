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
mod active_tests {
    use std::collections::BTreeSet;

    use super::*;
    use crate::classifier::classify_batch_nogil_with_chain;
    use crate::tags::FilterCriteria;

    const PNG_1X1: &[u8] = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\
\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\
\xc0\x00\x00\x03\x01\x01\x00\xc9\xfe\x92\xef\x00\x00\x00\x00IEND\xaeB`\x82";

    const SAMPLE_JSON: &[u8] = br#"{
  "name": "findfmt",
  "version": "1.5.0",
  "classifiers": ["mime_guess", "infer", "magika", "identify"],
  "batch_inference": true
}
"#;
    const SAMPLE_YAML: &[u8] = concat!(
        "---\napiVersion: apps/v1\nkind: Deployment\n",
        "metadata:\n  name: findfmt-service\n  labels:\n    app: findfmt\n",
        "spec:\n  replicas: 2\n",
    )
    .as_bytes();
    const SAMPLE_PYTHON: &[u8] = concat!(
        "import os\nimport sys\n\n\n",
        "def classify_target(path: str) -> list[str]:\n",
        "    if not os.path.exists(path):\n        return []\n",
        "    return [os.path.basename(path), sys.platform]\n",
    )
    .as_bytes();
    const SAMPLE_MARKDOWN: &[u8] = concat!(
        "# Classification Architecture\n\n## Tiered Pipeline\n\n",
        "- **Tier 1**: Extension lookup (`mime_guess`)\n",
        "- **Tier 2**: Header magic (`infer`)\n",
        "- **Tier 3**: Neural content inspection (`magika`)\n",
    )
    .as_bytes();
    const SAMPLE_SHELL: &[u8] = concat!(
        "#!/bin/sh\nset -eu\nfor target in \"$@\"; do\n",
        "    if [ -f \"$target\" ]; then\n        printf '%s\\n' \"$target\"\n    fi\ndone\n",
    )
    .as_bytes();

    #[test]
    fn active_magika_detects_extensionless_code_and_text_formats() {
        assert!(is_magika_compiled());
        assert_eq!(magika_status_code(), "active");
        assert!(!chain_uses_python_mimetypes(&[ClassifierKind::Magika]));
        assert_eq!(classify_magika_buffer(b""), None);
        assert_eq!(classify_magika_buffer(b"hi\n"), None);
        assert!(scan_magika_paths_batch(&[]).is_empty());

        let dir = scratch_dir();
        let cases: &[(&str, &[u8], &str, &str)] = &[
            ("extless_json", SAMPLE_JSON, "json", "text"),
            ("extless_yaml", SAMPLE_YAML, "yaml", "text"),
            ("extless_py", SAMPLE_PYTHON, "python", "text"),
            ("extless_md", SAMPLE_MARKDOWN, "markdown", "text"),
            ("extless_sh", SAMPLE_SHELL, "shell", "text"),
            ("extless_png", PNG_1X1, "png", "binary"),
        ];

        let reg = TagRegistry::sample_registry();
        for &(name, content, expected_tag, expected_mode) in cases {
            let buf_match = classify_magika_buffer(content);
            assert!(buf_match.is_some(), "buffer failed for {name}");

            let p = dir.join(name);
            assert!(fs::write(&p, content).is_ok());
            let path_match = classify_magika_path(&p);
            assert!(path_match.is_some(), "path failed for {name}");

            let raw = classify_chain_nogil(
                &make_raw_input(&p, name),
                &[ClassifierKind::Magika],
                &reg,
                None,
            );
            assert!(
                raw.tags.contains(expected_tag),
                "{name} tags={:?}",
                raw.tags
            );
            assert!(
                raw.tags.contains(expected_mode),
                "{name} tags={:?}",
                raw.tags
            );
            assert!(raw.mime_type.is_some());
        }
        let _ = fs::remove_dir_all(&dir);
    }

    fn fake_regular_pre_stat() -> (bool, bool, bool, u64, Option<RawStat>) {
        let fake_reg_stat = RawStat {
            mode: 0o100_644,
            size: 12,
            uid: None,
            gid: None,
            ino: None,
            dev: None,
            mtime: None,
            ctime: None,
        };
        (false, true, true, 12, Some(fake_reg_stat))
    }

    #[cfg(unix)]
    fn assert_unix_fifo_edge(dir: &Path) {
        let fifo = dir.join("named_pipe");
        let _ = std::process::Command::new("mkfifo").arg(&fifo).status();
        if fifo.exists() {
            assert!(matches!(
                scan_magika_path(&fifo),
                MagikaPathScan::NonRegular(_)
            ));
        }
    }

    fn assert_unreadable_handle_edge(dir: &Path) {
        let write_only = dir.join("write_only_blob");
        write_fixture(&write_only, b"write only payload\n");
        let open_res = fs::OpenOptions::new().write(true).open(&write_only);
        assert!(open_res.is_ok(), "failed to open write-only handle");
        if let Ok(wo_file) = open_res {
            let mut results = vec![MagikaPathScan::Unmatched];
            let mut indices = Vec::new();
            let mut features = Vec::new();
            let _ = imp::with_pooled_session(|session| {
                imp::record_extracted_file(
                    0,
                    wo_file,
                    session,
                    &mut results,
                    &mut indices,
                    &mut features,
                );
                Some(())
            });
            assert_eq!(indices.len(), 0);
            assert!(matches!(results[0], MagikaPathScan::Unmatched));
        }
    }

    #[test]
    fn active_magika_handles_non_regular_empty_and_toctou_entries() {
        let dir = scratch_dir();
        let missing = dir.join("missing_target");
        let empty_file = dir.join("empty_doc");
        let swapped_dir = dir.join("swapped_dir");

        write_fixture(&empty_file, b"");
        let _ = fs::create_dir(&swapped_dir);

        assert_eq!(classify_magika_path(&missing), None);
        assert_eq!(classify_magika_path(&empty_file), None);
        assert_eq!(classify_magika_path(&swapped_dir), None);
        assert!(matches!(
            scan_magika_path(&swapped_dir),
            MagikaPathScan::NonRegular(_)
        ));

        #[cfg(unix)]
        assert_unix_fifo_edge(&dir);
        assert_unreadable_handle_edge(&dir);

        let reg = TagRegistry::sample_registry();
        let mut toctou_input = make_raw_input(&swapped_dir, "swapped_dir");
        toctou_input.pre_stat = Some(fake_regular_pre_stat());
        let single_toctou =
            classify_chain_nogil(&toctou_input, &[ClassifierKind::Magika], &reg, None);
        assert!(single_toctou.is_dir);

        let batch_tuples = classify_magika_paths_batch(&[missing.as_path(), swapped_dir.as_path()]);
        assert_eq!(batch_tuples, vec![None, None]);

        let _ = fs::remove_dir_all(&dir);
    }

    fn write_fixture(path: &Path, data: &[u8]) {
        let res = fs::write(path, data);
        assert!(res.is_ok());
    }

    #[test]
    fn active_magika_batches_tiered_and_filtered_chains() {
        let dir = scratch_dir();
        let missing = dir.join("missing_target");
        let empty_file = dir.join("empty_doc");
        let short_txt = dir.join("Makefile");
        let known_rs = dir.join("known.rs");
        let extless_json = dir.join("payload_blob");
        let extless_yaml = dir.join("deploy_cfg");
        let swapped_dir = dir.join("swapped_dir");

        write_fixture(&empty_file, b"");
        write_fixture(&short_txt, b"ok\n");
        write_fixture(&known_rs, b"fn main() {}\n");
        write_fixture(&extless_json, SAMPLE_JSON);
        write_fixture(&extless_yaml, SAMPLE_YAML);
        let _ = fs::create_dir(&swapped_dir);

        let mut toctou_input = make_raw_input(&swapped_dir, "swapped_dir");
        toctou_input.pre_stat = Some(fake_regular_pre_stat());

        let inputs = vec![
            make_raw_input(&missing, "missing_target"),
            make_raw_input(&empty_file, "empty_doc"),
            make_raw_input(&short_txt, "Makefile"),
            make_raw_input(&known_rs, "known.rs"),
            make_raw_input(&extless_json, "payload_blob"),
            make_raw_input(&extless_yaml, "deploy_cfg"),
            toctou_input,
        ];
        let reg = TagRegistry::sample_registry();
        let tiered = [
            ClassifierKind::MimeGuess,
            ClassifierKind::Infer,
            ClassifierKind::Magika,
            ClassifierKind::Identify,
        ];
        let batch_all = classify_batch_nogil_with_chain(&inputs, &tiered, None, &reg, None);
        assert_eq!(batch_all.len(), 7);
        assert!(batch_all[2].1.tags.contains("makefile"));
        assert!(batch_all[3].1.tags.contains("mime:text/x-rust"));
        assert!(batch_all[4].1.tags.contains("json"));
        assert!(batch_all[5].1.tags.contains("yaml"));
        assert!(batch_all[6].1.is_dir);

        let filter = FilterCriteria {
            include_tags: BTreeSet::from(["json".to_owned()]),
            exclude_tags: BTreeSet::new(),
            all_tags: false,
            shebang_filter: None,
        };
        let filtered = classify_batch_nogil_with_chain(
            &inputs,
            &[ClassifierKind::Magika],
            Some(&filter),
            &reg,
            None,
        );
        assert_eq!(filtered.len(), 2);
        assert_eq!(filtered[0].0, 4);
        assert_eq!(filtered[1].0, 6);

        let non_eligible = vec![
            make_raw_input(&missing, "missing_a"),
            make_raw_input(&missing, "missing_b"),
        ];
        let empty_batch = classify_batch_nogil_with_chain(
            &non_eligible,
            &[ClassifierKind::Magika],
            None,
            &reg,
            None,
        );
        assert_eq!(empty_batch.len(), 2);

        let batch_tuples = classify_magika_paths_batch(&[
            missing.as_path(),
            extless_json.as_path(),
            swapped_dir.as_path(),
        ]);
        assert_eq!(batch_tuples.len(), 3);
        assert!(batch_tuples[0].is_none());
        assert!(batch_tuples[1].is_some());
        assert!(batch_tuples[2].is_none());

        let _ = fs::remove_dir_all(&dir);
    }
}
