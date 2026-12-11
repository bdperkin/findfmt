//! Unit tests for `tree_magic` `FreeDesktop` MIME hierarchy classification (#813).

use std::env;
use std::fs;
use std::ops::Deref;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use super::{
    TREE_MAGIC_HEADER_BYTES, TreeMagicStatus, classify_tree_magic_buffer, is_tree_magic_compiled,
    tree_magic_stage_outcome, tree_magic_status,
};
use crate::classifier::{
    ClassifierKind, RawClassifyInput, SymlinkState, chain_uses_python_mimetypes,
    classify_chain_nogil,
};
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

const SVG_DOC: &[u8] = concat!(
    "<?xml version=\"1.0\"?>\n",
    "<!DOCTYPE svg PUBLIC \"-//W3C//DTD SVG 1.1//EN\" ",
    "\"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd\">\n",
    "<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>\n",
)
.as_bytes();

struct TempDirGuard(PathBuf);

impl Deref for TempDirGuard {
    type Target = Path;

    fn deref(&self) -> &Self::Target {
        &self.0
    }
}

impl Drop for TempDirGuard {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn temp_test_dir(tag: &str) -> Result<TempDirGuard, Box<dyn std::error::Error>> {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = env::temp_dir().join(format!(
        "findfmt_rs_tm_{tag}_{}_{nanos}",
        std::process::id()
    ));
    fs::create_dir_all(&dir)?;
    Ok(TempDirGuard(dir))
}

#[test]
fn status_variants_and_classifier_aliases() {
    assert_eq!(TREE_MAGIC_HEADER_BYTES, 8192);
    let active = TreeMagicStatus::Active(PathBuf::from("/usr/share/mime/magic"));
    assert_eq!(
        active.as_code_and_path(),
        ("active", Some("/usr/share/mime/magic".to_owned()))
    );
    assert_eq!(
        TreeMagicStatus::MissingHostDb.as_code_and_path(),
        ("missing_db", None)
    );
    assert_eq!(
        TreeMagicStatus::NotCompiled.as_code_and_path(),
        ("not_compiled", None)
    );

    for alias in [
        "tree_magic",
        "tree-magic",
        "TREE_MAGIC_MINI",
        " tree-magic-mini ",
    ] {
        assert_eq!(
            ClassifierKind::from_name(alias),
            Some(ClassifierKind::TreeMagic)
        );
    }
}

#[test]
fn stage_outcome_text_lineage_and_binary_tags() {
    let (svg_tags, svg_sb, svg_mime) = tree_magic_stage_outcome(
        "image/svg+xml",
        &[
            "application/xml".to_owned(),
            "text/plain".to_owned(),
            String::new(),
        ],
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    let expected_svg = [
        "text",
        "image",
        "application",
        "mime:image/svg+xml",
        "mime:application/xml",
        "mime:text/plain",
    ];
    assert!(expected_svg.iter().all(|t| svg_tags.contains(*t)));
    assert!(!svg_tags.contains("binary"));
    assert!(svg_sb.is_none());
    assert_eq!(svg_mime.as_deref(), Some("image/svg+xml"));

    let (png_tags, _, _) = tree_magic_stage_outcome(
        "image/png",
        &[],
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    assert!(png_tags.contains("binary"));
    assert!(!png_tags.contains("text"));
    assert!(png_tags.contains("mime:image/png"));
}

#[cfg(not(feature = "classifier-tree-magic"))]
#[test]
fn disabled_feature_stub_and_chain_fallback() -> Result<(), Box<dyn std::error::Error>> {
    assert!(!is_tree_magic_compiled());
    assert_eq!(tree_magic_status(), TreeMagicStatus::NotCompiled);
    assert_eq!(classify_tree_magic_buffer(SVG_DOC), None);
    assert!(chain_uses_python_mimetypes(&[ClassifierKind::TreeMagic]));

    let dir = temp_test_dir("stub")?;
    let py_file = dir.join("app.py");
    let py_bytes = b"print('hi')\n";
    fs::write(&py_file, py_bytes)?;
    let input = RawClassifyInput {
        path: py_file.clone(),
        str_path: py_file.to_string_lossy().into_owned(),
        filename: "app.py".into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            true,
            true,
            u64::try_from(py_bytes.len()).unwrap_or(0),
            Some(RawStat::from_std_metadata(&fs::metadata(&py_file)?)),
        )),
        pre_guessed_mime: Some(Some("text/x-python".into())),
    };
    let reg = TagRegistry::sample_registry();

    let sole = classify_chain_nogil(&input, &[ClassifierKind::TreeMagic], &reg, None);
    assert!(sole.tags.contains("python"));
    assert_eq!(sole.mime_type.as_deref(), Some("text/x-python"));

    let chained = classify_chain_nogil(
        &input,
        &[ClassifierKind::TreeMagic, ClassifierKind::MimeGuess],
        &reg,
        None,
    );
    assert_eq!(chained.mime_type.as_deref(), Some("text/plain"));
    Ok(())
}

#[cfg(feature = "classifier-tree-magic")]
#[path = "tree_magic_runtime_tests.rs"]
mod runtime_subproc;

#[cfg(feature = "classifier-tree-magic")]
#[path = "tree_magic_parser_tests.rs"]
mod feature_enabled_tests;
