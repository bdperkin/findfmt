"""Unit tests for tools/sync_labels.py."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from tools import sync_labels


def _proc(returncode: int = 0, stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["gh"],
        returncode=returncode,
        stdout="",
        stderr=stderr,
    )


def test_sync_labels_missing_file_and_invalid_schema(tmp_path: Path) -> None:
    """Missing YAML files and non-list YAML schemas raise typed LabelSyncError subclasses."""
    missing = tmp_path / "missing.yml"
    with pytest.raises(sync_labels.LabelFileNotFoundError, match="not found"):
        sync_labels.sync_labels(missing)

    bad_schema = tmp_path / "bad.yml"
    bad_schema.write_text("key: value\n", encoding="utf-8")
    with pytest.raises(sync_labels.InvalidSchemaError, match="Expected a list"):
        sync_labels.sync_labels(bad_schema)


def test_sync_labels_skips_empty_names_handles_dry_run_and_gh_results(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """sync_labels skips nameless entries, supports dry-run, and reports gh success/failure."""
    labels_file = tmp_path / "labels.yml"
    labels_file.write_text(
        (
            "- name: ''\n"
            "  color: '#ffffff'\n"
            "- name: bug\n"
            "  color: '#d73a4a'\n"
            "  description: Something is broken\n"
            "- name: docs\n"
            "  color: '0075ca'\n"
            "  description: Documentation\n"
        ),
        encoding="utf-8",
    )
    with patch("tools.sync_labels.subprocess.run") as mock_dry:
        assert sync_labels.main(["--file", str(labels_file), "--dry-run"]) == 0

    mock_dry.assert_not_called()
    dry_out = capsys.readouterr().out
    assert "[DRY-RUN] Would create/update label: bug (d73a4a)" in dry_out
    assert "[DRY-RUN] Would create/update label: docs (0075ca)" in dry_out
    with patch(
        "tools.sync_labels.subprocess.run",
        side_effect=[_proc(0), _proc(1, stderr="API rate limit\n")],
    ) as mock_run:
        assert sync_labels.main(["--file", str(labels_file)]) == 0

    assert mock_run.call_count == 2
    captured = capsys.readouterr()
    assert "[✓] Synced label: bug" in captured.out
    assert "Failed to sync label docs: API rate limit" in captured.err


def test_sync_labels_main_returns_nonzero_on_error(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """main() returns 1 and writes a clean diagnostic when sync_labels raises."""
    rc = sync_labels.main(["--file", str(tmp_path / "absent.yml")])
    assert rc == 1
    assert "Label synchronization failed:" in capsys.readouterr().err
