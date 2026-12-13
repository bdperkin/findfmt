//! Unit tests for `findfmt_rs::ignore_stack` (#582, #590).

use std::ffi::OsStr;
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
    fs::write(fake_home.join("repo_only.ign"), "*.repo_only\n")?;
    fs::write(fake_home.join("explicit.ign"), "*.exp_ign\n")?;
    fs::write(
        fake_home.join(".gitconfig"),
        "# header\n; comment\n[other]\nkey = 1\n[core]\n\texcludesFile = \"~/glob.ign\"\n",
    )?;
    fs::write(
        common_git.join("config"),
        "[core]\n\texcludesFile = \"~/repo_only.ign\"\n",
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

    for (path, specs, expected) in [
        (canon_repo.join("secret.excl"), &sub_specs, true),
        (canon_repo.join("secret.stale"), &sub_specs, false),
        (canon_repo.join("item.cfg_ign"), &sub_specs, true),
        (canon_repo.join("item.repo_only"), &sub_specs, false),
        (canon_repo.join("item.exp_ign"), &tilde_specs, true),
        (canon_repo.join("item.cfg_ign"), &no_glob, false),
        (canon_sub.join("drop.log"), &sub_specs, true),
        (canon_sub.join("keep.log"), &sub_specs, false),
    ] {
        assert_eq!(is_path_ignored(&path, false, specs), expected);
    }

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
    fs::write(base.join("home.ign"), "*.home\n")?;
    fs::write(home.join(".gitconfig"), "[core]\nexcludesfile = home.ign\n")?;
    assert_eq!(
        find_git_config_excludes_with_xdg(&base, Some(&home), Some(xdg_dir.as_os_str())),
        Some(base.join("home.ign"))
    );
    fs::remove_file(home.join(".gitconfig"))?;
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
fn load_child_specs_from_entries_and_git_config_file_overrides()
-> Result<(), Box<dyn std::error::Error>> {
    let tmp = std::env::temp_dir().join(format!("findfmt_rs_ign_cfg_{}", std::process::id()));
    let _ = fs::remove_dir_all(&tmp);
    let home = tmp.join("home");
    let nested = tmp.join("subrepo");
    fs::create_dir_all(nested.join(".git").join("info"))?;
    fs::write(nested.join(".git").join("info").join("exclude"), "*.nex\n")?;

    let empty_arc: Arc<[ScopedIgnoreSpec]> = Arc::from([]);
    let gi_only = [NativeIgnoreSource::Gitignore];
    let git_entry = ScannedEntry {
        path: nested.join(".git"),
        file_name: std::ffi::OsString::from(".git"),
        file_type: None,
        cached_stat: None,
    };
    let from_entries = load_child_specs_from_entries(&nested, &[git_entry], &empty_arc, &gi_only);
    assert_eq!(from_entries.len(), 1);

    let cfg_files_sys = crate::ignore_git_config::collect_git_config_files(
        Some(&home),
        None,
        Some(OsStr::new("/tmp/custom_global_cfg")),
        false,
        Some(OsStr::new("/tmp/custom_sys_cfg")),
    );
    assert!(
        cfg_files_sys
            .iter()
            .any(|p| p == Path::new("/tmp/custom_global_cfg"))
    );
    assert!(
        cfg_files_sys
            .iter()
            .any(|p| p == Path::new("/tmp/custom_sys_cfg"))
    );
    assert!(
        cfg_files_sys
            .iter()
            .all(|p| p != &nested.join(".git").join("config"))
    );
    let cfg_files_default_sys = crate::ignore_git_config::collect_git_config_files(
        None,
        None,
        Some(OsStr::new("")),
        false,
        None,
    );
    #[cfg(unix)]
    assert!(
        cfg_files_default_sys
            .iter()
            .any(|p| p == Path::new("/etc/gitconfig"))
    );
    let _ = cfg_files_default_sys;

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

#[path = "ignore_stack_presets_tests.rs"]
mod presets_tests;
