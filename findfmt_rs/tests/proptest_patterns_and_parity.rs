//! Property-based (`proptest`) suite for `-P`/`-I` patterns, crafted ZIP/ZIP64 prechecks, and multi-source walks (#789).

use std::path::Path;

use _rust_ext::dockerignore::DockerignoreMatcher;
use _rust_ext::fuzz_entrypoints::{
    fuzz_patterns_and_ignore_bytes, fuzz_shebang_and_header_bytes, fuzz_zip_precheck_bytes,
};
use _rust_ext::gitignore::GitignoreMatcher;
use proptest::prelude::*;

fn build_crafted_zip_with_mimetype(declared_len: u32, use_zip64: bool) -> Vec<u8> {
    let mut buf = Vec::new();
    // Minimal local header + "mimetype"
    buf.extend_from_slice(b"PK\x03\x04");
    buf.extend_from_slice(&[0_u8; 22]);
    buf.extend_from_slice(&8_u16.to_le_bytes()); // filename len
    buf.extend_from_slice(&0_u16.to_le_bytes()); // extra len
    buf.extend_from_slice(b"mimetype");

    let cd_offset = u32::try_from(buf.len()).unwrap_or(0);
    // Central directory header for stored "mimetype"
    buf.extend_from_slice(b"PK\x01\x02");
    buf.extend_from_slice(&[0_u8; 6]);
    buf.extend_from_slice(&0_u16.to_le_bytes()); // method 0 (stored)
    buf.extend_from_slice(&[0_u8; 8]);
    buf.extend_from_slice(&declared_len.to_le_bytes()); // compressed size
    buf.extend_from_slice(&declared_len.to_le_bytes()); // uncompressed size
    buf.extend_from_slice(&8_u16.to_le_bytes()); // filename len
    buf.extend_from_slice(&[0_u8; 12]);
    buf.extend_from_slice(&0_u32.to_le_bytes()); // local header offset
    buf.extend_from_slice(b"mimetype");

    if use_zip64 {
        let eocd64_offset = u64::try_from(buf.len()).unwrap_or(0);
        // Minimal ZIP64 EOCD record (56 bytes)
        buf.extend_from_slice(b"PK\x06\x06");
        buf.extend_from_slice(&44_u64.to_le_bytes());
        buf.extend_from_slice(&[0_u8; 20]);
        buf.extend_from_slice(&1_u64.to_le_bytes()); // entry count
        buf.extend_from_slice(&54_u64.to_le_bytes()); // cd size
        buf.extend_from_slice(&u64::from(cd_offset).to_le_bytes()); // cd offset
        // ZIP64 EOCD locator (20 bytes)
        buf.extend_from_slice(b"PK\x06\x07");
        buf.extend_from_slice(&0_u32.to_le_bytes());
        buf.extend_from_slice(&eocd64_offset.to_le_bytes());
        buf.extend_from_slice(&1_u32.to_le_bytes());
    }

    // Standard EOCD (22 bytes: signature + 4B disk numbers + counts + cd_size + cd_offset + comment_len)
    buf.extend_from_slice(b"PK\x05\x06");
    buf.extend_from_slice(&[0_u8; 4]);
    buf.extend_from_slice(&1_u16.to_le_bytes());
    buf.extend_from_slice(&1_u16.to_le_bytes());
    buf.extend_from_slice(&54_u32.to_le_bytes());
    buf.extend_from_slice(&cd_offset.to_le_bytes());
    buf.extend_from_slice(&0_u16.to_le_bytes());
    buf
}

proptest! {
    #![proptest_config(ProptestConfig {
        cases: 128,
        failure_persistence: None,
        .. ProptestConfig::default()
    })]

    #[test]
    fn prop_patterns_and_ignore_entrypoint_never_panics(
        raw in proptest::collection::vec(any::<u8>(), 0..=1024),
    ) {
        let evaluated = fuzz_patterns_and_ignore_bytes(&raw);
        prop_assert!(evaluated >= 1);
    }

    #[test]
    fn prop_crafted_zip_and_zip64_headers_never_panic_or_oom(
        declared_len in prop_oneof![
            Just(0_u32),
            Just(32_u32),
            Just(4097_u32),
            Just(u32::MAX),
            any::<u32>(),
        ],
        use_zip64 in any::<bool>(),
        truncate_at in 0_usize..=200_usize,
    ) {
        let mut zip_bytes = build_crafted_zip_with_mimetype(declared_len, use_zip64);
        if truncate_at < zip_bytes.len() {
            zip_bytes.truncate(truncate_at);
        }
        prop_assert!(fuzz_zip_precheck_bytes(&zip_bytes));
        let _ = fuzz_shebang_and_header_bytes(&zip_bytes);
    }

    #[test]
    fn prop_truncated_magic_prefixes_are_deterministic(
        magic in prop_oneof![
            Just(b"\x7fELF\x02\x01\x01\x00\x00\x00\x00\x00\x00\x00\x00\x00".as_slice()),
            Just(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR".as_slice()),
            Just(b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\n".as_slice()),
            Just(b"PK\x03\x04\x14\x00\x00\x00\x08\x00".as_slice()),
            Just(b"<?xml version=\"1.0\"?><svg/>".as_slice()),
        ],
        tail in proptest::collection::vec(any::<u8>(), 0..=128),
        cut in 0_usize..=32_usize,
    ) {
        let mut sample = Vec::from(magic);
        sample.extend_from_slice(&tail);
        if cut < sample.len() {
            sample.truncate(cut);
        }
        prop_assert!(fuzz_zip_precheck_bytes(&sample));
        let a = fuzz_shebang_and_header_bytes(&sample);
        let b = fuzz_shebang_and_header_bytes(&sample);
        prop_assert_eq!(a, b);
    }

    #[test]
    fn prop_pathological_wildcards_evaluate_deterministically(
        star_repeats in 2_usize..=10_usize,
        path_segments in proptest::collection::vec("[ab]{1,4}", 2..=12),
    ) {
        let root = Path::new("/nfa_repo");
        let pat = format!("{}z", "a**/".repeat(star_repeats));
        let candidate = root.join(path_segments.join("/"));

        let (gi, _errs) = GitignoreMatcher::from_text(root, &pat);
        let g1 = gi.is_ignored(&candidate, false);
        let g2 = gi.is_ignored(&candidate, false);
        prop_assert_eq!(g1, g2);

        if let Some(di) = DockerignoreMatcher::from_text(root, &pat) {
            let d1 = di.check_scoped(&candidate, false);
            let d2 = di.check_scoped(&candidate, false);
            prop_assert_eq!(d1, d2);
        }
    }
}
