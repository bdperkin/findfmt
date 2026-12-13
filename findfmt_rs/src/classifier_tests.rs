//! Unit tests for `findfmt_rs::classifier` and `classifier_helpers` (#583, #590).

use std::collections::BTreeSet;
use std::env;
use std::fs;
use std::time::{SystemTime, UNIX_EPOCH};

use super::*;
use crate::classifier_helpers::{
    identify_tags_without_buffer, infer_stage_outcome, read_regular_header_bounded,
};
use crate::header::MAX_HEADER_BYTES;

#[test]
fn classify_portable_pathext_batch_vanished_and_swapped_stat()
-> Result<(), Box<dyn std::error::Error>> {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = env::temp_dir().join(format!("findfmt_rs_clsp_{}_{nanos}", std::process::id()));
    fs::create_dir_all(&dir)?;

    let plain = dir.join("notes.rs");
    fs::write(&plain, b"fn main() {}\n")?;
    let exe_file = dir.join("tool.exe");
    fs::write(&exe_file, b"MZ\x00\x00")?;

    let reg = TagRegistry::sample_registry();
    let pathext = vec![".EXE".to_owned()];
    let inputs = vec![
        RawClassifyInput {
            path: plain.clone(),
            str_path: plain.to_string_lossy().into_owned(),
            filename: "notes.rs".into(),
            follow_symlinks: false,
            accumulated_size: None,
            pre_stat: None,
            pre_guessed_mime: None,
        },
        RawClassifyInput {
            path: exe_file.clone(),
            str_path: exe_file.to_string_lossy().into_owned(),
            filename: "tool.exe".into(),
            follow_symlinks: false,
            accumulated_size: None,
            pre_stat: Some((
                false,
                true,
                true,
                4,
                Some(RawStat::from_std_metadata(&fs::metadata(&exe_file)?)),
            )),
            pre_guessed_mime: None,
        },
    ];
    let rust_only = FilterCriteria {
        include_tags: BTreeSet::from(["rust".to_owned()]),
        exclude_tags: BTreeSet::new(),
        all_tags: false,
        shebang_filter: None,
    };
    let filtered = classify_batch_nogil(&inputs, Some(&rust_only), &reg, Some(&pathext));
    assert_eq!(filtered.len(), 1);
    let all = classify_batch_nogil(&inputs, None, &reg, Some(&pathext));
    assert_eq!(all.len(), 2);
    assert!(all[1].1.is_executable);

    let mut is_file = true;
    let mut sz = 0;
    let mut raw_st = None;
    assert!(
        read_regular_header_bounded(
            &dir.join("vanished"),
            MAX_HEADER_BYTES,
            false,
            &mut is_file,
            &mut sz,
            &mut raw_st,
        )
        .is_none()
    );

    let stale_file_stat = RawStat {
        mode: 0o100_644,
        size: 999,
        uid: Some(0),
        gid: Some(0),
        ino: Some(42),
        dev: Some(7),
        mtime: Some(1.0),
        ctime: Some(1.0),
    };
    let swapped = classify_one_nogil(
        &RawClassifyInput {
            path: dir.clone(),
            str_path: dir.to_string_lossy().into_owned(),
            filename: "swapped_dir".into(),
            follow_symlinks: false,
            accumulated_size: None,
            pre_stat: Some((false, true, true, 999, Some(stale_file_stat))),
            pre_guessed_mime: None,
        },
        &reg,
        None,
    );
    assert!(swapped.is_dir);
    assert!(!swapped.is_symlink());
    assert!(swapped.symlink_target().is_none());
    assert_eq!(swapped.indicator, Some("/"));

    let _ = fs::remove_dir_all(&dir);
    Ok(())
}

#[test]
fn classify_mimetypes_kind_parsing_and_structural_symlink() {
    assert_eq!(
        ClassifierKind::from_name("identify"),
        Some(ClassifierKind::Identify)
    );
    assert_eq!(
        ClassifierKind::from_name(" MIMETYPES "),
        Some(ClassifierKind::Mimetypes)
    );
    assert_eq!(ClassifierKind::from_name("unknown"), None);
    assert_eq!(ClassifierKind::default(), ClassifierKind::Identify);

    let sym_tags = structural_tags_nogil(false, &SymlinkState::Symlink(None), false, false);
    assert!(sym_tags.contains("symlink"));

    let (compound_tags, _, _) = infer_stage_outcome(
        "application/gzip",
        ".tar.gz",
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    assert!(compound_tags.contains("tar.gz"));
    assert!(compound_tags.contains("gz"));
}

#[test]
fn identify_without_buffer_unreadable_file_and_exe_parity() -> Result<(), Box<dyn std::error::Error>>
{
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = env::temp_dir().join(format!("findfmt_rs_unrd_{}_{nanos}", std::process::id()));
    fs::create_dir_all(&dir)?;
    let plain = dir.join("notes.rs");
    fs::write(&plain, b"fn main() {}\n")?;
    let reg = TagRegistry::sample_registry();

    let non_exe = identify_tags_without_buffer(&plain, "notes.rs", true, true, false, &reg);
    assert!(
        non_exe.contains("rust") && non_exe.contains("file") && non_exe.contains("non-executable")
    );
    let exe = identify_tags_without_buffer(&plain, "notes.rs", true, true, true, &reg);
    assert!(exe.contains("file") && exe.contains("executable"));
    assert!(identify_tags_without_buffer(&plain, "mystery", true, true, false, &reg).is_empty());
    assert!(
        identify_tags_without_buffer(&plain, "notes.rs", false, true, false, &reg).contains("rust")
    );
    assert!(
        identify_tags_without_buffer(
            &dir.join("missing.rs"),
            "missing.rs",
            true,
            true,
            false,
            &reg
        )
        .contains("rust")
    );
    assert!(identify_tags_without_buffer(&dir, "d", true, true, false, &reg).contains("directory"));

    let _ = fs::remove_dir_all(&dir);
    Ok(())
}

#[test]
fn classify_mimetypes_chain_and_pathext_edges() -> Result<(), Box<dyn std::error::Error>> {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = env::temp_dir().join(format!("findfmt_rs_clsm_{}_{nanos}", std::process::id()));
    fs::create_dir_all(&dir)?;

    let py_file = dir.join("mod.py");
    fs::write(&py_file, b"#!/usr/bin/env python3\nx = 1\n")?;
    let no_ext = dir.join("Makefile");
    fs::write(&no_ext, b"all:\n\t@true\n")?;

    let reg = TagRegistry::sample_registry();
    let pathext_py = vec![".PY".to_owned()];
    let pathext_exe = vec![".EXE".to_owned()];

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

    assert!(
        classify_chain_nogil(&py_input, &[], &reg, None)
            .tags
            .contains("python")
    );

    let mime_exec = classify_chain_nogil(
        &py_input,
        &[ClassifierKind::Mimetypes],
        &reg,
        Some(&pathext_py),
    );
    assert!(mime_exec.tags.contains("executable"));
    assert!(mime_exec.tags.contains("mime:text/x-python"));
    assert!(!mime_exec.tags.contains("python"));
    assert!(mime_exec.shebang.is_none());

    let mime_nonexec = classify_chain_nogil(
        &py_input,
        &[ClassifierKind::Mimetypes, ClassifierKind::Identify],
        &reg,
        Some(&pathext_exe),
    );
    assert!(mime_nonexec.tags.contains("non-executable"));
    assert!(!mime_nonexec.tags.contains("python"));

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
        classify_chain_nogil(&no_ext_input, &[ClassifierKind::Mimetypes], &reg, None)
            .mime_type
            .is_none()
    );
    assert!(
        classify_chain_nogil(
            &no_ext_input,
            &[ClassifierKind::Mimetypes, ClassifierKind::Identify],
            &reg,
            None,
        )
        .tags
        .contains("makefile")
    );

    let _ = fs::remove_dir_all(&dir);
    Ok(())
}

#[cfg(unix)]
#[test]
fn classify_unix_shebang_symlink_socket_and_fifo() -> Result<(), Box<dyn std::error::Error>> {
    use std::os::unix::fs::{PermissionsExt, symlink};
    use std::os::unix::net::UnixListener;

    let dir = env::temp_dir().join(format!("findfmt_rs_clsu_{}", std::process::id()));
    let _ = fs::remove_dir_all(&dir);
    fs::create_dir_all(&dir)?;

    let script = dir.join("runner");
    fs::write(&script, b"#!/usr/bin/env -S python3 -u\nprint('ok')\n")?;
    fs::set_permissions(&script, fs::Permissions::from_mode(0o755))?;
    let plain = dir.join("notes.rs");
    fs::write(&plain, b"fn main() {}\n")?;
    let link = dir.join("link_rs");
    symlink(&plain, &link)?;

    let reg = TagRegistry::sample_registry();
    let res_script = classify_one_nogil(
        &RawClassifyInput {
            path: script.clone(),
            str_path: script.to_string_lossy().into_owned(),
            filename: "runner".into(),
            follow_symlinks: false,
            accumulated_size: None,
            pre_stat: None,
            pre_guessed_mime: None,
        },
        &reg,
        None,
    );
    assert!(res_script.tags.contains("python"));
    assert_eq!(res_script.indicator, Some("*"));

    let res_link = classify_one_nogil(
        &RawClassifyInput {
            path: link.clone(),
            str_path: link.to_string_lossy().into_owned(),
            filename: "link_rs".into(),
            follow_symlinks: true,
            accumulated_size: None,
            pre_stat: None,
            pre_guessed_mime: None,
        },
        &reg,
        None,
    );
    assert!(res_link.is_symlink());
    assert!(res_link.symlink_target().is_some());
    assert!(
        identify_tags_without_buffer(&link, "link_rs", true, true, false, &reg).contains("symlink")
    );

    let sock_path = env::temp_dir().join(format!("ff_s_{}.sock", std::process::id()));
    let _ = fs::remove_file(&sock_path);
    let _listener = UnixListener::bind(&sock_path)?;
    assert!(
        identify_tags_without_buffer(&sock_path, "s", true, true, false, &reg).contains("socket")
    );
    let _ = fs::remove_file(&sock_path);

    let fifo_path = dir.join("p.fifo");
    let st = std::process::Command::new("mkfifo")
        .arg(&fifo_path)
        .status()?;
    assert!(st.success());
    let fifo_tags = identify_tags_without_buffer(&fifo_path, "p.py", true, true, false, &reg);
    assert!(fifo_tags.contains("python"));
    assert!(!fifo_tags.contains("file"));

    let _ = fs::remove_dir_all(&dir);
    Ok(())
}
