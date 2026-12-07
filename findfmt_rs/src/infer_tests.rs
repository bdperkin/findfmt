//! Unit tests for `infer` magic-byte signature matching and `ClassifierKind::Infer` (#811).

use std::env;
use std::fs;
use std::time::{SystemTime, UNIX_EPOCH};

use super::{INFER_HEADER_BYTES, infer_magic_signature};
use crate::classifier::{
    ClassifierKind, RawClassifyInput, SymlinkState, chain_uses_python_mimetypes,
    classify_chain_nogil,
};
use crate::classifier_helpers::infer_stage_outcome;
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

const PNG_HEADER: &[u8] = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR";
const PDF_HEADER: &[u8] = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n";
const HTML_HEADER: &[u8] = b"<!DOCTYPE html>\n<html><body>ok</body></html>\n";
const OLE2_HEADER: &[u8] = b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1\x00\x00\x00\x00\x00\x00\x00\x00";

#[test]
fn infer_signature_and_kind_parsing() {
    assert_eq!(INFER_HEADER_BYTES, 8192);
    assert_eq!(
        infer_magic_signature(PNG_HEADER),
        Some(("image/png", "png"))
    );
    assert_eq!(
        infer_magic_signature(PDF_HEADER),
        Some(("application/pdf", "pdf"))
    );
    assert_eq!(
        infer_magic_signature(HTML_HEADER),
        Some(("text/html", "html"))
    );
    assert_eq!(infer_magic_signature(OLE2_HEADER), None);
    assert_eq!(
        infer_magic_signature(b"\x50\x2a\x4d\x18\xff\xff\xff\xff"),
        None
    );
    assert_eq!(
        infer_magic_signature(b"\x50\x2a\x4d\x18\x02\x00\x00\x00\xaa\xbb\x28\xb5\x2f\xfd"),
        Some(("application/zstd", "zst"))
    );
    assert_eq!(infer_magic_signature(b"plain ascii text\n"), None);
    assert_eq!(infer_magic_signature(b""), None);

    assert_eq!(
        ClassifierKind::from_name("infer"),
        Some(ClassifierKind::Infer)
    );
    assert_eq!(
        ClassifierKind::from_name(" INFER "),
        Some(ClassifierKind::Infer)
    );
    assert!(!chain_uses_python_mimetypes(&[ClassifierKind::Infer]));
    assert!(!chain_uses_python_mimetypes(&[
        ClassifierKind::MimeGuess,
        ClassifierKind::Infer,
    ]));
}

#[test]
fn infer_stage_outcome_binary_and_text_tags() {
    let (bin_tags, bin_sb, bin_mime) = infer_stage_outcome(
        "application/octet-stream",
        "",
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    assert!(bin_tags.contains("binary"));
    assert!(bin_tags.contains("application"));
    assert!(bin_tags.contains("mime:application/octet-stream"));
    assert!(bin_sb.is_none());
    assert_eq!(bin_mime.as_deref(), Some("application/octet-stream"));

    let (txt_tags, _, _) = infer_stage_outcome(
        "text/html",
        "html",
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    assert!(txt_tags.contains("text"));
    assert!(!txt_tags.contains("binary"));
    assert!(txt_tags.contains("html"));
}

#[test]
fn classify_chain_infer_spoofed_extension_and_shared_header_fallthrough()
-> Result<(), Box<dyn std::error::Error>> {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = env::temp_dir().join(format!("findfmt_rs_inf_{}_{nanos}", std::process::id()));
    fs::create_dir_all(&dir)?;

    // Spoofed `.txt` file containing PNG magic bytes
    let spoofed = dir.join("spoofed.txt");
    fs::write(&spoofed, PNG_HEADER)?;
    let spoof_input = RawClassifyInput {
        path: spoofed.clone(),
        str_path: spoofed.to_string_lossy().into_owned(),
        filename: "spoofed.txt".into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            true,
            true,
            u64::try_from(PNG_HEADER.len()).unwrap_or(0),
            Some(RawStat::from_std_metadata(&fs::metadata(&spoofed)?)),
        )),
        pre_guessed_mime: None,
    };

    let reg = TagRegistry::sample_registry();
    let hit = classify_chain_nogil(&spoof_input, &[ClassifierKind::Infer], &reg, None);
    assert_eq!(hit.mime_type.as_deref(), Some("image/png"));
    assert!(hit.tags.contains("binary"));
    assert!(hit.tags.contains("png"));
    assert!(hit.tags.contains("image"));
    assert!(hit.tags.contains("mime:image/png"));
    assert!(hit.shebang.is_none());

    // Plain-text script misses `infer` and reuses single cached header into `identify`
    let script = dir.join("run_task");
    let script_bytes = b"#!/usr/bin/env python3\nprint('hello')\n";
    fs::write(&script, script_bytes)?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&script, fs::Permissions::from_mode(0o755))?;
    }
    let script_input = RawClassifyInput {
        path: script.clone(),
        str_path: script.to_string_lossy().into_owned(),
        filename: "run_task".into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            true,
            true,
            u64::try_from(script_bytes.len()).unwrap_or(0),
            Some(RawStat::from_std_metadata(&fs::metadata(&script)?)),
        )),
        pre_guessed_mime: None,
    };
    let miss_only = classify_chain_nogil(&script_input, &[ClassifierKind::Infer], &reg, None);
    assert!(miss_only.mime_type.is_none());
    assert!(miss_only.tags.contains("file"));

    let chained = classify_chain_nogil(
        &script_input,
        &[ClassifierKind::Infer, ClassifierKind::Identify],
        &reg,
        None,
    );
    assert!(chained.tags.contains("python"));
    assert_eq!(chained.shebang.as_deref(), Some("#!/usr/bin/env python3"));

    let _ = fs::remove_dir_all(&dir);
    Ok(())
}
