//! Unit tests for `mime_guess` static extension lookup and `ClassifierKind::MimeGuess` (#810).

use std::env;
use std::fs;
use std::time::{SystemTime, UNIX_EPOCH};

use super::{guess_static_mime_type, trailing_extension};
use crate::classifier::{
    ClassifierKind, RawClassifyInput, chain_uses_python_mimetypes, classify_chain_nogil,
};
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

#[test]
fn trailing_extension_and_static_mime_lookup() {
    assert_eq!(trailing_extension("src/lib.rs"), Some("rs"));
    assert_eq!(trailing_extension(".eslintrc.json"), Some("json"));
    assert_eq!(trailing_extension(".gitignore"), None);
    assert_eq!(trailing_extension("..hidden"), None);
    assert_eq!(trailing_extension("trailing."), None);
    assert_eq!(trailing_extension(""), None);

    assert_eq!(guess_static_mime_type("PHOTO.PNG"), Some("image/png"));
    assert_eq!(guess_static_mime_type("src/main.rs"), Some("text/x-rust"));
    assert_eq!(guess_static_mime_type("Makefile"), None);

    // Multi-hop suffix map and suffix map without compression encoding.
    let mut reg_multi = TagRegistry::sample_registry();
    reg_multi
        .mime_suffix_map
        .insert(".hop1".into(), ".hop2".into());
    reg_multi
        .mime_suffix_map
        .insert(".hop2".into(), ".py".into());
    assert_eq!(
        reg_multi.guess_mime_type("chained.hop1"),
        Some("text/x-python".into())
    );
}

#[test]
fn mime_guess_kind_parsing_and_python_mimetypes_gate() {
    assert_eq!(
        ClassifierKind::from_name("mime_guess"),
        Some(ClassifierKind::MimeGuess)
    );
    assert_eq!(
        ClassifierKind::from_name(" MIME-GUESS "),
        Some(ClassifierKind::MimeGuess)
    );
    assert!(chain_uses_python_mimetypes(&[]));
    assert!(chain_uses_python_mimetypes(&[ClassifierKind::Identify]));
    assert!(chain_uses_python_mimetypes(&[
        ClassifierKind::MimeGuess,
        ClassifierKind::Mimetypes,
    ]));
    assert!(!chain_uses_python_mimetypes(&[ClassifierKind::MimeGuess]));
}

#[test]
fn classify_chain_mime_guess_hit_miss_and_fallthrough() -> Result<(), Box<dyn std::error::Error>> {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = env::temp_dir().join(format!("findfmt_rs_mg_{}_{nanos}", std::process::id()));
    fs::create_dir_all(&dir)?;

    let py_file = dir.join("mod.py");
    fs::write(&py_file, b"#!/usr/bin/env python3\nx = 1\n")?;
    let no_ext = dir.join("Makefile");
    fs::write(&no_ext, b"all:\n\t@true\n")?;
    let reg = TagRegistry::sample_registry();

    let py_input = RawClassifyInput {
        path: py_file.clone(),
        str_path: py_file.to_string_lossy().into_owned(),
        filename: "mod.py".into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            true,
            true,
            28,
            Some(RawStat::from_std_metadata(&fs::metadata(&py_file)?)),
        )),
        pre_guessed_mime: None,
    };
    let hit = classify_chain_nogil(&py_input, &[ClassifierKind::MimeGuess], &reg, None);
    assert_eq!(hit.mime_type.as_deref(), Some("text/plain"));
    assert!(hit.tags.contains("mime:text/plain"));
    assert!(hit.tags.contains("text"));
    assert!(hit.shebang.is_none());

    let no_ext_input = RawClassifyInput {
        path: no_ext.clone(),
        str_path: no_ext.to_string_lossy().into_owned(),
        filename: "Makefile".into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            true,
            true,
            12,
            Some(RawStat::from_std_metadata(&fs::metadata(&no_ext)?)),
        )),
        pre_guessed_mime: None,
    };
    assert!(
        classify_chain_nogil(&no_ext_input, &[ClassifierKind::MimeGuess], &reg, None)
            .mime_type
            .is_none()
    );
    assert!(
        classify_chain_nogil(
            &no_ext_input,
            &[ClassifierKind::MimeGuess, ClassifierKind::Identify],
            &reg,
            None,
        )
        .tags
        .contains("makefile")
    );

    #[cfg(windows)]
    {
        assert!(!super::should_delegate_colon_to_python(r"C:\dir\file.py"));
        assert!(super::should_delegate_colon_to_python(r"C:\dir\a:b.py"));
    }
    let _ = fs::remove_dir_all(&dir);
    Ok(())
}
