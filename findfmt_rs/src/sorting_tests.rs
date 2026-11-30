//! Unit tests for `findfmt_rs::sorting` (#582, #590).

use super::*;

#[test]
fn natural_sort_handles_ascii_leading_zeros_unicode_digits_and_sigma() {
    for (lhs, rhs, ignore_case, expected) in [
        ("item2.py", "item10.py", false, Ordering::Less),
        ("item02.py", "item2.py", false, Ordering::Less),
        ("000", "0", false, Ordering::Greater),
        ("1_first", "a_second", false, Ordering::Less),
        (
            "uni_\u{0662}.txt",
            "uni_\u{0661}\u{0660}.txt",
            false,
            Ordering::Less,
        ),
        ("ΟΣ", "Οςa", true, Ordering::Less),
    ] {
        assert_eq!(compare_natural(lhs, rhs, ignore_case), expected);
    }

    assert!(SortChunk::Digit("1".into()) < SortChunk::Text("a".into()));
    assert!(SortChunkU32::Digit("1".into()) < SortChunkU32::Text(vec![97]));
    assert!(SortChunkU32::Text(vec![97]) > SortChunkU32::Digit("1".into()));

    assert_eq!(decimal_digit_value_for_unicode('\u{00A0}', 16), None);
    assert_eq!(decimal_digit_value_for_unicode('\u{11F52}', 14), None);
    assert_eq!(decimal_digit_value_for_unicode('\u{11F52}', 15), Some(2));
}

#[test]
fn natural_sort_handles_surrogate_codepoints_and_osstr_bytes() {
    let cp_raw = vec![u32::from(b'A'), u32::from(b'b'), 0xDCFF, u32::from(b'1')];
    let cp_low = vec![u32::from(b'a'), u32::from(b'b'), 0xDCFF, u32::from(b'1')];
    let cp_ignore_case = natural_sort_key_codepoints(cp_raw.clone(), cp_low, true, 16);
    let cp_exact_case = natural_sort_key_codepoints(cp_raw.clone(), cp_raw, false, 16);
    assert_ne!(cp_ignore_case, cp_exact_case);
    let cp_lone = natural_sort_key_codepoints(vec![0xDC80], vec![0xDC80], false, 16);
    assert_eq!(cp_lone.chunks, vec![SortChunkU32::Text(vec![0xDC80])]);

    #[cfg(unix)]
    {
        use std::os::unix::ffi::OsStrExt;
        let k_ff = natural_sort_key_osstr(OsStr::from_bytes(b"\xff_v2"), false, 16);
        let k_pua = natural_sort_key_osstr(OsStr::new("\u{e000}_v2"), false, 16);
        assert!(k_ff < k_pua);

        let key_ignore_case = natural_sort_key_osstr(OsStr::from_bytes(b"Abc\xff12"), true, 16);
        let key_exact_case = natural_sort_key_osstr(OsStr::from_bytes(b"Abc\xff12"), false, 16);
        assert_ne!(key_ignore_case, key_exact_case);
    }
    #[cfg(windows)]
    {
        use std::ffi::OsString;
        use std::os::windows::ffi::OsStringExt;
        let raw = OsString::from_wide(&[u16::from(b'A'), u16::from(b'b'), 0xD800, u16::from(b'1')]);
        let key_ignore_case = natural_sort_key_osstr(&raw, true, 16);
        let key_exact_case = natural_sort_key_osstr(&raw, false, 16);
        assert_ne!(key_ignore_case, key_exact_case);
    }
}
