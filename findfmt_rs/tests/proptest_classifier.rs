//! Property-based (`proptest`) suite for `findfmt_rs` header, shebang, MIME, and tag classification (#585).

use std::collections::BTreeSet;
use std::path::PathBuf;
use std::sync::atomic::{AtomicU64, Ordering};

use _rust_ext::classifier::{
    ClassifierKind, RawClassifyInput, classify_batch_nogil, classify_chain_nogil,
    classify_one_nogil,
};
use _rust_ext::fuzz_entrypoints::{fuzz_classifier_and_tags_bytes, fuzz_shebang_and_header_bytes};
use _rust_ext::header::{TEXT_CHECK_BYTES, infer_magic_signature, is_text_buffer};
use _rust_ext::metadata::format_filemode;
use _rust_ext::mime::py_splitext;
use _rust_ext::shebang::{
    extract_shebang_from_buffer, parse_shebang_tokens, py_strip, shebang_split,
};
use _rust_ext::tags::TagRegistry;
use proptest::prelude::*;

static PROP_TMP_SEQ: AtomicU64 = AtomicU64::new(0);

struct TempDirGuard(PathBuf);

impl TempDirGuard {
    fn new(prefix: &str) -> std::io::Result<Self> {
        let pid = std::process::id();
        let seq = PROP_TMP_SEQ.fetch_add(1, Ordering::Relaxed);
        let dir = std::env::temp_dir().join(format!("{prefix}_{pid}_{seq}"));
        std::fs::create_dir(&dir)?;
        Ok(Self(dir))
    }
}

impl Drop for TempDirGuard {
    fn drop(&mut self) {
        let _ = std::fs::remove_dir_all(&self.0);
    }
}

proptest! {
    #![proptest_config(ProptestConfig {
        cases: 256,
        failure_persistence: None,
        .. ProptestConfig::default()
    })]

    #[test]
    fn prop_is_text_buffer_boundary_and_control_bytes(
        prefix in proptest::collection::vec(any::<u8>(), 0..=1536),
        tail in proptest::collection::vec(any::<u8>(), 0..=512),
    ) {
        let base_is_text = is_text_buffer(&prefix);
        if prefix.is_empty() {
            prop_assert!(base_is_text);
        }
        let inspected_len = prefix.len().min(TEXT_CHECK_BYTES);
        let has_disallowed = prefix[..inspected_len]
            .iter()
            .any(|&b| !matches!(b, 7..=13 | 27 | 0x20..=0x7E | 0x80..=0xFF));
        prop_assert_eq!(base_is_text, !has_disallowed);

        if prefix.len() >= TEXT_CHECK_BYTES {
            let mut extended = prefix;
            extended.extend_from_slice(&tail);
            prop_assert_eq!(is_text_buffer(&extended), base_is_text);
        }
    }

    #[test]
    fn prop_shebang_extraction_and_tokenization_never_panic(
        raw in proptest::collection::vec(any::<u8>(), 0..=2048),
    ) {
        let (_is_txt, extracted, tokens) = fuzz_shebang_and_header_bytes(&raw);
        if raw.starts_with(b"#!") {
            prop_assert!(extracted.is_some());
            if let Some(line) = extracted {
                prop_assert!(!line.contains('\n'));
                prop_assert_eq!(py_strip(&line), line.as_str());
            }
        } else {
            prop_assert!(extracted.is_none());
            prop_assert!(tokens.is_empty());
        }
    }

    #[test]
    fn prop_structured_shebang_env_quotes_and_nix_shell(
        use_env in any::<bool>(),
        use_split_flag in any::<bool>(),
        interp in "[a-zA-Z][a-zA-Z0-9_./-]{0,23}",
        arg in "[a-zA-Z0-9_=-]{0,16}",
        quote_choice in 0_u8..4_u8,
    ) {
        let formatted_interp = match quote_choice {
            1 => format!("'{interp}'"),
            2 => format!("\"{interp}\""),
            3 => format!("'{interp}"), // intentionally unclosed quote
            _ => interp.clone(),
        };
        let mut line = String::from("#!");
        if use_env {
            line.push_str("/usr/bin/env ");
            if use_split_flag {
                line.push_str("-S ");
            }
        }
        line.push_str(&formatted_interp);
        if !arg.is_empty() {
            line.push(' ');
            line.push_str(&arg);
        }
        line.push('\n');

        let extracted = extract_shebang_from_buffer(line.as_bytes());
        prop_assert!(extracted.is_some());
        let tokens = parse_shebang_tokens(line.as_bytes());
        if quote_choice != 3 {
            prop_assert!(!tokens.is_empty());
            prop_assert_eq!(&tokens[0], &interp);
        }
        let _ = shebang_split(&line);
    }

    #[test]
    fn prop_splitext_mime_and_tag_lookup_invariants(
        raw_path in "[\\PC/\\\\:.;,?=#]{0,96}",
    ) {
        let (stem, ext) = py_splitext(&raw_path);
        let joined = format!("{stem}{ext}");
        prop_assert_eq!(joined.as_str(), raw_path.as_str());
        if !ext.is_empty() {
            prop_assert!(ext.starts_with('.'));
            prop_assert!(!ext[1..].contains('.'));
        }

        let reg = TagRegistry::sample_registry();
        let _ = reg.tags_from_filename(&raw_path);
        let _ = reg.tags_from_interpreter(&raw_path);
        let mime = reg.guess_mime_type(&raw_path);
        if let Some(ref mt) = mime {
            prop_assert!(mt.contains('/'));
        }
    }

    #[test]
    fn prop_filemode_and_fuzz_classifier_harness(
        mode in any::<u32>(),
        payload in proptest::collection::vec(any::<u8>(), 0..=512),
    ) {
        let formatted = format_filemode(mode);
        prop_assert_eq!(formatted.len(), 10);
        prop_assert!(formatted.is_ascii());

        let (reconstructed, mode_len, tags) = fuzz_classifier_and_tags_bytes(&payload);
        prop_assert!(reconstructed);
        prop_assert_eq!(mode_len, 10);
        if tags.contains("file") {
            let has_text = tags.contains("text");
            let has_bin = tags.contains("binary");
            prop_assert!(has_text ^ has_bin);

            let has_exec = tags.contains("executable");
            let has_non_exec = tags.contains("non-executable");
            prop_assert!(has_exec ^ has_non_exec);
        }
    }

    #[test]
    fn prop_missing_file_classify_one_nogil_never_panics(
        name in "[a-zA-Z0-9._-]{0,32}",
        follow in any::<bool>(),
        accum in proptest::option::of(any::<u64>()),
    ) {
        let reg = TagRegistry::sample_registry();
        let missing = std::env::temp_dir().join(format!("findfmt_nonexistent_{}_{name}", std::process::id()));
        let input = RawClassifyInput {
            path: missing,
            str_path: name.clone(),
            filename: name,
            follow_symlinks: follow,
            accumulated_size: accum,
            pre_stat: Some((false, false, false, 0, None)),
            pre_guessed_mime: None,
        };
        let out = classify_one_nogil(&input, &reg, None);
        prop_assert!(!out.exists);
        let _: BTreeSet<String> = out.tags;
    }

    #[test]
    fn prop_shebang_crlf_cr_nul_malformed_utf8_and_long_lines(
        interp in "[a-z][a-z0-9_.-]{1,15}",
        extra_bytes in proptest::collection::vec(any::<u8>(), 0..=128),
        line_ending in prop_oneof![Just(b"\n".as_slice()), Just(b"\r\n".as_slice()), Just(b"\r".as_slice()), Just(b"".as_slice())],
        embed_nul in any::<bool>(),
        long_pad in any::<bool>(),
    ) {
        let mut buf = Vec::from(b"#!/usr/bin/env ".as_slice());
        buf.extend_from_slice(interp.as_bytes());
        if embed_nul {
            buf.push(0);
        }
        buf.extend_from_slice(&extra_bytes);
        if long_pad {
            buf.extend(std::iter::repeat_n(b'a', 9000));
        }
        buf.extend_from_slice(line_ending);
        buf.extend_from_slice(b"body_line\n");

        let extracted_a = extract_shebang_from_buffer(&buf);
        let extracted_b = extract_shebang_from_buffer(&buf);
        prop_assert_eq!(&extracted_a, &extracted_b);
        prop_assert!(extracted_a.is_some());
        if let Some(line) = extracted_a {
            prop_assert!(!line.contains('\n'));
            prop_assert_eq!(py_strip(&line), line.as_str());
        }

        let tokens_a = parse_shebang_tokens(&buf);
        let tokens_b = parse_shebang_tokens(&buf);
        prop_assert_eq!(tokens_a, tokens_b);
        prop_assert_eq!(is_text_buffer(&buf), is_text_buffer(&buf));
        prop_assert_eq!(infer_magic_signature(&buf), infer_magic_signature(&buf));
    }

    #[test]
    fn prop_nix_shell_multiline_shebang_extraction_is_deterministic(
        interp in prop_oneof![Just("bash"), Just("python3"), Just("sh"), Just("perl"), Just("ruby")],
        pkg in "[a-z][a-z0-9_-]{1,12}",
        use_crlf in any::<bool>(),
    ) {
        let eol = if use_crlf { "\r\n" } else { "\n" };
        let script = format!("#! /usr/bin/env nix-shell{eol}#! nix-shell -i {interp} -p {pkg}{eol}echo ok{eol}");
        let raw = script.as_bytes();
        let extracted = extract_shebang_from_buffer(raw);
        prop_assert!(extracted.is_some());
        let toks_a = parse_shebang_tokens(raw);
        let toks_b = parse_shebang_tokens(raw);
        prop_assert_eq!(&toks_a, &toks_b);
        prop_assert!(!toks_a.is_empty());
    }

    #[test]
    fn prop_classifier_and_batch_determinism_on_disk(
        stem in "[a-z][a-z0-9_]{0,12}",
        ext in prop_oneof![Just(""), Just(".py"), Just(".sh"), Just(".json"), Just(".bin"), Just(".txt")],
        payload in proptest::collection::vec(any::<u8>(), 0..=1536),
    ) {
        let guard = match TempDirGuard::new("findfmt_prop_cls") {
            Ok(dir) => dir,
            Err(err) => return Err(TestCaseError::fail(format!("create temp dir failed: {err}"))),
        };
        let filename = format!("{stem}{ext}");
        let path = guard.0.join(&filename);
        if let Err(err) = std::fs::write(&path, &payload) {
            return Err(TestCaseError::fail(format!("write fixture failed: {err}")));
        }
        let reg = TagRegistry::sample_registry();
        let input = RawClassifyInput {
            path,
            str_path: filename.clone(),
            filename,
            follow_symlinks: false,
            accumulated_size: None,
            pre_stat: None,
            pre_guessed_mime: None,
        };
        let one_a = classify_one_nogil(&input, &reg, None);
        let one_b = classify_one_nogil(&input, &reg, None);
        prop_assert_eq!(one_a.tags.clone(), one_b.tags);
        prop_assert_eq!(one_a.mime_type.clone(), one_b.mime_type);
        prop_assert_eq!(one_a.shebang.clone(), one_b.shebang);

        let batch = classify_batch_nogil(std::slice::from_ref(&input), None, &reg, None);
        prop_assert_eq!(batch.len(), 1);
        prop_assert_eq!(batch[0].1.tags.clone(), one_a.tags);
        prop_assert_eq!(batch[0].1.mime_type.clone(), one_a.mime_type);

        let chain = [
            ClassifierKind::MimeGuess,
            ClassifierKind::MimetypeDetector,
            ClassifierKind::FileFormat,
            ClassifierKind::Infer,
            ClassifierKind::Identify,
        ];
        let ch_a = classify_chain_nogil(&input, &chain, &reg, None);
        let ch_b = classify_chain_nogil(&input, &chain, &reg, None);
        prop_assert_eq!(ch_a.tags, ch_b.tags);
        prop_assert_eq!(ch_a.mime_type, ch_b.mime_type);
    }
}
