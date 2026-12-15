"""Tests for i18n relative locale path validation and public identity/home-path hygiene (#749)."""

from __future__ import annotations

from pathlib import Path

from tools.benchmark_models import (
    BenchmarkMetric,
    BenchmarkReport,
    save_baseline_report,
)
from tools.check_public_identity import check_file as check_identity_file
from tools.check_public_identity import main as check_identity_main
from tools.i18n_sync import check_catalog_completeness, check_relative_po_locations

from tests.unit.conftest import REPO_ROOT


def test_i18n_validate_enforces_no_absolute_locale_paths(tmp_path: Path) -> None:
    """Verify tools.i18n validate rejects POSIX, Windows drive, and UNC paths in #: comments (#749)."""
    assert check_relative_po_locations(tmp_path / "missing.po") == []
    locale_dir = tmp_path / "locale"
    en_dir = locale_dir / "en" / "LC_MESSAGES"
    en_dir.mkdir(parents=True)
    pot_file = locale_dir / "findfmt.pot"
    po_file = en_dir / "findfmt.po"
    clean_catalog = (
        'msgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n\n'
        "#: src/findfmt/cli/main.py:12\n"
        "#: \u2068src/findfmt/my dir/helper.py\u2069:4\n"
        "#:   \n"
        'msgid "Hello"\nmsgstr "Hello"\n'
    )
    pot_file.write_text(clean_catalog, encoding="utf-8")
    po_file.write_text(clean_catalog, encoding="utf-8")
    assert check_catalog_completeness(locale_dir, "findfmt", complete_locales=("en",)) == []
    pot_file.write_text(
        clean_catalog.replace(
            "#: src/findfmt/cli/main.py:12",
            "#:   /home/user/src/findfmt/cli/main.py:12",
        ),
        encoding="utf-8",
    )
    po_file.write_text(
        clean_catalog.replace(
            "#: src/findfmt/cli/main.py:12",
            r"#: C:\repo\src\findfmt\cli\main.py:12",
        ),
        encoding="utf-8",
    )
    errs = check_catalog_completeness(locale_dir, "findfmt", complete_locales=("en",))
    assert len(errs) == 2
    assert all("absolute location path in comment" in err for err in errs)
    unc_file = tmp_path / "unc.po"
    unc_file.write_text(
        clean_catalog.replace(
            "#: src/findfmt/cli/main.py:12",
            "#: \u2068/home/user/my project/main.py\u2069:12\n"
            r"#: \\server\share\src\findfmt\cli\main.py:12",
        ),
        encoding="utf-8",
    )
    unc_errs = check_relative_po_locations(unc_file)
    assert len(unc_errs) == 2
    assert all("absolute location path in comment" in err for err in unc_errs)


def test_identity_and_home_path_hygiene_hooks_and_baseline_sanitization(
    tmp_path: Path,
) -> None:
    """Verify personal home paths and non-public author emails are rejected by hooks and benchmark saves."""
    sample_home = "/home/" + "alice/project"
    sample_mac = "/Users/" + "alice/project"
    sample_win = "C:\\Users\\" + "alice\\project"
    sample_corp = "Brandon Perkins" + " <private@corp.example>"
    clean_file = tmp_path / "clean.txt"
    clean_file.write_text(
        "/home/user/.config/findfmt/config.toml\n"
        "/home/dev/findfmt\n"
        "/home/runner/work/findfmt\n"
        "Brandon Perkins <bdperkin@gmail.com>\n",
        encoding="utf-8",
    )
    assert check_identity_file(clean_file) == []
    assert check_identity_file(tmp_path / "missing.txt") == []
    assert check_identity_main([str(clean_file)]) == 0
    dirty_file = tmp_path / "dirty.txt"
    dirty_file.write_text(
        f"{sample_home}\n{sample_mac}\n{sample_win}\n{sample_corp}\n",
        encoding="utf-8",
    )
    violations = check_identity_file(dirty_file)
    assert len(violations) == 4
    assert check_identity_main([str(dirty_file)]) == 1
    out_path = tmp_path / "baseline.json"
    report = BenchmarkReport(
        timestamp="2026-12-10T00:00:00Z",
        findfmt_version="1.5.1",
        python_version="3.14",
        platform="linux",
        seed=42,
        metrics=[
            BenchmarkMetric(
                "repo",
                str(REPO_ROOT),
                1,
                1,
                0.1,
                10.0,
                10.0,
                1.0,
                100,
                0.1,
            ),
            BenchmarkMetric("home", sample_home, 1, 1, 0.1, 10.0, 10.0, 1.0, 100, 0.1),
            BenchmarkMetric(
                "tmp",
                "/tmp/bench_dir",
                1,
                1,
                0.1,
                10.0,
                10.0,
                1.0,
                100,
                0.1,
            ),
        ],
    )
    save_baseline_report(report, out_path)
    saved = out_path.read_text(encoding="utf-8")
    assert '"target_path": "."' in saved
    assert '"target_path": "~/project"' in saved
    assert '"target_path": "/tmp/bench_dir"' in saved
    assert sample_home not in saved
