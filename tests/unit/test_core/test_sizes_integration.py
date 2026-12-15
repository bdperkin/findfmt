"""Unit tests for size formatting integration in formatters, CLI flags, and unit catalogs."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from findfmt.cli.main import app
from findfmt.formatters import RichTableFormatter, RichTreeFormatter, TextFormatter
from findfmt.metadata import format_metadata_parts
from findfmt.models import FileInfo


def test_format_metadata_parts_size() -> None:
    """Verify format_metadata_parts formats size correctly."""
    info = FileInfo(
        path=Path("main.py"),
        relative_path=Path("main.py"),
        size_bytes=2048,
    )
    # Default exact
    parts = format_metadata_parts(info, show_size=True)
    assert parts == ["2048 B"]
    # Binary human readable
    parts_h = format_metadata_parts(info, show_size=True, human_readable=True)
    assert parts_h == ["2.0 KiB"]
    # SI metric
    parts_si = format_metadata_parts(info, show_size=True, show_si=True)
    assert parts_si == ["2.0 kB"]


def test_text_formatter_sizes() -> None:
    """Verify TextFormatter integrates size formatting options."""
    files = [
        FileInfo(
            path=Path("app.py"),
            relative_path=Path("app.py"),
            size_bytes=1024,
        ),
    ]
    fmt_exact = TextFormatter(show_size=True)
    assert fmt_exact.format(files).strip() == "[1024 B] app.py"
    fmt_bin = TextFormatter(show_size=True, human_readable=True)
    assert fmt_bin.format(files).strip() == "[1.0 KiB] app.py"
    fmt_si = TextFormatter(show_size=True, show_si=True)
    assert fmt_si.format(files).strip() == "[1.0 kB] app.py"


def test_rich_table_formatter_sizes() -> None:
    """Verify RichTableFormatter formats the Size column based on active options."""
    files = [
        FileInfo(
            path=Path("module.py"),
            relative_path=Path("module.py"),
            size_bytes=2048,
        ),
    ]
    fmt_exact = RichTableFormatter(show_size=True)
    out = fmt_exact.format(files)
    assert "2048 B" in out
    fmt_bin = RichTableFormatter(show_size=True, human_readable=True)
    out_bin = fmt_bin.format(files)
    assert "2.0 KiB" in out_bin
    fmt_si = RichTableFormatter(show_size=True, show_si=True)
    out_si = fmt_si.format(files)
    assert "2.0 kB" in out_si


def test_rich_tree_formatter_sizes(tmp_path: Path) -> None:
    """Verify RichTreeFormatter displays leaf and accumulated sizes."""
    sub = tmp_path / "subdir"
    sub.mkdir()
    child = sub / "file.txt"
    child.write_bytes(b"z" * 1024)
    files = [
        FileInfo(
            path=child,
            relative_path=Path("subdir/file.txt"),
            size_bytes=1024,
        ),
    ]
    # Exact tree size
    fmt = RichTreeFormatter(show_size=True)
    out = fmt.format(files)
    assert "1024 B" in out
    # Human readable tree with accumulated sizes
    fmt_du = RichTreeFormatter(
        show_size=True,
        human_readable=True,
        accumulate_size=True,
    )
    out_du = fmt_du.format(files)
    assert "1.0 KiB" in out_du


def test_cli_size_options(tmp_path: Path) -> None:
    """Verify CLI flags --size, -h, --si, and --du render expected scaled sizes and totals."""
    sub = tmp_path / "pkg"
    sub.mkdir()
    (sub / "a.bin").write_bytes(b"a" * 1500)
    (sub / "b.bin").write_bytes(b"b" * 1500)
    runner = CliRunner(env={"NO_COLOR": "1", "TERM": "dumb"})
    # --size (exact bytes)
    res_size = runner.invoke(app, [str(tmp_path), "--size"])
    assert res_size.exit_code == 0
    assert "1500 B" in res_size.stdout
    # -h (IEC binary: 1500 / 1024 = 1.5 KiB)
    res_h = runner.invoke(app, [str(tmp_path), "--size", "-h"])
    assert res_h.exit_code == 0
    assert "1.5 KiB" in res_h.stdout
    # --si (SI decimal: 1500 / 1000 = 1.5 kB)
    res_si = runner.invoke(app, [str(tmp_path), "--size", "--si"])
    assert res_si.exit_code == 0
    assert "1.5 kB" in res_si.stdout
    # --du (directory accumulated total differs from individual leaf sizes: 3000 B)
    res_du = runner.invoke(app, [str(tmp_path), "--du", "--dirs-only"])
    assert res_du.exit_code == 0
    assert "3000 B" in res_du.stdout
    # --du with --tree (accumulated human-readable total: 3000 / 1024 = 2.9 KiB)
    res_du_tree = runner.invoke(app, [str(tmp_path), "--du", "-h", "--tree"])
    assert res_du_tree.exit_code == 0
    assert "2.9 KiB" in res_du_tree.stdout


def test_translatable_units_are_exactly_the_produced_units() -> None:
    """Only unit labels the formatters can emit are marked for translation (#493).

    #352 moved base-1024 sizes to IEC labels, leaving ``KB`` and single-letter units translatable
    but never produced.
    """
    from findfmt import sizes  # noqa: PLC0415 - scoped lazy test/tool import

    translatable = sizes._TRANSLATABLE_UNITS  # noqa: SLF001 - white-box internal unit coverage test
    assert set(translatable) == set(sizes.BINARY_UNITS) | set(sizes.SI_UNITS)
