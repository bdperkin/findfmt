//! Property-based (`proptest`) suite for `findfmt_rs` natural version sort keys and gitignore globs (#585).

use std::cmp::Ordering;
use std::path::Path;

use _rust_ext::dockerignore::DockerignoreMatcher;
use _rust_ext::fuzz_entrypoints::fuzz_sort_and_gitignore_bytes;
use _rust_ext::gitignore::{
    GitignoreMatcher, compile_glob_matcher, is_active_gitignore_line, trim_gitignore_line,
};
use _rust_ext::npm_files::PackageJsonFilesMatcher;
use _rust_ext::sorting::{compare_natural, decimal_digit_value, natural_sort_key};
use proptest::prelude::*;

fn encode_in_unicode_decimal_base(mut value: u64, zero_base: u32) -> String {
    if value == 0 {
        return char::from_u32(zero_base).unwrap_or('0').to_string();
    }
    let mut digits = Vec::new();
    while value > 0 {
        let rem = u32::try_from(value % 10).unwrap_or(0);
        digits.push(char::from_u32(zero_base + rem).unwrap_or('0'));
        value /= 10;
    }
    digits.into_iter().rev().collect()
}

proptest! {
    #![proptest_config(ProptestConfig {
        cases: 256,
        failure_persistence: None,
        .. ProptestConfig::default()
    })]

    #[test]
    fn prop_natural_sort_total_order_axioms(
        a in "\\PC{0,48}",
        b in "\\PC{0,48}",
        c in "\\PC{0,48}",
        ignore_case in any::<bool>(),
    ) {
        // Reflexivity
        prop_assert_eq!(compare_natural(&a, &a, ignore_case), Ordering::Equal);

        // Antisymmetry
        let ab = compare_natural(&a, &b, ignore_case);
        let ba = compare_natural(&b, &a, ignore_case);
        prop_assert_eq!(ab, ba.reverse());

        // Transitivity on any sorted triple
        let mut triple = [&a, &b, &c];
        triple.sort_by(|x, y| compare_natural(x, y, ignore_case));
        let k0 = natural_sort_key(triple[0], ignore_case);
        let k1 = natural_sort_key(triple[1], ignore_case);
        let k2 = natural_sort_key(triple[2], ignore_case);
        prop_assert!(k0 <= k1);
        prop_assert!(k1 <= k2);
        prop_assert!(k0 <= k2);
    }

    #[test]
    fn prop_natural_sort_numeric_and_unicode_digit_monotonicity(
        prefix in "[a-zA-Z_]{1,8}",
        suffix in "\\.[a-z]{1,4}",
        n1 in 0_u64..1_000_000_u64,
        n2 in 0_u64..1_000_000_u64,
        script_base in prop_oneof![Just(0x0660_u32), Just(0x0966_u32), Just(0xFF10_u32), Just(0x1D7CE_u32)],
        big_len_a in 40_usize..80_usize,
        big_len_b in 81_usize..120_usize,
    ) {
        let s1 = format!("{prefix}{n1}{suffix}");
        let s2 = format!("{prefix}{n2}{suffix}");
        prop_assert_eq!(compare_natural(&s1, &s2, false), n1.cmp(&n2));

        let u1 = format!("{prefix}{}{suffix}", encode_in_unicode_decimal_base(n1, script_base));
        let u2 = format!("{prefix}{}{suffix}", encode_in_unicode_decimal_base(n2, script_base));
        prop_assert_eq!(compare_natural(&u1, &u2, false), n1.cmp(&n2));

        // Arbitrary-precision digit runs beyond u128::MAX never overflow
        let huge_smaller = format!("{prefix}{}{suffix}", "9".repeat(big_len_a));
        let huge_larger = format!("{prefix}1{}{suffix}", "0".repeat(big_len_b));
        prop_assert_eq!(compare_natural(&huge_smaller, &huge_larger, false), Ordering::Less);
    }

    #[test]
    fn prop_unicode_decimal_digit_blocks_preserve_numeric_value(
        digit in 0_u8..=9_u8,
    ) {
        // Sample ASCII, Arabic-Indic, Extended Arabic-Indic, Devanagari, Fullwidth, Math Bold
        let bases: [u32; 6] = [0x0030, 0x0660, 0x06F0, 0x0966, 0xFF10, 0x1D7CE];
        for base in bases {
            let maybe_ch = char::from_u32(base + u32::from(digit));
            prop_assert!(maybe_ch.is_some());
            if let Some(ch) = maybe_ch {
                prop_assert_eq!(decimal_digit_value(ch), Some(digit));
            }
        }
    }

    #[test]
    fn prop_trim_gitignore_line_whitespace_and_escape_invariants(
        body in "[a-zA-Z0-9*?._/-]{0,32}",
        leading_spaces in 0_usize..=4_usize,
        slashes in 0_usize..=5_usize,
        trailing_spaces in 0_usize..=5_usize,
        crlf in prop_oneof![Just(""), Just("\n"), Just("\r\n")],
    ) {
        let raw = format!(
            "{}{}{}{}{}",
            " ".repeat(leading_spaces),
            body,
            "\\".repeat(slashes),
            " ".repeat(trailing_spaces),
            crlf,
        );
        let trimmed = trim_gitignore_line(&raw);
        prop_assert!(!trimmed.ends_with('\n'));
        prop_assert!(!trimmed.ends_with('\r'));

        if !body.is_empty() {
            prop_assert!(trimmed.starts_with(&" ".repeat(leading_spaces)));
            if trailing_spaces > 0 && slashes % 2 == 1 {
                // Exactly one escaped trailing space remains
                let expected = format!(
                    "{}{}{}\\ ",
                    " ".repeat(leading_spaces),
                    body,
                    "\\".repeat(slashes - 1),
                );
                prop_assert_eq!(trimmed, expected);
            } else {
                prop_assert!(!trimmed.ends_with(' '));
            }
        }
        let _ = is_active_gitignore_line(trimmed);
    }

    #[test]
    fn prop_gitignore_and_globset_never_panic_on_malformed_inputs(
        raw_rules in proptest::collection::vec(any::<u8>(), 0..=1024),
        candidate in "[\\PC/\\\\.]{0,64}",
        is_dir in any::<bool>(),
        case_insensitive in any::<bool>(),
    ) {
        let root = Path::new("/prop_repo");
        let (matcher, _errs) = GitignoreMatcher::from_bytes_lossy(root, &raw_rules);
        let _ = matcher.is_ignored(Path::new(&candidate), is_dir);
        let _ = matcher.is_ignored(&root.join(&candidate), is_dir);
        let _ = compile_glob_matcher(&candidate, case_insensitive);

        let sorted_keys = fuzz_sort_and_gitignore_bytes(&raw_rules);
        for pair in sorted_keys.windows(2) {
            prop_assert!(pair[0] <= pair[1]);
        }
    }

    #[test]
    fn prop_gitignore_negation_and_root_anchoring_semantics(
        stem in "[a-z][a-z0-9_]{1,12}",
        sub in "[a-z][a-z0-9_]{1,8}",
    ) {
        let root = Path::new("/repo");
        let whitelisted = format!("{stem}.gen");
        let anchored = format!("{stem}_anchored.tmp");
        let rules = format!("*.gen\n!{whitelisted}\n/{anchored}\n");
        let (matcher, errs) = GitignoreMatcher::from_text(root, &rules);
        prop_assert_eq!(errs, 0);
        prop_assert!(matcher.is_ignored(&root.join("other_item.gen"), false));
        prop_assert!(!matcher.is_ignored(&root.join(&whitelisted), false));
        prop_assert!(matcher.is_ignored(&root.join(&anchored), false));
        prop_assert!(!matcher.is_ignored(&root.join(&sub).join(&anchored), false));
    }

    #[test]
    fn prop_dockerignore_never_panics_and_honors_root_anchoring_and_reinclude(
        raw_rules in proptest::collection::vec(any::<u8>(), 0..=512),
        dir_name in "[a-z][a-z0-9_]{1,8}",
        stem in "[a-z][a-z0-9_]{1,8}",
    ) {
        let root = Path::new("/docker_ctx");
        if let Some(m) = DockerignoreMatcher::from_bytes_lossy(root, &raw_rules) {
            let _ = m.check_scoped(&root.join(&dir_name), true);
            let _ = m.check_scoped(&root.join(&dir_name).join(&stem), false);
        }

        let rules = format!("*.log\n*\n!{dir_name}/{stem}.py\n");
        let matcher = DockerignoreMatcher::from_text(root, &rules);
        prop_assert!(matcher.is_some());
        if let Some(m) = matcher {
            // Directory leading to re-included file must not be pruned
            prop_assert_eq!(m.check_scoped(&root.join(&dir_name), true), Some(false));
            // Re-included file is explicitly allowed
            prop_assert_eq!(
                m.check_scoped(&root.join(&dir_name).join(format!("{stem}.py")), false),
                Some(false)
            );
            // Non-whitelisted sibling stays ignored
            prop_assert_eq!(
                m.check_scoped(&root.join(&dir_name).join("other.txt"), false),
                Some(true)
            );
        }
    }

    #[test]
    fn prop_npm_package_json_files_never_panics_and_honors_allowlist(
        raw_text in "\\PC{0,256}",
        dir_name in "[a-z][a-z0-9_]{1,8}",
        stem in "[a-z][a-z0-9_]{1,8}",
    ) {
        let root = Path::new("/npm_pkg");
        if let Some(m) = PackageJsonFilesMatcher::from_text(root, &raw_text) {
            let _ = m.check_scoped(&root.join(&dir_name), true);
            let _ = m.check_scoped(&root.join(&dir_name).join(&stem), false);
        }

        let pkg_json = format!(r#"{{"files": ["{dir_name}/{stem}.js"], "main": "index.js"}}"#);
        let matcher = PackageJsonFilesMatcher::from_text(root, &pkg_json);
        prop_assert!(matcher.is_some());
        if let Some(m) = matcher {
            prop_assert_eq!(m.check_scoped(&root.join("package.json"), false), Some(false));
            prop_assert_eq!(m.check_scoped(&root.join("index.js"), false), Some(false));
            prop_assert_eq!(m.check_scoped(&root.join(&dir_name), true), Some(false));
            prop_assert_eq!(
                m.check_scoped(&root.join(&dir_name).join(format!("{stem}.js")), false),
                Some(false)
            );
            prop_assert_eq!(
                m.check_scoped(&root.join(&dir_name).join("excluded.txt"), false),
                Some(true)
            );
        }
    }

    #[test]
    fn prop_gitignore_deep_nesting_escapes_and_nested_negations(
        segments in proptest::collection::vec("[a-z][a-z0-9_]{0,6}", 1..=10),
        stem in "[a-z][a-z0-9_]{1,8}",
    ) {
        let root = Path::new("/deep_repo");
        let deep_rel = segments.join("/");
        let keep_file = format!("{deep_rel}/{stem}.keep");
        let drop_file = format!("{deep_rel}/{stem}.tmp");
        let escaped_hash = format!("\\#{stem}.txt");
        let rules = format!(
            "!{deep_rel}/\n*.tmp\n!{keep_file}\n{escaped_hash}\n",
        );
        let (matcher, errs) = GitignoreMatcher::from_text(root, &rules);
        prop_assert_eq!(errs, 0);

        let keep_path = root.join(&keep_file);
        let drop_path = root.join(&drop_file);
        let hash_path = root.join(format!("#{stem}.txt"));

        prop_assert_eq!(matcher.is_ignored(&keep_path, false), false);
        prop_assert_eq!(matcher.is_ignored(&drop_path, false), true);
        prop_assert_eq!(matcher.is_ignored(&hash_path, false), true);
        // Deterministic across repeated checks
        prop_assert_eq!(
            matcher.is_ignored(&keep_path, false),
            matcher.is_ignored(&keep_path, false)
        );
    }

    #[test]
    fn prop_version_sort_separators_leading_zeros_and_key_consistency(
        a in "[a-z0-9/\\\\._-]{0,36}",
        b in "[a-z0-9/\\\\._-]{0,36}",
        ignore_case in any::<bool>(),
    ) {
        let cmp_ab = compare_natural(&a, &b, ignore_case);
        let key_cmp = natural_sort_key(&a, ignore_case).cmp(&natural_sort_key(&b, ignore_case));
        prop_assert_eq!(cmp_ab, key_cmp);
    }
}
