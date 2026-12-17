"""Coverage tests for i18n and build tooling edge cases."""

from __future__ import annotations

import argparse
import runpy
import subprocess
import sys
import types
from pathlib import Path
from unittest.mock import patch

import pytest
from tools import (
    hatch_build,
    i18n,
    i18n_benchmark_models,
    i18n_catalog,
    i18n_po_checks,
    i18n_po_parser,
    i18n_prompt_data,
    i18n_sync,
    i18n_validation,
)
from tools.hatch_build import _compile_po_pure_python, _PoEntryBuilder, _unescape_po_str
from tools.i18n import _run_sync
from tools.i18n_benchmark import _count_translated_entries, _evaluate_sample_pass_rates
from tools.i18n_catalog import (
    _get_working_dir,
    _sanitize_po_locations,
    _to_rel_path_str,
)

REPO_ROOT = Path(__file__).resolve().parents[3]


def _proc(returncode: int) -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["tool"],
        returncode=returncode,
        stdout="",
        stderr="",
    )


def test_hatch_build_import_fallbacks_and_po_edge_cases(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """hatch_build handles missing/present optional build deps, malformed PO tokens, and fallback compile."""
    script_path = str(REPO_ROOT / "tools" / "hatch_build.py")
    for mod in (
        "babel",
        "babel.messages",
        "hatch_maturin_build",
        "hatch_maturin_build.builder_hook",
    ):
        monkeypatch.setitem(sys.modules, mod, None)

    ns_missing = runpy.run_path(script_path, run_name="_hb_missing")
    assert ns_missing["pofile"] is None
    assert ns_missing["mofile"] is None
    assert ns_missing["_maturin_hook_mod"] is None
    fake_babel = types.ModuleType("babel")
    fake_messages = types.ModuleType("babel.messages")
    fake_messages.__dict__["pofile"] = types.SimpleNamespace(
        read_po=lambda _f: "catalog",
    )
    fake_messages.__dict__["mofile"] = types.SimpleNamespace(
        write_mo=lambda _f, _c: None,
    )
    fake_hmb = types.ModuleType("hatch_maturin_build")
    fake_hook_mod = types.ModuleType("hatch_maturin_build.builder_hook")
    monkeypatch.setitem(sys.modules, "babel", fake_babel)
    monkeypatch.setitem(sys.modules, "babel.messages", fake_messages)
    monkeypatch.setitem(sys.modules, "hatch_maturin_build", fake_hmb)
    monkeypatch.setitem(sys.modules, "hatch_maturin_build.builder_hook", fake_hook_mod)
    ns_present = runpy.run_path(script_path, run_name="_hb_present")
    assert ns_present["pofile"] is not None
    assert ns_present["_maturin_hook_mod"] is fake_hook_mod
    assert _unescape_po_str('"\\xZZ"') == "\\xZZ"
    builder = _PoEntryBuilder()
    builder.feed_line('"orphan"')
    builder.feed_line("unrecognized_directive value")
    assert builder.entries == {}
    po_path = tmp_path / "sample.po"
    mo_path = tmp_path / "out" / "sample.mo"
    po_path.write_text(
        'msgid ""\nmsgstr "Project-Id-Version: test\\n"\n\nmsgid "Hi"\nmsgstr "Hallo"\n',
        encoding="utf-8",
    )
    _compile_po_pure_python(po_path, mo_path)
    assert mo_path.is_file()
    fake_pofile = types.SimpleNamespace(read_po=lambda _f: "cat")
    fake_mofile_ok = types.SimpleNamespace(write_mo=lambda f, _c: f.write(b"OK"))
    with (
        patch.object(hatch_build, "pofile", fake_pofile),
        patch.object(hatch_build, "mofile", fake_mofile_ok),
    ):
        mo_ok = tmp_path / "ok.mo"
        hatch_build.compile_po_to_mo(po_path, mo_ok)
        assert mo_ok.read_bytes() == b"OK"

    def _raise_write(_f: object, _c: object) -> None:
        msg = "write failed"
        raise OSError(msg)

    fake_mofile_err = types.SimpleNamespace(write_mo=_raise_write)
    with (
        patch.object(hatch_build, "pofile", fake_pofile),
        patch.object(hatch_build, "mofile", fake_mofile_err),
    ):
        mo_fb = tmp_path / "fallback.mo"
        hatch_build.compile_po_to_mo(po_path, mo_fb)
        assert mo_fb.read_bytes()[:4] == b"\xde\x12\x04\x95"

    with (
        patch.object(hatch_build, "pofile", None),
        patch.object(hatch_build, "mofile", None),
    ):
        mo_none = tmp_path / "none.mo"
        hatch_build.compile_po_to_mo(po_path, mo_none)
        assert mo_none.read_bytes()[:4] == b"\xde\x12\x04\x95"


def test_i18n_import_shims_compile_none_and_sync_abort(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """i18n, i18n_benchmark, and i18n_prompts standalone import shims and error exits work cleanly."""
    monkeypatch.setitem(sys.modules, "tools.hatch_build", None)
    fake_hb = types.ModuleType("hatch_build")
    fake_hb.__dict__["compile_po_to_mo"] = lambda _p, _m: None
    monkeypatch.setitem(sys.modules, "hatch_build", fake_hb)
    ns_local = runpy.run_path(
        str(REPO_ROOT / "tools" / "i18n.py"),
        run_name="_i18n_local",
    )
    assert ns_local["compile_po_to_mo"] is fake_hb.__dict__["compile_po_to_mo"]
    monkeypatch.setitem(sys.modules, "hatch_build", None)
    ns_none = runpy.run_path(
        str(REPO_ROOT / "tools" / "i18n.py"),
        run_name="_i18n_none",
    )
    assert ns_none["compile_po_to_mo"] is None
    monkeypatch.setitem(sys.modules, "tools.i18n_benchmark_models", None)
    monkeypatch.setitem(sys.modules, "tools.i18n_prompt_data", None)
    monkeypatch.setitem(sys.modules, "i18n_benchmark_models", i18n_benchmark_models)
    monkeypatch.setitem(sys.modules, "i18n_po_checks", i18n_po_checks)
    monkeypatch.setitem(sys.modules, "i18n_prompt_data", i18n_prompt_data)
    monkeypatch.setitem(sys.modules, "i18n_validation", i18n_validation)
    assert "run_benchmark" in runpy.run_path(
        str(REPO_ROOT / "tools" / "i18n_benchmark.py"),
        run_name="_i18n_bench_local",
    )
    assert "build_system_prompt" in runpy.run_path(
        str(REPO_ROOT / "tools" / "i18n_prompts.py"),
        run_name="_i18n_prompts_local",
    )
    with (
        patch("tools.i18n.validate_and_check_catalogs", return_value=0),
        patch("tools.i18n.shutil.which", return_value=None),
        patch.object(i18n, "compile_po_to_mo", None),
    ):
        assert i18n.compile_catalogs(tmp_path) == 1

    assert "No suitable compiler found" in capsys.readouterr().err
    args = argparse.Namespace(localedir=tmp_path, domain="findfmt", source=tmp_path)
    with patch("tools.i18n._run_all_extract_and_update", return_value=2):
        assert _run_sync(args) == 2


def test_i18n_benchmark_po_parser_sync_and_validation_edges(tmp_path: Path) -> None:
    """Cover untranslated entries, sample pass/fail branches, multiline plurals, sync fail, format fail."""
    po = tmp_path / "de.po"
    po.write_text(
        'msgid "Hello"\nmsgstr ""\n\nmsgid "Bye"\nmsgstr "Tschuess"\n',
        encoding="utf-8",
    )
    assert _count_translated_entries(po) == (2, 1)
    samples = (
        ("Count {n}", "Count __PH_0__ {extra}", "Count {n}"),
        ("Count {n}", "Count __PH_0__", "Bad missing placeholder"),
    )
    masked_rate, unmasked_rate = _evaluate_sample_pass_rates(samples)
    assert masked_rate == 50.0
    assert unmasked_rate == 50.0
    parsed = i18n_po_parser.parse_po_catalog(
        '"orphan"\n'
        "unknown_token bar\n"
        'msgid "one"\n'
        'msgid_plural "many "\n'
        '"items"\n'
        'msgstr[0] "eins"\n'
        'msgstr[1] "viele"\n',
    )
    assert len(parsed) == 1
    assert parsed[0].msgid_plural == "many items"
    de_po = tmp_path / "de" / "LC_MESSAGES" / "findfmt.po"
    de_po.parent.mkdir(parents=True)
    de_po.write_text('msgid "Hello"\nmsgstr ""\n', encoding="utf-8")
    with patch("tools.i18n_sync.translate_catalogs", return_value=3):
        assert i18n_sync.sync_pending_locales(tmp_path, all_locales=True) == 3

    assert i18n_validation.validate_message_pair("{count}", "{count:d}") == []
    errs = i18n_validation.validate_message_pair("{count}", "{count:z}")
    assert any("Runtime string formatting failed" in err for err in errs)


def test_i18n_catalog_resolve_errors_and_nonzero_subprocesses(tmp_path: Path) -> None:
    """i18n_catalog handles resolve() OSError/ValueError and nonzero subprocess return codes."""
    sample = tmp_path / "sample.py"
    sample.write_text("x = 1\n", encoding="utf-8")
    pot = tmp_path / "findfmt.pot"
    pot.write_text('msgid ""\nmsgstr ""\n', encoding="utf-8")
    with patch.object(Path, "resolve", side_effect=OSError("bad path")):
        assert _to_rel_path_str(sample, tmp_path) == str(sample)
        assert _get_working_dir(sample, base=tmp_path) is None

    loc_po = tmp_path / "loc.po"
    loc_po.write_text(
        f"#: {str(tmp_path.resolve()).rstrip('/')}/src/findfmt/cli.py:1\n",
        encoding="utf-8",
    )
    _sanitize_po_locations(loc_po, root=tmp_path)
    assert loc_po.read_text(encoding="utf-8") == "#: src/findfmt/cli.py:1\n"
    with (
        patch(
            "tools.i18n_catalog.shutil.which",
            side_effect=lambda name: f"/bin/{name}",
        ),
        patch("tools.i18n_catalog.subprocess.run", return_value=_proc(2)),
    ):
        assert i18n_catalog.extract_messages(tmp_path, pot) == 2
        assert i18n_catalog.init_catalog("de", pot, tmp_path) == 2
        assert i18n_catalog.update_catalogs(pot, tmp_path) == 2

    with (
        patch(
            "tools.i18n_catalog.shutil.which",
            side_effect=lambda name: f"/bin/{name}" if name in {"xgettext", "msginit"} else None,
        ),
        patch("tools.i18n_catalog.subprocess.run", return_value=_proc(3)),
    ):
        assert i18n_catalog.extract_messages(tmp_path, pot) == 3
        assert i18n_catalog.init_catalog("de", pot, tmp_path) == 3
