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
