//! Unit tests for `findfmt_rs::fuzz_entrypoints` (#585, #590).

use std::path::Path;

use super::*;
use crate::fuzz_entrypoints_patterns::fuzz_patterns_and_ignore_in;

#[test]
fn fuzz_entrypoints_handle_normal_and_missing_scratch_base() {
    let (is_text, sb, toks) = fuzz_shebang_and_header_bytes(b"#!/usr/bin/env python3\nprint(1)\n");
    assert!(is_text);
    assert!(sb.is_some());
    assert_eq!(toks, vec!["python3"]);

    let (recon, mode_len, _) = fuzz_classifier_and_tags_bytes(b"app.py#!/bin/sh\n");
    assert!(recon);
    assert_eq!(mode_len, 10);
    let (_, alt_mode_len, _) = fuzz_classifier_and_tags_bytes(b"\x01\x01\x01app.py");
    assert_eq!(alt_mode_len, 10);

    let keys = fuzz_sort_and_gitignore_bytes(b"*.log\n\0a2\na10\n");
    assert_ne!(keys.len(), 0);
    let npm_keys = fuzz_sort_and_gitignore_bytes(b"{\"files\":[\"a.py\"]}a.py\nb.py\nc.py\nd.py");
    assert_ne!(npm_keys.len(), 0);

    let missing_base = Path::new("/nonexistent_findfmt_scratch_parent/missing");
    assert!(create_private_scratch_dir_in(missing_base).is_none());
    let (_, fallback_mode_len, _) = fuzz_classifier_and_tags_in(b"...", missing_base);
    assert_eq!(fallback_mode_len, 10);
    let fallback_keys = fuzz_sort_and_gitignore_in(b"*.pyc\na1\na2", missing_base);
    assert_ne!(fallback_keys.len(), 0);
}

#[test]
fn fuzz_patterns_and_zip_entrypoints_cover_all_sort_and_ignore_modes() {
    for prefix in [0x00_u8, 0x20, 0x40, 0x60, 0x9F] {
        let mut payload = vec![prefix];
        payload.extend_from_slice(
            b"*.py|*.rs\n*.skip\n{\"files\":[\"sub/keep.py\"]}\nsub/keep.py\nsub/\nroot.txt\n",
        );
        assert!(fuzz_patterns_and_ignore_bytes(&payload) > 0);
    }

    // Exact 3x18-byte layout so middle slice is pure JSON for PackageJsonFilesMatcher.
    let npm_payload = b"*.py|*.rs\n*.skip\n\n{\"files\":[\"a.py\"]}a.py\nsub/\nroot.txt";
    assert!(fuzz_patterns_and_ignore_bytes(npm_payload) > 0);

    let invalid_pat = b"\x03[z-a]\n*.log\n!keep.log\na.log\nkeep.log\n";
    assert!(fuzz_patterns_and_ignore_bytes(invalid_pat) > 0);

    let missing_base = Path::new("/nonexistent_findfmt_scratch_parent/missing");
    assert!(fuzz_patterns_and_ignore_in(b"*.py\n*.log\na.py\n", missing_base) > 0);

    assert!(fuzz_zip_precheck_bytes(b"plain text sample"));
    assert!(fuzz_zip_precheck_bytes(
        b"PK\x03\x04\x14\x00\x00\x00\x00\x00"
    ));
    assert!(fuzz_zip_precheck_bytes(b"\x7fELF\x02\x01\x01\x00"));
}
