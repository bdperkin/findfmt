//! Unit tests for `findfmt_rs::patterns` (#581, #582, #590).

use std::collections::BTreeSet;

use super::*;

#[test]
fn alternations_unicode_question_colon_dir_and_surrogate_lossless_matching() {
    assert_eq!(
        split_pattern_alternations("  *.py | | [a|b].txt | *.rs | "),
        vec!["*.py", "[a|b].txt", "*.rs"]
    );
    let matcher = PatternMatcher::try_new_for_unicode(
        &[
            "*.py|docs/*.rst".into(),
            "src/**/*.ts".into(),
            "[!a-z].dat".into(),
            "?.txt".into(),
            "/C:/report.md".into(),
        ],
        &["test_*.py".into(), "build/".into(), "\u{fffd}.txt".into()],
        false,
        false,
        16,
    )
    .unwrap_or_default();
    assert!(matcher.matches_file(Path::new("main.py"), None, false));
    assert!(!matcher.matches_file(Path::new("test_main.py"), None, false));
    assert!(matcher.matches_file(Path::new("é.txt"), None, false));
    assert!(matcher.matches_file(Path::new("🚀.txt"), None, false));
    assert!(!matcher.matches_file(Path::new("ab.txt"), None, false));
    assert!(!matcher.matches_classified_item(Path::new("build"), true, false));
    #[cfg(unix)]
    {
        use std::ffi::OsStr;
        use std::os::unix::ffi::OsStrExt;
        assert!(matcher.matches_file(Path::new("C:/report.md"), None, false));
        let raw_ff = Path::new(OsStr::from_bytes(b"\xff.txt"));
        assert!(matcher.matches_file(raw_ff, None, false));
        assert!(!matcher.should_exclude(raw_ff, false, None));
        assert!(matcher.should_exclude(Path::new("\u{fffd}.txt"), false, None));
    }
    assert!(matcher.should_exclude(Path::new("build"), true, None));
    assert!(!matcher.should_exclude(Path::new("build"), false, None));
}

#[test]
fn default_matcher_and_tag_prefilter_cover_all_tags_and_empty_criteria() {
    let def = PatternMatcher::default();
    assert!(def.matches_dir(Path::new("sub"), None));
    assert!(def.matches_classified_item(Path::new("sub"), true, false));

    let reg = TagRegistry::sample_registry();
    let empty = FilterCriteria::default();
    assert!(!can_skip_entry_by_tags(
        "app.py", false, false, &empty, &reg, None
    ));

    let all_crit = FilterCriteria {
        include_tags: BTreeSet::from(["python".to_owned(), "rust".to_owned()]),
        exclude_tags: BTreeSet::new(),
        all_tags: true,
        shebang_filter: None,
    };
    assert!(can_skip_entry_by_tags(
        "app.py",
        false,
        false,
        &all_crit,
        &reg,
        Some("text/x-python"),
    ));
    assert!(!can_skip_entry_by_tags(
        "runner.rs",
        false,
        false,
        &all_crit,
        &reg,
        None,
    ));

    let interp_crit = FilterCriteria {
        include_tags: BTreeSet::from(["python".to_owned()]),
        exclude_tags: BTreeSet::new(),
        all_tags: false,
        shebang_filter: None,
    };
    assert!(!can_skip_entry_by_tags(
        "myscript",
        false,
        false,
        &interp_crit,
        &reg,
        None,
    ));
    let non_interp_crit = FilterCriteria {
        include_tags: BTreeSet::from(["rust".to_owned()]),
        exclude_tags: BTreeSet::new(),
        all_tags: false,
        shebang_filter: None,
    };
    assert!(can_skip_entry_by_tags(
        "myscript",
        false,
        false,
        &non_interp_crit,
        &reg,
        None,
    ));
    assert_eq!(tag_prefilter_requirements(&empty, &reg), (false, false));
    assert_eq!(
        tag_prefilter_requirements(&interp_crit, &reg),
        (false, false)
    );
    assert_eq!(
        tag_prefilter_requirements(&non_interp_crit, &reg),
        (true, true)
    );
    let interp_with_excl = FilterCriteria {
        include_tags: BTreeSet::from(["python".to_owned()]),
        exclude_tags: BTreeSet::from(["rust".to_owned()]),
        all_tags: false,
        shebang_filter: None,
    };
    assert_eq!(
        tag_prefilter_requirements(&interp_with_excl, &reg),
        (true, false)
    );
    let mime_crit = FilterCriteria {
        include_tags: BTreeSet::from(["mime:text/x-python".to_owned()]),
        exclude_tags: BTreeSet::new(),
        all_tags: false,
        shebang_filter: None,
    };
    assert!(!can_skip_entry_by_tags(
        "app.py",
        false,
        false,
        &mime_crit,
        &reg,
        Some("text/x-python"),
    ));
    assert!(can_skip_entry_by_tags(
        "notes.bin",
        false,
        false,
        &mime_crit,
        &reg,
        Some("application/octet-stream"),
    ));
}

#[test]
fn walker_discovers_non_executable_shebang_scripts_with_tag_and_prune()
-> Result<(), Box<dyn std::error::Error>> {
    use std::fs;

    use crate::walker::NativeWalker;
    use crate::walker_types::{GlobalIgnoreResolution, RootTarget, WalkConfig, WalkEvent};

    let guard = crate::walker_prune::tests::TestDirGuard::new("findfmt_rs_900");
    let root = &guard.path;
    let script_dir = root.join("scripts");
    let plain_dir = root.join("plain");
    fs::create_dir_all(&script_dir)?;
    fs::create_dir_all(&plain_dir)?;
    let script = script_dir.join("myscript");
    fs::write(&script, b"#!/usr/bin/env python3\nprint('hi')\n")?;
    fs::write(plain_dir.join("notes"), b"just text\n")?;
    #[cfg(unix)]
    {
        use std::os::unix::fs::PermissionsExt;
        fs::set_permissions(&script, fs::Permissions::from_mode(0o644))?;
    }

    let reg = Box::leak(Box::new(TagRegistry::sample_registry()));
    let make_cfg = |dirs_only: bool, prune_empty: bool, shebang: Option<&str>| -> WalkConfig {
        let mut cfg = crate::walker::tests::base_walk_cfg();
        cfg.scope.include_hidden = true;
        cfg.scope.dirs_only = dirs_only;
        cfg.bounds.prune_empty = prune_empty;
        cfg.filter = FilterCriteria {
            include_tags: BTreeSet::from(["python".to_owned()]),
            exclude_tags: BTreeSet::new(),
            all_tags: false,
            shebang_filter: shebang.map(str::to_owned),
        };
        cfg
    };

    let collect_paths = |cfg: WalkConfig| -> Vec<String> {
        let mut walker = NativeWalker::new(
            cfg,
            reg,
            vec![RootTarget {
                resolved_root: Some(root.clone()),
                prefix: None,
                global_gitignore: GlobalIgnoreResolution::ResolvedNone,
                initial_error: None,
            }],
        );
        let mut out = Vec::new();
        loop {
            let batch = walker.next_batch(16);
            if batch.is_empty() {
                break;
            }
            for ev in batch {
                if let WalkEvent::Item(item) = ev {
                    let rel = item.path.strip_prefix(root).unwrap_or(&item.path);
                    out.push(rel.to_string_lossy().replace('\\', "/"));
                }
            }
        }
        out
    };

    assert_eq!(
        collect_paths(make_cfg(false, false, None)),
        vec!["scripts/myscript"]
    );
    assert_eq!(
        collect_paths(make_cfg(false, false, Some("python3"))),
        vec!["scripts/myscript"]
    );
    assert_eq!(collect_paths(make_cfg(true, true, None)), vec!["scripts"]);
    Ok(())
}
