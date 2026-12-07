//! Unit tests for `mimetype_detector_backend` across compiled and uncompiled feature sets (#812).

use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use super::{
    classify_mimetype_detector_buffer, is_mimetype_detector_compiled,
    mimetype_detector_stage_outcome, mimetype_detector_status_code,
};
use crate::classifier::{
    ClassifierKind, RawClassifyInput, SymlinkState, chain_uses_python_mimetypes,
    classify_chain_nogil,
};
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

static TEST_SEQ: AtomicU64 = AtomicU64::new(0);

const PNG_DOC: &[u8] = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde";

fn temp_test_dir(tag: &str) -> Result<PathBuf, Box<dyn std::error::Error>> {
    let seq = TEST_SEQ.fetch_add(1, Ordering::Relaxed);
    let pid = std::process::id();
    let dir = env::temp_dir().join(format!("findfmt_md_test_{tag}_{pid}_{seq}"));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir)?;
    Ok(dir)
}

fn make_raw_input(path: &Path, filename: &str, payload_len: usize) -> RawClassifyInput {
    let raw_stat = fs::metadata(path)
        .ok()
        .map(|m| RawStat::from_std_metadata(&m));
    let exists = raw_stat.is_some();
    let is_file = raw_stat.as_ref().is_some_and(RawStat::is_reg);
    RawClassifyInput {
        path: path.to_path_buf(),
        str_path: path.to_string_lossy().into_owned(),
        filename: filename.into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            exists,
            is_file,
            u64::try_from(payload_len).unwrap_or(0),
            raw_stat,
        )),
        pre_guessed_mime: None,
    }
}

#[test]
fn classifier_kind_and_stage_outcome_tags() {
    for alias in [
        "mimetype_detector",
        "mimetype-detector",
        "MIMETYPE_DETECTOR",
        "  MIMETYPE-DETECTOR ",
    ] {
        assert_eq!(
            ClassifierKind::from_name(alias),
            Some(ClassifierKind::MimetypeDetector)
        );
    }

    let (svg_tags, sb, mt) = mimetype_detector_stage_outcome(
        "image/svg+xml",
        ".svg",
        &["text/plain".to_owned(), String::new()],
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    assert_eq!(sb, None);
    assert_eq!(mt.as_deref(), Some("image/svg+xml"));
    for expected in [
        "file",
        "non-executable",
        "text",
        "svg",
        "image",
        "mime:image/svg+xml",
        "mime:text/plain",
    ] {
        assert!(svg_tags.contains(expected), "missing {expected}");
    }

    let (tgz_tags, _, _) = mimetype_detector_stage_outcome(
        "application/x-compressed-tar",
        "tar.gz",
        &["application/gzip".to_owned()],
        true,
        &SymlinkState::NotSymlink,
        true,
        true,
    );
    for expected in [
        "executable",
        "binary",
        "tar.gz",
        "gz",
        "application",
        "mime:application/x-compressed-tar",
        "mime:application/gzip",
    ] {
        assert!(tgz_tags.contains(expected), "missing {expected}");
    }

    let (text_tags, _, _) = mimetype_detector_stage_outcome(
        "text/html",
        "",
        &[],
        false,
        &SymlinkState::Symlink(None),
        false,
        false,
    );
    assert!(text_tags.contains("text"));
    assert!(text_tags.contains("symlink"));
}

#[cfg(not(feature = "classifier-mimetype-detector"))]
#[test]
fn uncompiled_mimetype_detector_stubs_and_fallbacks() -> Result<(), Box<dyn std::error::Error>> {
    assert!(!is_mimetype_detector_compiled());
    assert_eq!(mimetype_detector_status_code(), "not_compiled");
    assert_eq!(classify_mimetype_detector_buffer(PNG_DOC), None);
    assert!(chain_uses_python_mimetypes(&[
        ClassifierKind::MimetypeDetector
    ]));

    let dir = temp_test_dir("uncompiled")?;
    let sample = dir.join("app.py");
    fs::write(&sample, b"x = 1\n")?;
    let reg = TagRegistry::sample_registry();
    let input = make_raw_input(&sample, "app.py", 6);

    let sole = classify_chain_nogil(&input, &[ClassifierKind::MimetypeDetector], &reg, None);
    assert!(sole.tags.contains("python"));

    let chained = classify_chain_nogil(
        &input,
        &[ClassifierKind::MimetypeDetector, ClassifierKind::MimeGuess],
        &reg,
        None,
    );
    assert_eq!(chained.mime_type.as_deref(), Some("text/plain"));
    let _ = fs::remove_dir_all(&dir);
    Ok(())
}

#[cfg(feature = "classifier-mimetype-detector")]
mod feature_enabled_tests {
    use std::fs;

    use super::{
        ClassifierKind, PNG_DOC, TagRegistry, chain_uses_python_mimetypes, classify_chain_nogil,
        classify_mimetype_detector_buffer, is_mimetype_detector_compiled, make_raw_input,
        mimetype_detector_status_code, temp_test_dir,
    };

    const SVG_DOC: &[u8] =
        b"<?xml version=\"1.0\"?>\n<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"10\"></svg>\n";
    const HTML_DOC: &[u8] =
        b"<!DOCTYPE html>\n<html><head><title>t</title></head><body>ok</body></html>\n";

    #[test]
    fn buffer_tree_detection_charset_stripping_and_ancestors()
    -> Result<(), Box<dyn std::error::Error>> {
        assert!(is_mimetype_detector_compiled());
        assert_eq!(mimetype_detector_status_code(), "active");
        assert!(!chain_uses_python_mimetypes(&[
            ClassifierKind::MimetypeDetector
        ]));

        for sample in [b"".as_slice(), &[0_u8; 64], b"plain ascii words\n"] {
            assert_eq!(classify_mimetype_detector_buffer(sample), None);
        }
        assert_eq!(
            classify_mimetype_detector_buffer(PNG_DOC),
            Some(("image/png".to_owned(), "png".to_owned(), Vec::new()))
        );

        let (html_mime, html_ext, html_anc) =
            classify_mimetype_detector_buffer(HTML_DOC).ok_or("expected HTML match")?;
        assert_eq!(html_mime, "text/html");
        assert_eq!(html_ext, "html");
        assert!(html_anc.contains(&"text/plain".to_owned()));

        let (svg_mime, svg_ext, svg_anc) =
            classify_mimetype_detector_buffer(SVG_DOC).ok_or("expected SVG match")?;
        assert_eq!(svg_mime, "image/svg+xml");
        assert_eq!(svg_ext, "svg");
        assert!(svg_anc.contains(&"text/plain".to_owned()));
        Ok(())
    }

    #[test]
    fn chain_dispatch_and_plain_text_fallthrough() -> Result<(), Box<dyn std::error::Error>> {
        let dir = temp_test_dir("active")?;
        let svg_file = dir.join("icon.unknown");
        fs::write(&svg_file, SVG_DOC)?;
        let reg = TagRegistry::sample_registry();
        let svg_in = make_raw_input(&svg_file, "icon.unknown", SVG_DOC.len());
        let res = classify_chain_nogil(&svg_in, &[ClassifierKind::MimetypeDetector], &reg, None);
        assert_eq!(res.mime_type.as_deref(), Some("image/svg+xml"));
        assert!(res.tags.contains("svg"));
        assert!(res.tags.contains("mime:image/svg+xml"));
        assert!(res.tags.contains("text"));

        let plain_py = dir.join("note.py");
        fs::write(&plain_py, b"hello = 42\n")?;
        let plain_in = make_raw_input(&plain_py, "note.py", 11);
        let fallthrough = classify_chain_nogil(
            &plain_in,
            &[ClassifierKind::MimetypeDetector, ClassifierKind::Identify],
            &reg,
            None,
        );
        assert!(fallthrough.tags.contains("python"));

        let _ = fs::remove_dir_all(&dir);
        Ok(())
    }
}
