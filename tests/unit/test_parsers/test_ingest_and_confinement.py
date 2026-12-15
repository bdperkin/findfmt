"""Unit tests for --from-file flat/outline/NUL ingestion and root-boundary confinement."""

from __future__ import annotations

import builtins
import io
import os
from pathlib import Path
from typing import TYPE_CHECKING
from unittest.mock import patch

from findfmt.models import SortKey, TraversalConfig
from findfmt.parsers.engine import _read_lines, detect_input_format, ingest_from_file

if TYPE_CHECKING:
    import pytest


def test_ingest_from_file_flat_and_outline(tmp_path: Path) -> None:
    """Verify end-to-end ingestion from flat and outline inputs with filtering."""
    # Flat listing
    flat_content = "fileA.py\nfileB.txt\n"
    stream_flat = io.StringIO(flat_content)
    cfg_flat = TraversalConfig(from_file="-", root_paths=(tmp_path,))
    results_flat = list(ingest_from_file(cfg_flat, input_stream=stream_flat))
    assert [f.relative_path.name for f in results_flat] == ["fileA.py", "fileB.txt"]
    # Outline listing with directory suppression in default mode
    outline_content = "parent\n\tchild.py\n\tsubdir/\n"
    stream_outline = io.StringIO(outline_content)
    cfg_outline = TraversalConfig(from_file="-", root_paths=(tmp_path,))
    results_outline = list(ingest_from_file(cfg_outline, input_stream=stream_outline))
    assert [f.relative_path.name for f in results_outline] == ["child.py"]
    # Outline listing with dirs_only
    stream_dirs = io.StringIO(outline_content)
    cfg_dirs = TraversalConfig(from_file="-", dirs_only=True, root_paths=(tmp_path,))
    results_dirs = list(ingest_from_file(cfg_dirs, input_stream=stream_dirs))
    assert [f.relative_path.name for f in results_dirs] == ["parent", "subdir"]


def test_from_file_nul_delimited_input(tmp_path: Path) -> None:
    """Verify find -print0 / fd -0 NUL-delimited input with embedded newlines (#461)."""
    nul_payload = "./dir/line1\nline2.py\0  spaced.py\0#hash.py\0normal.py\0"
    f_nul = tmp_path / "print0.bin"
    f_nul.write_bytes(nul_payload.encode("utf-8"))
    lines = _read_lines(str(f_nul))
    assert lines == ["./dir/line1\nline2.py", "  spaced.py", "#hash.py", "normal.py"]
    assert detect_input_format(lines) == "nul"
    cfg = TraversalConfig(
        from_file=str(f_nul),
        offline=True,
        root_paths=(tmp_path,),
        sort_by=SortKey.NONE,
    )
    results = list(ingest_from_file(cfg))
    assert [f.relative_path.as_posix() for f in results] == [
        "dir/line1\nline2.py",
        "  spaced.py",
        "#hash.py",
        "normal.py",
    ]
    assert all("python" in f.tags for f in results)


def test_from_file_rejects_paths_outside_root(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify out-of-root paths are skipped with a warning unless allow_outside_root is set."""
    root = tmp_path / "workspace"
    root.mkdir()
    inside_py = root / "inside.py"
    inside_py.write_text("print('ok')\n", encoding="utf-8")
    outside_sh = tmp_path / "outside.sh"
    outside_sh.write_text("#!/bin/sh\necho secret\n", encoding="utf-8")
    listing = f"/etc/passwd\n{outside_sh}\n../outside.sh\ninside.py\n{inside_py}\n"
    with (
        patch("builtins.open", wraps=builtins.open) as spy_open,
        patch("os.open", wraps=os.open) as spy_os_open,
    ):
        cfg_default = TraversalConfig(
            from_file="-",
            root_paths=(root,),
            sort_by=SortKey.NONE,
        )
        res_default = list(
            ingest_from_file(cfg_default, input_stream=io.StringIO(listing)),
        )

    opened_paths = [
        str(call.args[0]) for call in [*spy_open.call_args_list, *spy_os_open.call_args_list] if call.args
    ]
    err_out = capsys.readouterr().err
    assert [f.relative_path.as_posix() for f in res_default] == [
        "inside.py",
        "inside.py",
    ]
    assert not any("passwd" in p or "outside.sh" in p for p in opened_paths)
    assert "skipping path outside traversal root: '/etc/passwd'" in err_out
    assert "skipping path outside traversal root: '../outside.sh'" in err_out
    # Offline mode also confines out-of-root entries by default
    cfg_offline = TraversalConfig(from_file="-", root_paths=(root,), offline=True)
    res_offline = list(ingest_from_file(cfg_offline, input_stream=io.StringIO(listing)))
    assert [f.relative_path.as_posix() for f in res_offline] == [
        "inside.py",
        "inside.py",
    ]
    assert "outside.sh" in capsys.readouterr().err
    # Symlink inside root resolving outside root is also rejected in online mode
    real_resolve = Path.resolve
    with patch.object(
        Path,
        "resolve",
        autospec=True,
        side_effect=lambda self, *a, **kw: (
            outside_sh if self.name == "escape_link.sh" else real_resolve(self, *a, **kw)
        ),
    ):
        res_sym = list(
            ingest_from_file(cfg_default, input_stream=io.StringIO("escape_link.sh\n")),
        )

    assert res_sym == []
    assert "escape_link.sh" in capsys.readouterr().err
    # Explicit opt-in (allow_outside_root=True) permits and classifies out-of-root entries
    cfg_opt_in = TraversalConfig(
        from_file="-",
        root_paths=(root,),
        allow_outside_root=True,
        sort_by=SortKey.NONE,
    )
    res_opt_in = list(
        ingest_from_file(
            cfg_opt_in,
            input_stream=io.StringIO(f"../outside.sh\n{outside_sh}\n"),
        ),
    )
    assert len(res_opt_in) == 2
    assert res_opt_in[0].relative_path.as_posix() == "../outside.sh"
    assert res_opt_in[0].shebang == "#!/bin/sh"
