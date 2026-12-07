//! Subprocess runtime tests for `tree_magic` host DB discovery and chain dispatch (#813).

use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use super::feature_enabled_tests::{PNG_DOC, XHTML_DOC, XML_DOC, write_synthetic_mime_db};
use super::{
    ClassifierKind, RawClassifyInput, RawStat, SVG_DOC, TagRegistry, TreeMagicStatus,
    chain_uses_python_mimetypes, classify_chain_nogil, classify_tree_magic_buffer, temp_test_dir,
    tree_magic_status,
};

fn make_raw_input(
    path: &Path,
    filename: &str,
    payload_len: usize,
) -> Result<RawClassifyInput, Box<dyn std::error::Error>> {
    Ok(RawClassifyInput {
        path: path.to_path_buf(),
        str_path: path.to_string_lossy().into_owned(),
        filename: filename.into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            true,
            true,
            u64::try_from(payload_len).unwrap_or(0),
            Some(RawStat::from_std_metadata(&fs::metadata(path)?)),
        )),
        pre_guessed_mime: None,
    })
}

fn verify_missing_child() -> Result<(), Box<dyn std::error::Error>> {
    assert_eq!(tree_magic_status(), TreeMagicStatus::MissingHostDb);
    assert_eq!(tree_magic_status(), TreeMagicStatus::MissingHostDb);
    assert_eq!(classify_tree_magic_buffer(SVG_DOC), None);
    assert!(chain_uses_python_mimetypes(&[ClassifierKind::TreeMagic]));

    let work = temp_test_dir("missing_walk")?;
    let py_path = work.join("app.py");
    fs::write(&py_path, b"x = 1\n")?;
    let py_in = make_raw_input(&py_path, "app.py", 6)?;
    let reg = TagRegistry::sample_registry();
    let chained = classify_chain_nogil(
        &py_in,
        &[ClassifierKind::TreeMagic, ClassifierKind::MimeGuess],
        &reg,
        None,
    );
    assert_eq!(chained.mime_type.as_deref(), Some("text/plain"));
    Ok(())
}

type SampleCase<'a> = (&'a [u8], Option<(&'a str, &'a [&'a str])>);

fn verify_synthetic_child() -> Result<(), Box<dyn std::error::Error>> {
    let expected_magic = PathBuf::from(env::var("TREE_MAGIC_DIR")?).join("magic");
    assert_eq!(tree_magic_status(), TreeMagicStatus::Active(expected_magic));
    assert!(!chain_uses_python_mimetypes(&[ClassifierKind::TreeMagic]));

    let cases: &[SampleCase<'_>] = &[
        (
            SVG_DOC,
            Some(("image/svg+xml", &["application/xml", "text/plain"])),
        ),
        (
            XHTML_DOC,
            Some(("application/xhtml+xml", &["application/xml", "text/plain"])),
        ),
        (XML_DOC, Some(("application/xml", &["text/plain"]))),
        (PNG_DOC, Some(("image/png", &[]))),
        (b"plain ascii notes\n", None),
    ];
    for &(sample, expected) in cases {
        let expected_owned = expected.map(|(m, ancs)| {
            (
                m.to_owned(),
                ancs.iter().map(|s| (*s).to_owned()).collect::<Vec<_>>(),
            )
        });
        assert_eq!(classify_tree_magic_buffer(sample), expected_owned);
    }

    let work = temp_test_dir("child_walk")?;
    let svg_path = work.join("diagram.unknown");
    fs::write(&svg_path, SVG_DOC)?;
    let svg_in = make_raw_input(&svg_path, "diagram.unknown", SVG_DOC.len())?;
    let reg = TagRegistry::sample_registry();
    let res = classify_chain_nogil(&svg_in, &[ClassifierKind::TreeMagic], &reg, None);
    assert_eq!(res.mime_type.as_deref(), Some("image/svg+xml"));
    assert!(res.tags.contains("mime:application/xml"));

    let plain_path = work.join("notes.py");
    fs::write(&plain_path, b"x = 1\n")?;
    let plain_in = make_raw_input(&plain_path, "notes.py", 6)?;
    let fallthrough = classify_chain_nogil(
        &plain_in,
        &[ClassifierKind::TreeMagic, ClassifierKind::Identify],
        &reg,
        None,
    );
    assert!(fallthrough.tags.contains("python"));
    Ok(())
}

#[test]
fn runtime_tree_magic_missing_and_synthetic_db_subprocesses()
-> Result<(), Box<dyn std::error::Error>> {
    match env::var("FINDFMT_TM_CHILD_MODE").as_deref() {
        Ok("missing") => return verify_missing_child(),
        Ok("synthetic") => return verify_synthetic_child(),
        _ => {}
    }

    let dir = temp_test_dir("subproc")?;
    let empty_db = dir.join("empty");
    let synth_db = dir.join("synth");
    fs::create_dir_all(&empty_db)?;
    fs::create_dir_all(&synth_db)?;
    write_synthetic_mime_db(&synth_db)?;

    let exe = env::current_exe()?;
    let test_name = concat!(
        "tree_magic::tests::runtime_subproc::",
        "runtime_tree_magic_missing_and_synthetic_db_subprocesses",
    );

    for (mode, tm_dir) in [("missing", &empty_db), ("synthetic", &synth_db)] {
        let out = Command::new(&exe)
            .args(["--exact", test_name, "--nocapture"])
            .env("FINDFMT_TM_CHILD_MODE", mode)
            .env("TREE_MAGIC_DIR", tm_dir)
            .output()?;
        assert!(
            out.status.success(),
            "child mode {mode} failed: {}",
            String::from_utf8_lossy(&out.stderr),
        );
    }
    Ok(())
}
