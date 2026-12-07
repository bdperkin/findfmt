//! Unit tests for `tree_magic` `FreeDesktop` MIME hierarchy classification (#813).

use std::env;
use std::fs;
use std::ops::Deref;
use std::path::{Path, PathBuf};
use std::time::{SystemTime, UNIX_EPOCH};

use super::{
    TREE_MAGIC_HEADER_BYTES, TreeMagicStatus, classify_tree_magic_buffer, is_tree_magic_compiled,
    tree_magic_stage_outcome, tree_magic_status,
};
use crate::classifier::{
    ClassifierKind, RawClassifyInput, SymlinkState, chain_uses_python_mimetypes,
    classify_chain_nogil,
};
use crate::metadata::RawStat;
use crate::tags::TagRegistry;

const SVG_DOC: &[u8] = concat!(
    "<?xml version=\"1.0\"?>\n",
    "<!DOCTYPE svg PUBLIC \"-//W3C//DTD SVG 1.1//EN\" ",
    "\"http://www.w3.org/Graphics/SVG/1.1/DTD/svg11.dtd\">\n",
    "<svg xmlns=\"http://www.w3.org/2000/svg\"></svg>\n",
)
.as_bytes();

struct TempDirGuard(PathBuf);

impl Deref for TempDirGuard {
    type Target = Path;

    fn deref(&self) -> &Self::Target {
        &self.0
    }
}

impl Drop for TempDirGuard {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

fn temp_test_dir(tag: &str) -> Result<TempDirGuard, Box<dyn std::error::Error>> {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_or(0, |d| d.as_nanos());
    let dir = env::temp_dir().join(format!(
        "findfmt_rs_tm_{tag}_{}_{nanos}",
        std::process::id()
    ));
    fs::create_dir_all(&dir)?;
    Ok(TempDirGuard(dir))
}

#[test]
fn status_variants_and_classifier_aliases() {
    assert_eq!(TREE_MAGIC_HEADER_BYTES, 8192);
    let active = TreeMagicStatus::Active(PathBuf::from("/usr/share/mime/magic"));
    assert_eq!(
        active.as_code_and_path(),
        ("active", Some("/usr/share/mime/magic".to_owned()))
    );
    assert_eq!(
        TreeMagicStatus::MissingHostDb.as_code_and_path(),
        ("missing_db", None)
    );
    assert_eq!(
        TreeMagicStatus::NotCompiled.as_code_and_path(),
        ("not_compiled", None)
    );

    for alias in [
        "tree_magic",
        "tree-magic",
        "TREE_MAGIC_MINI",
        " tree-magic-mini ",
    ] {
        assert_eq!(
            ClassifierKind::from_name(alias),
            Some(ClassifierKind::TreeMagic)
        );
    }
}

#[test]
fn stage_outcome_text_lineage_and_binary_tags() {
    let (svg_tags, svg_sb, svg_mime) = tree_magic_stage_outcome(
        "image/svg+xml",
        &[
            "application/xml".to_owned(),
            "text/plain".to_owned(),
            String::new(),
        ],
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    let expected_svg = [
        "text",
        "image",
        "application",
        "mime:image/svg+xml",
        "mime:application/xml",
        "mime:text/plain",
    ];
    assert!(expected_svg.iter().all(|t| svg_tags.contains(*t)));
    assert!(!svg_tags.contains("binary"));
    assert!(svg_sb.is_none());
    assert_eq!(svg_mime.as_deref(), Some("image/svg+xml"));

    let (png_tags, _, _) = tree_magic_stage_outcome(
        "image/png",
        &[],
        true,
        &SymlinkState::NotSymlink,
        false,
        false,
    );
    assert!(png_tags.contains("binary"));
    assert!(!png_tags.contains("text"));
    assert!(png_tags.contains("mime:image/png"));
}

#[cfg(not(feature = "classifier-tree-magic"))]
#[test]
fn disabled_feature_stub_and_chain_fallback() -> Result<(), Box<dyn std::error::Error>> {
    assert!(!is_tree_magic_compiled());
    assert_eq!(tree_magic_status(), TreeMagicStatus::NotCompiled);
    assert_eq!(classify_tree_magic_buffer(SVG_DOC), None);
    assert!(chain_uses_python_mimetypes(&[ClassifierKind::TreeMagic]));

    let dir = temp_test_dir("stub")?;
    let py_file = dir.join("app.py");
    let py_bytes = b"print('hi')\n";
    fs::write(&py_file, py_bytes)?;
    let input = RawClassifyInput {
        path: py_file.clone(),
        str_path: py_file.to_string_lossy().into_owned(),
        filename: "app.py".into(),
        follow_symlinks: false,
        accumulated_size: None,
        pre_stat: Some((
            false,
            true,
            true,
            u64::try_from(py_bytes.len()).unwrap_or(0),
            Some(RawStat::from_std_metadata(&fs::metadata(&py_file)?)),
        )),
        pre_guessed_mime: Some(Some("text/x-python".into())),
    };
    let reg = TagRegistry::sample_registry();

    let sole = classify_chain_nogil(&input, &[ClassifierKind::TreeMagic], &reg, None);
    assert!(sole.tags.contains("python"));
    assert_eq!(sole.mime_type.as_deref(), Some("text/x-python"));

    let chained = classify_chain_nogil(
        &input,
        &[ClassifierKind::TreeMagic, ClassifierKind::MimeGuess],
        &reg,
        None,
    );
    assert_eq!(chained.mime_type.as_deref(), Some("text/plain"));
    Ok(())
}

#[cfg(feature = "classifier-tree-magic")]
mod feature_enabled_tests {
    use std::env;
    use std::ffi::OsStr;
    use std::fs;
    use std::path::{Path, PathBuf};
    use std::process::Command;

    use super::{
        ClassifierKind, RawClassifyInput, RawStat, SVG_DOC, TagRegistry, TreeMagicStatus,
        chain_uses_python_mimetypes, classify_chain_nogil, classify_tree_magic_buffer,
        is_tree_magic_compiled, temp_test_dir, tree_magic_status,
    };
    use crate::tree_magic::imp::{
        classify_with_db, load_hierarchy_from_dirs, parse_magic_rule_count, parse_two_column_lines,
        resolve_mime_dirs_from_vars,
    };

    const XHTML_DOC: &[u8] = concat!(
        "<?xml version=\"1.0\"?>\n",
        "<!DOCTYPE html PUBLIC \"-//W3C//DTD XHTML 1.0 Strict//EN\" ",
        "\"http://www.w3.org/TR/xhtml1/DTD/xhtml1-strict.dtd\">\n",
        "<html xmlns=\"http://www.w3.org/1999/xhtml\"></html>\n",
    )
    .as_bytes();
    const XML_DOC: &[u8] = b"<?xml version=\"1.0\"?>\n<catalog><book id=\"1\"/></catalog>\n";
    const PNG_DOC: &[u8] = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR";

    fn append_magic_rule(
        buf: &mut Vec<u8>,
        indent: u8,
        offset: u16,
        value: &[u8],
        range: Option<u16>,
    ) {
        if indent > 0 {
            buf.extend_from_slice(indent.to_string().as_bytes());
        }
        buf.push(b'>');
        buf.extend_from_slice(offset.to_string().as_bytes());
        buf.push(b'=');
        let len = u16::try_from(value.len()).unwrap_or(0);
        buf.extend_from_slice(&len.to_be_bytes());
        buf.extend_from_slice(value);
        if let Some(r) = range {
            buf.push(b'+');
            buf.extend_from_slice(r.to_string().as_bytes());
        }
        buf.push(b'\n');
    }

    fn write_synthetic_mime_db(dir: &Path) -> Result<(), Box<dyn std::error::Error>> {
        let mut magic = b"MIME-Magic\0\n".to_vec();
        magic.extend_from_slice(b"[80:image/svg+xml]\n");
        append_magic_rule(&mut magic, 0, 0, b"<!DOCTYPE svg", Some(256));
        magic.extend_from_slice(b"[60:application/xhtml+xml]\n");
        append_magic_rule(&mut magic, 0, 0, b"//W3C//DTD XHTML ", Some(256));
        magic.extend_from_slice(b"[40:application/xml]\n");
        append_magic_rule(&mut magic, 0, 0, b"<?xml", None);
        magic.extend_from_slice(b"[50:image/png]\n");
        append_magic_rule(&mut magic, 0, 0, b"\x89PNG\r\n\x1a\n", None);
        fs::write(dir.join("magic"), magic)?;

        fs::write(
            dir.join("aliases"),
            "text/xml application/xml\napplication/x-svg image/svg+xml\n",
        )?;
        fs::write(
            dir.join("subclasses"),
            "application/xml text/plain\n\
             image/svg+xml application/xml\n\
             image/svg+xml application/xml\n\
             application/xhtml+xml text/xml\n\
             image/png application/octet-stream\n\
             text/plain all/all\n",
        )?;
        Ok(())
    }

    fn make_raw_input(
        path: &Path,
        filename: &str,
        payload_len: usize,
    ) -> Result<RawClassifyInput, Box<dyn std::error::Error>> {
        Ok(RawClassifyInput {
            path: path.to_path_buf(),
            str_path: path.to_string_lossy().into_owned(),
            filename: filename.into(),
            follow_symlinks: false,
            accumulated_size: None,
            pre_stat: Some((
                false,
                true,
                true,
                u64::try_from(payload_len).unwrap_or(0),
                Some(RawStat::from_std_metadata(&fs::metadata(path)?)),
            )),
            pre_guessed_mime: None,
        })
    }

    #[test]
    fn search_dir_resolution_and_magic_parsers() -> Result<(), Box<dyn std::error::Error>> {
        assert!(is_tree_magic_compiled());
        append_magic_rule(&mut Vec::new(), 1, 0, b"x", None);

        let explicit =
            resolve_mime_dirs_from_vars(Some(OsStr::new("/custom/mime")), None, None, None);
        assert_eq!(explicit, vec![PathBuf::from("/custom/mime")]);

        let joined = env::join_paths(["/opt/a", "/opt/b"])?;
        let xdg = resolve_mime_dirs_from_vars(
            None,
            Some(joined.as_os_str()),
            Some(OsStr::new("/home/u/.data")),
            None,
        );
        assert!(xdg.contains(&PathBuf::from("/opt/a/mime")));
        assert!(xdg.contains(&PathBuf::from("/home/u/.data/mime")));

        let fallback = resolve_mime_dirs_from_vars(
            None,
            Some(OsStr::new("")),
            Some(OsStr::new("")),
            Some(OsStr::new("/home/u")),
        );
        assert!(fallback.contains(&PathBuf::from("/home/u/.local/share/mime")));
        assert_ne!(
            resolve_mime_dirs_from_vars(None, None, None, None),
            Vec::<PathBuf>::new()
        );
        Ok(())
    }

    #[test]
    fn magic_binary_and_column_parsers() {
        let invalid_cases: &[&[u8]] = &[
            b"not magic",
            b"MIME-Magic\0\nbad_header\n",
            b"MIME-Magic\0\n[:image/png]\n>0=\x00\x01a\n",
            b"MIME-Magic\0\n[50:]\n>0=\x00\x01a\n",
            b"MIME-Magic\0\n[50:image/png]\n>0=\x00\x00\n",
            b"MIME-Magic\0\n[50:image/png]\n>0=\x00\x03a\n",
        ];
        for &sample in invalid_cases {
            assert_eq!(parse_magic_rule_count(sample), None);
        }
        assert_eq!(parse_magic_rule_count(b"MIME-Magic\0\n"), Some(0));
        assert_eq!(
            parse_magic_rule_count(b"MIME-Magic\0\n[50:image/png]\n1>4=\x00\x02ab&\xff\x0f~2+16\n"),
            Some(1)
        );
        assert_eq!(parse_two_column_lines("   \n"), None);
        assert_eq!(parse_two_column_lines("only_one_token\n"), None);
    }

    #[test]
    fn hierarchy_loader_cycles_and_rejection_cases() -> Result<(), Box<dyn std::error::Error>> {
        let dir = temp_test_dir("edges")?;
        let empty_overlay = dir.join("empty_overlay");
        let header_only_overlay = dir.join("header_only_overlay");
        let primary = dir.join("d1");
        let secondary = dir.join("d2");
        let bad_magic = dir.join("bad_magic");
        let bad_alias = dir.join("bad_alias");
        let bad_sub = dir.join("bad_sub");
        for sub in [
            &empty_overlay,
            &header_only_overlay,
            &primary,
            &secondary,
            &bad_magic,
            &bad_alias,
            &bad_sub,
        ] {
            fs::create_dir_all(sub)?;
        }
        assert!(load_hierarchy_from_dirs(std::slice::from_ref(&primary)).is_none());
        fs::write(header_only_overlay.join("magic"), b"MIME-Magic\0\n")?;
        assert!(load_hierarchy_from_dirs(std::slice::from_ref(&header_only_overlay)).is_none());

        write_synthetic_mime_db(&primary)?;
        write_synthetic_mime_db(&secondary)?;
        fs::write(secondary.join("subclasses"), "text/plain application/xml\n")?;
        let db = load_hierarchy_from_dirs(&[
            empty_overlay,
            header_only_overlay,
            primary.clone(),
            secondary,
        ])
        .ok_or("expected valid hierarchy")?;
        assert_eq!(db.first_magic_path, primary.join("magic"));
        assert_eq!(
            db.ancestors_of("application/x-svg"),
            vec!["application/xml".to_owned(), "text/plain".to_owned()]
        );
        assert_eq!(
            db.ancestors_of("text/x-python"),
            vec!["text/plain".to_owned(), "application/xml".to_owned()]
        );

        assert_eq!(classify_with_db(b"", &db, |_| "image/png"), None);
        assert_eq!(classify_with_db(b"abc", &db, |_| "text/plain"), None);
        assert_eq!(
            classify_with_db(b"<x/>", &db, |_| "text/xml"),
            Some(("application/xml".to_owned(), vec!["text/plain".to_owned()]))
        );

        fs::write(bad_magic.join("magic"), b"corrupt")?;
        assert!(load_hierarchy_from_dirs(&[bad_magic]).is_none());

        write_synthetic_mime_db(&bad_alias)?;
        fs::write(bad_alias.join("aliases"), "broken_line\n")?;
        assert!(load_hierarchy_from_dirs(&[bad_alias]).is_none());

        write_synthetic_mime_db(&bad_sub)?;
        fs::write(bad_sub.join("subclasses"), "broken_sub\n")?;
        assert!(load_hierarchy_from_dirs(&[bad_sub]).is_none());
        Ok(())
    }

    fn verify_missing_child() {
        assert_eq!(tree_magic_status(), TreeMagicStatus::MissingHostDb);
        assert_eq!(tree_magic_status(), TreeMagicStatus::MissingHostDb);
        assert_eq!(classify_tree_magic_buffer(SVG_DOC), None);
        assert!(chain_uses_python_mimetypes(&[ClassifierKind::TreeMagic]));
    }

    type SampleCase<'a> = (&'a [u8], Option<(&'a str, &'a [&'a str])>);

    fn verify_synthetic_child() -> Result<(), Box<dyn std::error::Error>> {
        let expected_magic = PathBuf::from(env::var("TREE_MAGIC_DIR")?).join("magic");
        assert_eq!(tree_magic_status(), TreeMagicStatus::Active(expected_magic));
        assert!(!chain_uses_python_mimetypes(&[ClassifierKind::TreeMagic]));

        let cases: &[SampleCase<'_>] = &[
            (
                SVG_DOC,
                Some(("image/svg+xml", &["application/xml", "text/plain"])),
            ),
            (
                XHTML_DOC,
                Some(("application/xhtml+xml", &["application/xml", "text/plain"])),
            ),
            (XML_DOC, Some(("application/xml", &["text/plain"]))),
            (PNG_DOC, Some(("image/png", &[]))),
            (b"plain ascii notes\n", None),
        ];
        for &(sample, expected) in cases {
            let expected_owned = expected.map(|(m, ancs)| {
                (
                    m.to_owned(),
                    ancs.iter().map(|s| (*s).to_owned()).collect::<Vec<_>>(),
                )
            });
            assert_eq!(classify_tree_magic_buffer(sample), expected_owned);
        }

        let work = temp_test_dir("child_walk")?;
        let svg_path = work.join("diagram.unknown");
        fs::write(&svg_path, SVG_DOC)?;
        let svg_in = make_raw_input(&svg_path, "diagram.unknown", SVG_DOC.len())?;
        let reg = TagRegistry::sample_registry();
        let res = classify_chain_nogil(&svg_in, &[ClassifierKind::TreeMagic], &reg, None);
        assert_eq!(res.mime_type.as_deref(), Some("image/svg+xml"));
        assert!(res.tags.contains("mime:application/xml"));

        let plain_path = work.join("notes.py");
        fs::write(&plain_path, b"x = 1\n")?;
        let plain_in = make_raw_input(&plain_path, "notes.py", 6)?;
        let fallthrough = classify_chain_nogil(
            &plain_in,
            &[ClassifierKind::TreeMagic, ClassifierKind::Identify],
            &reg,
            None,
        );
        assert!(fallthrough.tags.contains("python"));
        Ok(())
    }

    #[test]
    fn runtime_tree_magic_missing_and_synthetic_db_subprocesses()
    -> Result<(), Box<dyn std::error::Error>> {
        match env::var("FINDFMT_TM_CHILD_MODE").as_deref() {
            Ok("missing") => {
                verify_missing_child();
                return Ok(());
            }
            Ok("synthetic") => return verify_synthetic_child(),
            _ => {}
        }

        let dir = temp_test_dir("subproc")?;
        let empty_db = dir.join("empty");
        let synth_db = dir.join("synth");
        fs::create_dir_all(&empty_db)?;
        fs::create_dir_all(&synth_db)?;
        write_synthetic_mime_db(&synth_db)?;

        let exe = env::current_exe()?;
        let test_name = concat!(
            "tree_magic::tests::feature_enabled_tests::",
            "runtime_tree_magic_missing_and_synthetic_db_subprocesses",
        );

        for (mode, tm_dir) in [("missing", &empty_db), ("synthetic", &synth_db)] {
            let out = Command::new(&exe)
                .args(["--exact", test_name, "--nocapture"])
                .env("FINDFMT_TM_CHILD_MODE", mode)
                .env("TREE_MAGIC_DIR", tm_dir)
                .output()?;
            assert!(
                out.status.success(),
                "child mode {mode} failed: {}",
                String::from_utf8_lossy(&out.stderr),
            );
        }
        Ok(())
    }
}
