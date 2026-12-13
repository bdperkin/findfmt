//! Unit tests for `walker_sort` directory sorting and `--du` accumulation (#590).

use std::collections::HashSet;
use std::ffi::OsString;
use std::fs;
use std::io;

use super::*;
use crate::walker::tests::base_walk_cfg;
use crate::walker_prune::tests::TestDirGuard;

#[test]
fn walker_sort_metrics_du_accumulation_and_read_errors() -> Result<(), Box<dyn std::error::Error>> {
    let mut guard = TestDirGuard::new("findfmt_rs_wks");
    let tmp = guard.path.clone();
    let sub_match = tmp.join("b_match").join("inner");
    let locked_du = tmp.join("locked_du");
    fs::create_dir_all(&sub_match)?;
    fs::create_dir_all(&locked_du)?;
    let f1 = sub_match.join("hit.py");
    fs::write(&f1, b"print(1)\n")?;
    fs::write(tmp.join(".hidden"), b"h")?;
    guard.lock_dir(&locked_du)?;
    #[cfg(windows)]
    {
        let _ = std::os::windows::fs::symlink_file(
            tmp.join("vanished_target"),
            tmp.join("broken_sort.py"),
        );
    }

    let missing_du = calculate_accumulated_sizes_nogil(&tmp.join("nope"), false, false, None, None);
    assert_eq!(missing_du.get(&tmp.join("nope")), Some(&0));
    assert!(
        calculate_accumulated_sizes_nogil(&f1, false, false, None, None)
            .values()
            .all(|&v| v > 0)
    );
    assert!(
        calculate_accumulated_sizes_nogil(&f1, true, false, None, None)
            .values()
            .all(|&v| v > 0)
    );
    assert!(calculate_accumulated_sizes_nogil(&tmp, false, false, None, None).contains_key(&tmp));
    // Verify `-x` device confinement and `--filelimit` enforcement inside `--du` (#925)
    let xdev_du = calculate_accumulated_sizes_nogil(&tmp, false, true, Some(u64::MAX), None);
    assert_eq!(xdev_du.get(&tmp), Some(&0));
    let limited_du = calculate_accumulated_sizes_nogil(&tmp, false, true, None, Some(1));
    assert_eq!(limited_du.get(&tmp), Some(&0));
    let sub_dk = DirKey::from_dir(&sub_match).ok_or("sub_dk")?;
    assert!(
        accumulate_sizes_with_visited(&tmp, true, false, None, None, HashSet::from([sub_dk]))
            .contains_key(&tmp)
    );
    assert_eq!(
        stat_sort_metrics(
            &mut ScannedEntry {
                path: tmp.join("gone"),
                file_name: OsString::from("gone"),
                file_type: None,
                cached_stat: None,
            },
            false,
        ),
        (0.0, 0.0, 0),
    );

    let mut cfg = base_walk_cfg();
    cfg.scope.follow_symlinks = true;
    cfg.sort.sort_by = WalkSortKey::Size;
    let mut evs = Vec::new();
    assert!(collect_and_sort_entries(&tmp, &cfg, &mut evs).is_some());

    let mid_err = collect_scanned_entries(
        &tmp,
        vec![Err(io::Error::other("mid-read"))],
        None,
        &mut evs,
    );
    assert!(mid_err.is_none());
    cfg.scope.follow_symlinks = false;
    assert!(collect_and_sort_entries(&f1, &cfg, &mut evs).is_none());
    Ok(())
}

#[cfg(unix)]
#[test]
fn walker_sort_unix_cycles_fifo_and_broken_symlink() -> Result<(), Box<dyn std::error::Error>> {
    use std::os::unix::fs::symlink;

    let mut guard = TestDirGuard::new("findfmt_rs_wku");
    let tmp = guard.path.clone();
    let locked_dir = tmp.join("locked");
    fs::create_dir_all(&locked_dir)?;
    let fifo = tmp.join("pipe.fifo");
    assert!(
        std::process::Command::new("mkfifo")
            .arg(&fifo)
            .status()?
            .success()
    );
    symlink(&tmp, tmp.join("loop_dir"))?;
    symlink(tmp.join("vanished_target"), tmp.join("broken_sort.py"))?;
    guard.lock_dir(&locked_dir)?;

    let cycle_du = calculate_accumulated_sizes_nogil(&tmp, true, false, None, None);
    assert!(cycle_du.contains_key(&tmp));

    let mut cfg = base_walk_cfg();
    cfg.scope.follow_symlinks = true;
    cfg.sort.sort_by = WalkSortKey::Size;
    let mut evs = Vec::new();
    assert!(collect_and_sort_entries(&tmp, &cfg, &mut evs).is_some());

    // [N5] DT_UNKNOWN (file_type: None) symlink dereferences when follow_symlinks=true,
    // and broken symlinks return (0.0, 0.0, 0) matching Python sorting.py.
    let target = tmp.join("real_payload.txt");
    fs::write(&target, b"0123456789abcdef")?;
    let sym = tmp.join("dt_unknown_link.txt");
    symlink(&target, &sym)?;
    let (_, _, followed_size) = stat_sort_metrics(
        &mut ScannedEntry {
            path: sym.clone(),
            file_name: OsString::from("dt_unknown_link.txt"),
            file_type: None,
            cached_stat: None,
        },
        true,
    );
    assert_eq!(followed_size, 16);
    assert_eq!(
        stat_sort_metrics(
            &mut ScannedEntry {
                path: tmp.join("broken_sort.py"),
                file_name: OsString::from("broken_sort.py"),
                file_type: None,
                cached_stat: None,
            },
            true,
        ),
        (0.0, 0.0, 0),
    );
    Ok(())
}
