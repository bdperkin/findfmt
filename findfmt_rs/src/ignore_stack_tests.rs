//! Unit tests for `findfmt_rs::ignore_stack` (#582, #590).

use std::fs;

use super::*;

#[test]
fn linked_worktree_commondir_ini_config_and_child_negation_behave_cleanly()
-> Result<(), Box<dyn std::error::Error>> {
    let tmp = std::env::temp_dir().join(format!("findfmt_rs_ign_stack_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let common_git = tmp.join("  main_repo_git");
    let private_wt = tmp.join("private_wt");
    let repo = tmp.join("worktree_repo");
    let sub = repo.join("sub");
    let fake_home = tmp.join("home");
    fs::create_dir_all(common_git.join("info"))?;
    fs::create_dir_all(private_wt.join("info"))?;
    fs::create_dir_all(&sub)?;
    fs::create_dir_all(&fake_home)?;

    fs::write(fake_home.join("glob.ign"), "*.cfg_ign\n")?;
    fs::write(fake_home.join("explicit.ign"), "*.exp_ign\n")?;
    fs::write(
        common_git.join("config"),
        "# header\n; comment\n[other]\nkey = 1\n[core]\n\texcludesFile = \"~/glob.ign\"\n",
    )?;
    fs::write(common_git.join("info").join("exclude"), "*.excl\n")?;
    fs::write(private_wt.join("info").join("exclude"), "*.stale\n")?;
    fs::write(
        private_wt.join("commondir"),
        format!("{}\r\n", common_git.display()),
    )?;
    fs::write(
        repo.join(".git"),
        format!("gitdir: {}\n", private_wt.display()),
    )?;
    fs::write(repo.join(".gitignore"), "*.log\n")?;
    fs::write(sub.join(".gitignore"), "!keep.log\n")?;

    let canon_repo = fs::canonicalize(&repo).map_or(repo, |p| align_path_form(p, &tmp));
    let canon_sub = canon_repo.join("sub");
    let gi_only = [NativeIgnoreSource::Gitignore];
    let root_specs = resolve_root_specs(
        &canon_repo,
        &gi_only,
        None,
        &[],
        Some(&fake_home),
        &GlobalIgnoreResolution::Unresolved,
    );
    let tilde_specs = resolve_root_specs(
        &canon_repo,
        &[],
        Some(Path::new("~/explicit.ign")),
        &[],
        Some(&fake_home),
        &GlobalIgnoreResolution::ResolvedNone,
    );
    let no_glob = resolve_root_specs(
        &canon_repo,
        &gi_only,
        Some(Path::new("~/missing_custom.ign")),
        &[],
        Some(&fake_home),
        &GlobalIgnoreResolution::ResolvedNone,
    );
    let sub_specs = load_child_specs(&canon_sub, &root_specs, &gi_only);

    assert!(is_path_ignored(
        &canon_repo.join("secret.excl"),
        false,
        &sub_specs
    ));
    assert!(!is_path_ignored(
        &canon_repo.join("secret.stale"),
        false,
        &sub_specs
    ));
    assert!(is_path_ignored(
        &canon_repo.join("item.cfg_ign"),
        false,
        &sub_specs
    ));
    assert!(is_path_ignored(
        &canon_repo.join("item.exp_ign"),
        false,
        &tilde_specs
    ));
    assert!(!is_path_ignored(
        &canon_repo.join("item.cfg_ign"),
        false,
        &no_glob
    ));
    assert!(is_path_ignored(
        &canon_sub.join("drop.log"),
        false,
        &sub_specs
    ));
    assert!(!is_path_ignored(
        &canon_sub.join("keep.log"),
        false,
        &sub_specs
    ));

    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}

#[test]
fn tilde_verbatim_and_empty_commondir_helpers() -> Result<(), Box<dyn std::error::Error>> {
    let tmp = std::env::temp_dir().join(format!("findfmt_rs_ign_helpers_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let home = tmp.join("home");
    fs::create_dir_all(&home)?;

    assert_eq!(expand_tilde("~", Some(&home)), home);
    assert_eq!(expand_tilde("rel.ign", None), PathBuf::from("rel.ign"));
    assert_eq!(
        crate::metadata::normalize_windows_verbatim(r"\\?\C:\repo", r"C:\repo"),
        Some(PathBuf::from(r"C:\repo"))
    );
    assert_eq!(
        crate::metadata::normalize_windows_verbatim(r"\\?\UNC\srv\share", r"\\srv\share"),
        Some(PathBuf::from(r"\\srv\share"))
    );
    assert_eq!(
        crate::metadata::normalize_windows_verbatim(r"\\?\C:\repo", r"\\?\C:\repo"),
        None
    );
    assert_eq!(
        crate::metadata::normalize_windows_verbatim(r"C:\repo", r"C:\repo"),
        None
    );

    let empty_cd_git = tmp.join("empty_cd_git");
    fs::create_dir_all(&empty_cd_git)?;
    fs::write(empty_cd_git.join("commondir"), "\r\n")?;
    assert_eq!(resolve_common_git_dir(&empty_cd_git), empty_cd_git);

    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}

#[test]
fn global_fallbacks_and_nested_git_exclude() -> Result<(), Box<dyn std::error::Error>> {
    let tmp = std::env::temp_dir().join(format!("findfmt_rs_ign_fb_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let base = tmp.join("plain_dir");
    let home = tmp.join("home");
    fs::create_dir_all(&base)?;
    fs::create_dir_all(home.join(".config").join("git"))?;

    fs::write(base.join("rel.ign"), "*.rel\n")?;
    fs::write(home.join(".gitconfig"), "[core]\nexcludesfile = rel.ign\n")?;
    let prev_xdg = std::env::var_os("XDG_CONFIG_HOME");
    assert_eq!(
        find_git_config_excludes_with_xdg(&base, Some(&home), None),
        Some(base.join("rel.ign"))
    );

    fs::remove_file(home.join(".gitconfig"))?;
    fs::write(
        home.join(".config").join("git").join("config"),
        "[core]\nexcludesfile =\n",
    )?;
    assert!(find_git_config_excludes_with_xdg(&base, Some(&home), None).is_none());
    fs::write(home.join(".config").join("git").join("ignore"), "*.std\n")?;
    assert_eq!(
        find_standard_global_gitignore_with_xdg(None, Some(&home)),
        Some(home.join(".config").join("git").join("ignore"))
    );
    assert_eq!(
        find_standard_global_gitignore(Some(&home)),
        find_standard_global_gitignore_with_xdg(prev_xdg.as_deref(), Some(&home))
    );
    assert_eq!(
        find_global_gitignore_path(&base, Some(&home)),
        find_git_config_excludes_with_xdg(&base, Some(&home), prev_xdg.as_deref()).or_else(|| {
            find_standard_global_gitignore_with_xdg(prev_xdg.as_deref(), Some(&home))
        })
    );

    let xdg_dir = tmp.join("xdg");
    fs::create_dir_all(xdg_dir.join("git"))?;
    fs::write(xdg_dir.join("git").join("ignore"), "*.xdg\n")?;
    assert_eq!(
        find_standard_global_gitignore_with_xdg(Some(xdg_dir.as_os_str()), Some(&home)),
        Some(xdg_dir.join("git").join("ignore"))
    );
    fs::write(
        xdg_dir.join("git").join("config"),
        "[core]\nexcludesfile = rel.ign\n",
    )?;
    assert_eq!(
        find_git_config_excludes_with_xdg(&base, Some(&home), Some(xdg_dir.as_os_str())),
        Some(base.join("rel.ign"))
    );
    let _ = prev_xdg;

    let nested = base.join("subrepo");
    fs::create_dir_all(nested.join(".git").join("info"))?;
    fs::write(nested.join(".git").join("config"), "[user]\nname = x\n")?;
    fs::write(nested.join(".git").join("info").join("exclude"), "*.nex\n")?;
    fs::write(nested.join(".gitignore"), "*.ngi\n")?;
    assert!(find_git_config_excludes_with_xdg(&nested, None, None).is_none());

    let empty_arc: Arc<[ScopedIgnoreSpec]> = Arc::from([]);
    let gi_only = [NativeIgnoreSource::Gitignore];
    let loaded = load_child_specs(&nested, &empty_arc, &gi_only);
    assert_eq!(loaded.len(), 2);
    fs::remove_file(nested.join(".gitignore"))?;
    let excl_only = load_child_specs(&nested, &empty_arc, &gi_only);
    assert_eq!(excl_only.len(), 1);

    let _ = fs::remove_dir_all(&tmp);
    Ok(())
}

#[test]
fn non_utf8_custom_gitignore_fallback() {
    let base = std::env::temp_dir();
    #[cfg(unix)]
    {
        use std::ffi::OsStr;
        use std::os::unix::ffi::OsStrExt;
        let non_utf8 = Path::new(OsStr::from_bytes(b"/nonexistent_\xff.ign"));
        let specs = resolve_root_specs(
            &base,
            &[],
            Some(non_utf8),
            &[],
            None,
            &GlobalIgnoreResolution::ResolvedNone,
        );
        assert_eq!(specs.len(), 0);
    }
    #[cfg(windows)]
    {
        use std::os::windows::ffi::OsStringExt;
        let non_utf16 = PathBuf::from(std::ffi::OsString::from_wide(&[0xD800]));
        let specs = resolve_root_specs(
            &base,
            &[],
            Some(&non_utf16),
            &[],
            None,
            &GlobalIgnoreResolution::ResolvedNone,
        );
        assert_eq!(specs.len(), 0);
    }
}

#[test]
fn native_ignore_source_name_parsing_and_deduplication() {
    use crate::ignore_sources::resolve_active_sources;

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
