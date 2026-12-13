//! Multi-source preset and explicit ignore-file tests for `findfmt_rs::ignore_stack` (#843).

use std::fs;

use super::*;
use crate::ignore_sources::resolve_active_sources;

#[test]
fn native_ignore_source_name_parsing_and_deduplication() {
    for (raw, expected) in [
        (" GITIGNORE ", Some(NativeIgnoreSource::Gitignore)),
        ("docker", Some(NativeIgnoreSource::Docker)),
        ("eslint", Some(NativeIgnoreSource::Eslint)),
        ("prettier", Some(NativeIgnoreSource::Prettier)),
        ("npm", Some(NativeIgnoreSource::Npm)),
        ("stylelint", Some(NativeIgnoreSource::Stylelint)),
        ("helm", Some(NativeIgnoreSource::Helm)),
        ("terraform", Some(NativeIgnoreSource::Terraform)),
        ("cf", Some(NativeIgnoreSource::Cf)),
        ("custom_py", None),
    ] {
        assert_eq!(NativeIgnoreSource::from_name(raw), expected);
    }

    let deduped = resolve_active_sources(
        true,
        &[
            NativeIgnoreSource::Gitignore,
            NativeIgnoreSource::Docker,
            NativeIgnoreSource::Docker,
            NativeIgnoreSource::Npm,
        ],
    );
    assert_eq!(
        deduped,
        vec![
            NativeIgnoreSource::Gitignore,
            NativeIgnoreSource::Docker,
            NativeIgnoreSource::Npm,
        ]
    );
    assert_eq!(
        resolve_active_sources(false, &[NativeIgnoreSource::Docker]),
        vec![NativeIgnoreSource::Docker]
    );
}

#[test]
fn multi_source_presets_per_source_negation_and_explicit_ignore_files()
-> Result<(), Box<dyn std::error::Error>> {
    let tmp = std::env::temp_dir().join(format!("findfmt_rs_ign_multi_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let repo = tmp.join("repo");
    let sub = repo.join("sub");
    fs::create_dir_all(repo.join(".git"))?;
    fs::create_dir_all(&sub)?;

    fs::write(repo.join(".gitignore"), "*.log\n")?;
    fs::write(repo.join(".dockerignore"), "build/\n!build/keep.txt\n")?;
    fs::write(repo.join(".eslintignore"), "!keep.log\n*.lint\n")?;
    fs::write(repo.join(".prettierignore"), "*.fmt\n")?;
    fs::write(repo.join(".stylelintignore"), "*.css.map\n")?;
    fs::write(repo.join(".helmignore"), "*.tgz\n")?;
    fs::write(repo.join(".terraformignore"), "*.tfstate\n")?;
    fs::write(repo.join(".cfignore"), "*.cf_tmp\n")?;
    fs::write(repo.join(".npmignore"), "*.spec.ts\n")?;
    fs::write(sub.join(".npmignore"), "!keep.spec.ts\n")?;
    fs::write(sub.join(".eslintignore"), "*.sub_lint\n")?;
    let extra = tmp.join("extra.ignore");
    fs::write(&extra, "*.extra\n")?;

    let all_sources = [
        NativeIgnoreSource::Gitignore,
        NativeIgnoreSource::Docker,
        NativeIgnoreSource::Eslint,
        NativeIgnoreSource::Prettier,
        NativeIgnoreSource::Npm,
        NativeIgnoreSource::Stylelint,
        NativeIgnoreSource::Helm,
        NativeIgnoreSource::Terraform,
        NativeIgnoreSource::Cf,
    ];
    let root_specs = resolve_root_specs(
        &repo,
        &all_sources,
        None,
        &[extra, tmp.join("missing.ignore")],
        None,
        &GlobalIgnoreResolution::ResolvedNone,
    );
    let sub_specs = load_child_specs(&sub, &root_specs, &all_sources);

    // .eslintignore negation (!keep.log) must NOT override .gitignore (*.log)
    for ignored_path in [
        repo.join("keep.log"),
        repo.join("a.lint"),
        repo.join("a.fmt"),
        repo.join("a.css.map"),
        repo.join("chart.tgz"),
        repo.join("terraform.tfstate"),
        repo.join("staging.cf_tmp"),
        repo.join("a.extra"),
        sub.join("drop.spec.ts"),
        repo.join("build/drop.txt"),
    ] {
        assert!(is_path_ignored(&ignored_path, false, &sub_specs));
    }
    for kept_path in [
        sub.join("a.sub_lint"),
        sub.join("keep.spec.ts"),
        repo.join("build/keep.txt"),
    ] {
        assert!(!is_path_ignored(&kept_path, false, &sub_specs));
    }
    assert!(!is_path_ignored(&repo.join("build"), true, &sub_specs));

    let root_only = resolve_root_specs(
        &sub,
        &[NativeIgnoreSource::Eslint],
        None,
        &[],
        None,
        &GlobalIgnoreResolution::ResolvedNone,
    );
    assert!(is_path_ignored(&sub.join("a.sub_lint"), false, &root_only));
    assert!(!is_path_ignored(&sub.join("a.lint"), false, &root_only));

    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}

#[test]
fn git_config_edge_cases_and_case_insensitive_entry_lookup()
-> Result<(), Box<dyn std::error::Error>> {
    use std::ffi::{OsStr, OsString};

    use crate::ignore_git_config::{
        collect_git_config_files, is_str_truthy, load_git_exclude_spec,
        parse_ini_excludes_and_includes,
    };

    let tmp = std::env::temp_dir().join(format!("findfmt_rs_cfg_edges_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let repo = tmp.join("repo");
    let plain_dir = tmp.join("plain");
    fs::create_dir_all(repo.join(".git").join("info"))?;
    fs::create_dir_all(&plain_dir)?;
    fs::write(repo.join(".git").join("info").join("exclude"), "*.ex\n")?;
    fs::write(repo.join(".gitignore"), "*.ign\n")?;

    assert!(load_git_exclude_spec(&plain_dir).is_none());
    assert!(is_str_truthy("1"));
    assert!(is_str_truthy("2"));
    assert!(!is_str_truthy("0"));
    assert!(!is_str_truthy("false"));

    // Empty GIT_CONFIG_SYSTEM="" must NOT fall back to /etc/gitconfig
    let cfg_empty_sys = collect_git_config_files(
        None,
        None,
        Some(OsStr::new("")),
        false,
        Some(OsStr::new("")),
    );
    assert!(
        cfg_empty_sys
            .iter()
            .all(|p| p != Path::new("/etc/gitconfig"))
    );

    // Plain config parses natively (independent of host GIT_CONFIG_* env vars)
    let cfg_path = repo.join(".git").join("config");
    fs::write(
        &cfg_path,
        "[core]\n\tbareflag\n\texcludesFile = plain.ign\n",
    )?;
    assert_eq!(
        parse_ini_excludes_and_includes(&cfg_path),
        (Some("plain.ign".to_owned()), false),
    );
    // Explicit empty excludesFile = is preserved as Some("") to shadow lower-priority configs
    fs::write(&cfg_path, "[core]\n\texcludesFile =\n")?;
    assert_eq!(
        parse_ini_excludes_and_includes(&cfg_path),
        (Some(String::new()), false),
    );

    // Section comments, quoted escapes, inline/unclosed headers, continuations, and value comments
    for cfg_body in [
        "[include] # shared\n\tpath = extra\n",
        "[includeIf \"gitdir:~/a\\\"b]/\"] ; comment\n\tpath = extra\n",
        "[core] excludesFile = inline.ign\n",
        "[core]\n\texcludesFile = rules.ign # trailing comment\n",
        "[core]\n\teditor = vim \\\n\texcludesFile = evil.ign\n",
        "[unclosed\n",
    ] {
        fs::write(&cfg_path, cfg_body)?;
        assert!(
            parse_ini_excludes_and_includes(&cfg_path).1,
            "expected needs_subprocess for: {cfg_body:?}",
        );
    }

    // Uppercase entry names still invoke load_source_spec / load_git_exclude_spec
    let empty_arc: Arc<[ScopedIgnoreSpec]> = Arc::from([]);
    let entries = [
        ScannedEntry {
            path: repo.join(".GIT"),
            file_name: OsString::from(".GIT"),
            file_type: None,
            cached_stat: None,
        },
        ScannedEntry {
            path: repo.join(".GITIGNORE"),
            file_name: OsString::from(".GITIGNORE"),
            file_type: None,
            cached_stat: None,
        },
    ];
    let loaded = load_child_specs_from_entries(
        &repo,
        &entries,
        &empty_arc,
        &[NativeIgnoreSource::Gitignore],
    );
    assert_eq!(loaded.len(), 2);

    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}
