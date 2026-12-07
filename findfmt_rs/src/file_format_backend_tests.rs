//! Unit tests for `file_format_backend` across compiled and uncompiled feature sets (#812).

use std::env;
use std::fs;
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicU64, Ordering};

use super::{
    FileFormatPathScan, classify_file_format_buffer, classify_file_format_path,
    file_format_status_code, is_file_format_compiled, scan_file_format_path,
};
use crate::classifier::{
    ClassifierKind, RawClassifyInput, chain_uses_python_mimetypes, classify_chain_nogil,
};
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

static TEST_SEQ: AtomicU64 = AtomicU64::new(0);

const PNG_DOC: &[u8] = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde";

fn temp_test_dir(tag: &str) -> Result<PathBuf, Box<dyn std::error::Error>> {
    let seq = TEST_SEQ.fetch_add(1, Ordering::Relaxed);
    let pid = std::process::id();
    let dir = env::temp_dir().join(format!("findfmt_ff_test_{tag}_{pid}_{seq}"));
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
fn classifier_kind_parsing_for_file_format() {
    for alias in [
        "file_format",
        "file-format",
        "FILE_FORMAT",
        "  FILE-FORMAT ",
    ] {
        assert_eq!(
            ClassifierKind::from_name(alias),
            Some(ClassifierKind::FileFormat)
        );
    }
}

#[cfg(not(feature = "classifier-file-format"))]
#[test]
fn uncompiled_file_format_stubs_and_fallbacks() -> Result<(), Box<dyn std::error::Error>> {
    assert!(!is_file_format_compiled());
    assert_eq!(file_format_status_code(), "not_compiled");
    assert_eq!(classify_file_format_buffer(PNG_DOC), None);
    let dir = temp_test_dir("uncompiled")?;
    let sample = dir.join("script.py");
    fs::write(&sample, b"#!/usr/bin/env python3\nx = 1\n")?;
    assert_eq!(classify_file_format_path(&sample), None);
    assert!(matches!(
        scan_file_format_path(&sample),
        FileFormatPathScan::Unmatched
    ));
    assert!(chain_uses_python_mimetypes(&[ClassifierKind::FileFormat]));

    let reg = TagRegistry::sample_registry();
    let input = make_raw_input(&sample, "script.py", 29);
    let sole = classify_chain_nogil(&input, &[ClassifierKind::FileFormat], &reg, None);
    assert!(sole.tags.contains("python"));

    let chained = classify_chain_nogil(
        &input,
        &[ClassifierKind::FileFormat, ClassifierKind::MimeGuess],
        &reg,
        None,
    );
    assert_eq!(chained.mime_type.as_deref(), Some("text/plain"));
    let _ = fs::remove_dir_all(&dir);
    Ok(())
}

#[cfg(feature = "classifier-file-format")]
mod feature_enabled_tests {
    use std::fs;

    use super::{
        ClassifierKind, FileFormatPathScan, PNG_DOC, RawClassifyInput, TagRegistry,
        chain_uses_python_mimetypes, classify_chain_nogil, classify_file_format_buffer,
        classify_file_format_path, file_format_status_code, is_file_format_compiled,
        make_raw_input, scan_file_format_path, temp_test_dir,
    };

    const PDF_DOC: &[u8] = b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n";

    fn crc32(bytes: &[u8]) -> u32 {
        let mut crc = 0xFFFF_FFFF_u32;
        for &b in bytes {
            crc ^= u32::from(b);
            for _ in 0..8 {
                let mask = (crc & 1).wrapping_neg();
                crc = (crc >> 1) ^ (0xEDB8_8320 & mask);
            }
        }
        !crc
    }

    fn build_stored_zip(entries: &[(&str, &[u8])]) -> Vec<u8> {
        let mut out = Vec::new();
        let mut cd = Vec::new();
        for &(name, data) in entries {
            let local_off = u32::try_from(out.len()).unwrap_or(0);
            let name_b = name.as_bytes();
            let name_len = u16::try_from(name_b.len()).unwrap_or(0);
            let data_len = u32::try_from(data.len()).unwrap_or(0);
            let sum = crc32(data);

            out.extend_from_slice(b"PK\x03\x04\x14\x00\x00\x00\x00\x00\x00\x00\x00\x00");
            out.extend_from_slice(&sum.to_le_bytes());
            out.extend_from_slice(&data_len.to_le_bytes());
            out.extend_from_slice(&data_len.to_le_bytes());
            out.extend_from_slice(&name_len.to_le_bytes());
            out.extend_from_slice(&0_u16.to_le_bytes());
            out.extend_from_slice(name_b);
            out.extend_from_slice(data);

            cd.extend_from_slice(b"PK\x01\x02\x14\x00\x14\x00\x00\x00\x00\x00\x00\x00\x00\x00");
            cd.extend_from_slice(&sum.to_le_bytes());
            cd.extend_from_slice(&data_len.to_le_bytes());
            cd.extend_from_slice(&data_len.to_le_bytes());
            cd.extend_from_slice(&name_len.to_le_bytes());
            cd.extend_from_slice(&[0_u8; 12]);
            cd.extend_from_slice(&local_off.to_le_bytes());
            cd.extend_from_slice(name_b);
        }
        let cd_off = u32::try_from(out.len()).unwrap_or(0);
        let cd_len = u32::try_from(cd.len()).unwrap_or(0);
        let count = u16::try_from(entries.len()).unwrap_or(0);
        out.extend_from_slice(&cd);
        out.extend_from_slice(b"PK\x05\x06\x00\x00\x00\x00");
        out.extend_from_slice(&count.to_le_bytes());
        out.extend_from_slice(&count.to_le_bytes());
        out.extend_from_slice(&cd_len.to_le_bytes());
        out.extend_from_slice(&cd_off.to_le_bytes());
        out.extend_from_slice(&0_u16.to_le_bytes());
        out
    }

    fn build_cfb_with_clsid(clsid_le: [u8; 16]) -> Vec<u8> {
        let mut buf = vec![0_u8; 1024];
        buf[..8].copy_from_slice(b"\xD0\xCF\x11\xE0\xA1\xB1\x1A\xE1");
        buf[26..28].copy_from_slice(&0x0003_u16.to_le_bytes());
        buf[48..52].copy_from_slice(&0_u32.to_le_bytes());
        buf[592..608].copy_from_slice(&clsid_le);
        buf
    }

    fn build_matroska_video() -> Vec<u8> {
        let mut mkv = Vec::new();
        mkv.extend_from_slice(b"\x1A\x45\xDF\xA3\x8B\x42\x82\x88matroska");
        mkv.extend_from_slice(b"\x18\x53\x80\x67\x99");
        mkv.extend_from_slice(b"\x16\x54\xAE\x6B\x94");
        mkv.extend_from_slice(b"\xAE\x92\x86\x8FV_MPEG4/ISO/AVC");
        mkv
    }

    #[test]
    fn buffer_matching_and_container_disambiguation() -> Result<(), Box<dyn std::error::Error>> {
        assert!(is_file_format_compiled());
        assert_eq!(file_format_status_code(), "active");
        assert!(!chain_uses_python_mimetypes(&[ClassifierKind::FileFormat]));

        for sample in [b"".as_slice(), b"plain text notes\n", &[0_u8; 64]] {
            assert_eq!(classify_file_format_buffer(sample), None);
        }
        assert_eq!(
            classify_file_format_buffer(PNG_DOC),
            Some(("image/png".to_owned(), "png".to_owned()))
        );
        assert_eq!(
            classify_file_format_buffer(PDF_DOC),
            Some(("application/pdf".to_owned(), "pdf".to_owned()))
        );

        let padding = vec![b'A'; 5000];
        let docx = build_stored_zip(&[
            ("docProps/padding.txt", &padding),
            ("word/document.xml", b"<w:document/>"),
        ]);
        let xlsx = build_stored_zip(&[("xl/workbook.xml", b"<workbook/>")]);
        let epub = build_stored_zip(&[("mimetype", b"application/epub+zip")]);
        let plain_zip = build_stored_zip(&[("notes/readme.txt", b"hello")]);
        let mkv = build_matroska_video();
        let cfb_doc = build_cfb_with_clsid([
            0x06, 0x09, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0xC0, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x46,
        ]);
        let cfb_xls = build_cfb_with_clsid([
            0x20, 0x08, 0x02, 0x00, 0x00, 0x00, 0x00, 0x00, 0xC0, 0x00, 0x00, 0x00, 0x00, 0x00,
            0x00, 0x46,
        ]);

        let dir = temp_test_dir("containers")?;
        let cases: &[(&str, &[u8], (&str, &str))] = &[
            (
                "padded_report.bin",
                &docx,
                (
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "docx",
                ),
            ),
            (
                "budget.bin",
                &xlsx,
                (
                    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    "xlsx",
                ),
            ),
            ("book.bin", &epub, ("application/epub+zip", "epub")),
            ("archive.bin", &plain_zip, ("application/zip", "zip")),
            ("clip.bin", &mkv, ("video/matroska", "mkv")),
            ("spec.bin", PDF_DOC, ("application/pdf", "pdf")),
            ("legacy_word.bin", &cfb_doc, ("application/msword", "doc")),
            (
                "legacy_sheet.bin",
                &cfb_xls,
                ("application/vnd.ms-excel", "xls"),
            ),
        ];

        let reg = TagRegistry::sample_registry();
        for &(name, payload, expected) in cases {
            let p = dir.join(name);
            fs::write(&p, payload)?;
            assert_eq!(
                classify_file_format_path(&p),
                Some((expected.0.to_owned(), expected.1.to_owned()))
            );
            let inp = make_raw_input(&p, name, payload.len());
            let res = classify_chain_nogil(&inp, &[ClassifierKind::FileFormat], &reg, None);
            assert_eq!(res.mime_type.as_deref(), Some(expected.0));
            assert!(res.tags.contains(expected.1));
        }

        let _ = fs::remove_dir_all(&dir);
        Ok(())
    }

    #[test]
    fn plain_text_fallthrough_and_non_regular_safety() -> Result<(), Box<dyn std::error::Error>> {
        let dir = temp_test_dir("nonreg")?;
        let reg = TagRegistry::sample_registry();

        let txt_p = dir.join("script.py");
        fs::write(&txt_p, b"print('hi')\n")?;
        assert_eq!(classify_file_format_path(&txt_p), None);
        let txt_in = make_raw_input(&txt_p, "script.py", 12);
        let chained = classify_chain_nogil(
            &txt_in,
            &[ClassifierKind::FileFormat, ClassifierKind::Identify],
            &reg,
            None,
        );
        assert!(chained.tags.contains("python"));

        assert_eq!(classify_file_format_path(&dir.join("absent.bin")), None);
        assert_eq!(classify_file_format_path(&dir), None);
        assert!(matches!(
            scan_file_format_path(&dir),
            FileFormatPathScan::NonRegular(_)
        ));

        let swapped_input = RawClassifyInput {
            path: dir.clone(),
            str_path: dir.to_string_lossy().into_owned(),
            filename: "swapped_dir".into(),
            follow_symlinks: false,
            accumulated_size: None,
            pre_stat: Some((false, true, true, 128, None)),
            pre_guessed_mime: None,
        };
        let swapped_res =
            classify_chain_nogil(&swapped_input, &[ClassifierKind::FileFormat], &reg, None);
        assert_eq!(swapped_res.mime_type, None);
        assert!(!swapped_res.tags.contains("file"));

        let _ = fs::remove_dir_all(&dir);
        Ok(())
    }
}
