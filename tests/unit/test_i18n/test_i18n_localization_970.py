"""Regression tests for Issue #970 localization, Rich stripping, and catalog sync."""

from __future__ import annotations

import io
import stat
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
import typer
from tools.i18n_po_parser import parse_po_catalog
from tools.i18n_sync_checks import find_fuzzy_entries, find_obsolete_entries

from findfmt.cli._config_trust import ConfigSizeLimitError
from findfmt.cli._diagnostics_runtime import build_diagnostics_report
from findfmt.cli._tree_magic_diagnostics import format_tree_magic_fallback_warning
from findfmt.cli._validation import _FileLabel, _validate_file_exists
from findfmt.cli.config_template import (
    format_config_dump,
    generate_reference_config,
    generate_sample_config,
)
from findfmt.cli.env_config import _parse_env_list
from findfmt.cli.output_sink import _validate_symlink_target
from findfmt.exceptions import ConfigurationError, FindFmtError, ParserError
from findfmt.formatters._csv_table_helpers import build_csv_rich_table
from findfmt.formatters._html_template import (
    DEFAULT_TITLE,
    get_html_lang,
    read_utf8_fragment,
    validate_base_href,
)
from findfmt.formatters._ipynb_helpers import build_notebook_payload
from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.visual import RICH_BOX_STYLES, RichTableFormatter, format_summary_panel
from findfmt.i18n import override_locale
from findfmt.models import FileInfo, TraversalConfig
from findfmt.parsers._bounded_io import (
    open_regular_input_file,
    read_bounded_bytes,
    read_bounded_text,
)
from findfmt.parsers._input_reader import _check_text_record_limit, _iter_delimited_records
from findfmt.parsers.engine import ingest_from_file
from tests.unit.conftest import REPO_ROOT


def test_cli_validation_diagnostics_and_config_templates_localized(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify CLI validation, diagnostics, config templates, and trust errors localize."""
    with override_locale("es"):
        cases: tuple[tuple[_FileLabel, str], ...] = (
            ("Gitignore file", "No se encontró el archivo gitignore"),
            ("Ignore file", "No se encontró el archivo de exclusión"),
            ("Intro file", "No se encontró el archivo de introducción"),
            ("Outro file", "No se encontró el archivo de cierre"),
        )
        for label, expected in cases:
            with pytest.raises(typer.Exit) as exc:
                _validate_file_exists(tmp_path / "missing", label)

            assert exc.value.exit_code == 2
            assert expected in capsys.readouterr().err

        fake_ctx = cast(
            "typer.Context",
            SimpleNamespace(
                meta={"findfmt_config_path": tmp_path / "bad.toml", "findfmt_config_error": True},
                obj={},
            ),
        )
        report = build_diagnostics_report(
            fake_ctx,
            version_fn=lambda _p: "1.0.0",
            python_version_fn=lambda: (3, 12),
            git_version_fn=lambda: "git 2.40",
        )
        assert "Motor:" in report
        assert "Configuración:" in report
        assert "(inválido)" in report

        fake_ctx_no_path = cast(
            "typer.Context",
            SimpleNamespace(meta={"findfmt_config_error": True}, obj={}),
        )
        report_no_path = build_diagnostics_report(
            fake_ctx_no_path,
            version_fn=lambda _p: "1.0.0",
            python_version_fn=lambda: (3, 12),
            git_version_fn=lambda: None,
        )
        assert "Configuración: inválida" in report_no_path

        dump = format_config_dump(
            tmp_path / "cfg.toml",
            {"hidden": True, "custom": "x"},
            sources={"hidden": "env", "custom": "custom-layer"},
        )
        assert "# entorno" in dump
        assert "# custom-layer" in dump
        assert "# Configuración de ejemplo de findfmt" in generate_sample_config()
        ref = generate_reference_config()
        assert "# Configuración de referencia anotada de findfmt" in ref
        assert "# 1. Serialización y estilo de salida" in ref
        assert "# 5. Visualización de rutas, metadatos y diagnóstico" in ref

        assert "1 byte" in str(ConfigSizeLimitError(1))
        assert "2 bytes" in str(ConfigSizeLimitError(2))
        with pytest.raises(ValueError, match="supera el tamaño máximo"):
            _parse_env_list("a" * (1_048_576 + 1))

        monkeypatch.setattr(
            "findfmt.cli._tree_magic_diagnostics.get_tree_magic_status",
            lambda: ("not_compiled", None),
        )
        warn = format_tree_magic_fallback_warning(["tree_magic"])
        assert warn is not None
        assert "classifier-tree-magic" in warn


def test_output_sink_and_models_errors_localized(tmp_path: Path) -> None:
    """Verify output_sink symlink refusals and TraversalConfig conflicts are localized."""
    dangling = tmp_path / "dangling"
    dangling.symlink_to(tmp_path / "nonexistent")
    outside_dir = tmp_path / "other"
    outside_dir.mkdir()
    outside_file = outside_dir / "target.txt"
    outside_file.write_text("ok", encoding="utf-8")
    cross = tmp_path / "cross"
    cross.symlink_to(outside_file)

    with override_locale("fr"):
        with pytest.raises(PermissionError, match="lien symbolique cassé"):
            _validate_symlink_target(dangling, dangling.lstat())

        with pytest.raises(PermissionError, match="en dehors du répertoire de destination"):
            _validate_symlink_target(cross, cross.lstat())

        with pytest.raises(ConfigurationError, match="dirs_first et files_first"):
            TraversalConfig(dirs_first=True, files_first=True)


def test_formatters_html_lang_rich_titles_and_ipynb_localized(tmp_path: Path) -> None:
    """Verify HTML BCP-47 lang/title/errors, Rich titles/summary, and ipynb markdown localize."""
    assert get_html_lang("") == "en"
    assert get_html_lang("C") == "en"
    assert get_html_lang("C.UTF-8") == "en"
    assert get_html_lang("POSIX") == "en"
    assert get_html_lang("---") == "en"
    assert get_html_lang("en_US.UTF-8") == "en-US"
    assert get_html_lang("zh_Hans_CN.UTF-8") == "zh-Hans-CN"
    assert get_html_lang("es_419@latin") == "es-419"
    assert DEFAULT_TITLE == "Directory Tree"

    sample = FileInfo(path=tmp_path / "a.py", relative_path=Path("a.py"), tags=frozenset({"python"}))
    with override_locale("de"):
        fmt = HtmlFormatter()
        assert fmt.title == "Verzeichnisbaum"
        html_out = fmt.format([sample])
        assert '<html lang="de" dir="ltr">' in html_out
        assert "<title>Verzeichnisbaum</title>" in html_out

        stream_buf = io.StringIO()
        fmt.stream([sample], stream_buf)
        assert '<html lang="de" dir="ltr">' in stream_buf.getvalue()

        with pytest.raises(FindFmtError, match="Ungültiges Steuerzeichen"):
            validate_base_href("http://example.com/\x01")

        with pytest.raises(FindFmtError, match="Nicht unterstütztes base_href-URI-Schema"):
            validate_base_href("javascript:alert(1)")

        with pytest.raises(FindFmtError, match="UTF-8 gelesen werden"):
            read_utf8_fragment(tmp_path / "missing.html")

        panel = format_summary_panel(2, Counter({"python": 2}))
        rendered_body = str(panel.renderable)
        assert "[bold]Passende Dateien:[/]" in rendered_body
        assert "[bold]Häufigste Tags:[/]" in rendered_body

        table_out = RichTableFormatter().format([sample])
        assert "findfmt-Dateien" in table_out

        csv_table = build_csv_rich_table(
            [sample],
            box_style=RICH_BOX_STYLES["rounded"],
            record_builder=lambda _fi: tuple("" for _ in range(9)),
        )
        assert csv_table.title == "findfmt-CSV-Tabelle"

        nb = build_notebook_payload("[]")
        intro_src = "".join(nb["cells"][0]["source"])
        assert "# findfmt-Dateierkennungsbericht" in intro_src
        assert "Von `findfmt` erzeugtes Manifest" in intro_src


def test_parsers_localized_errors_and_plurals(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify parser file/stdin errors, byte-limit plurals, and warning newline stripping."""
    regular_file = tmp_path / "sample.txt"
    regular_file.write_text("ok\n", encoding="utf-8")
    with override_locale("fr"):
        with pytest.raises(ParserError, match="dépasse la taille maximale de 1 octet"):
            read_bounded_bytes(io.BytesIO(b"ab"), max_bytes=1, source_path=None)

        with pytest.raises(ParserError, match="dépasse la taille maximale de 4 octets"):
            read_bounded_bytes(io.BytesIO(b"abcde"), max_bytes=4, source_path="list.txt")

        with pytest.raises(ParserError, match="dépasse la taille maximale de 1 octet"):
            read_bounded_text(io.StringIO("ab"), max_chars=1, source_path=None)

        with monkeypatch.context() as mp:
            mp.setattr("os.fstat", lambda _fd: SimpleNamespace(st_mode=stat.S_IFDIR))
            with pytest.raises(ParserError, match="pas un fichier ordinaire"):
                open_regular_input_file(str(regular_file))

        with pytest.raises(ParserError, match="dépasse la taille maximale de 1 octet"):
            list(
                _iter_delimited_records(
                    b"ab\n",
                    io.BytesIO(b""),
                    delim=b"\n",
                    max_record_bytes=1,
                    source_path=None,
                ),
            )

        with pytest.raises(ParserError, match="dépasse la taille maximale de 4 octets"):
            _check_text_record_limit(["abcdef"], max_record_bytes=4, source_path="in.txt")

        cfg_null = TraversalConfig(root_paths=(Path("bad\0root"),), from_file="-")
        with pytest.raises(ParserError, match="caractère nul intégré"):
            list(ingest_from_file(cfg_null, input_stream=io.StringIO("")))

        cfg_outside = TraversalConfig(root_paths=(tmp_path,), from_file="-", offline=True)
        list(ingest_from_file(cfg_outside, input_stream=io.StringIO("../outside.py\n")))
        assert "avertissement\u00a0:" in capsys.readouterr().err


def test_shipped_catalogs_clean_headers_and_prose_invariants() -> None:
    """Verify all shipped catalogs have zero fuzzy/obsolete/untranslated entries and clean prose."""
    locale_dir = REPO_ROOT / "src" / "findfmt" / "locale"
    pot_text = (locale_dir / "findfmt.pot").read_text(encoding="utf-8")
    assert "ORGANIZATION" not in pot_text
    assert "Brandon Perkins" in pot_text
    assert "[bold]" not in pot_text

    for loc in (
        "en",
        "en_GB",
        "es",
        "fr",
        "de",
        "ja",
        "zh_CN",
        "zh_TW",
        "hi",
        "bn",
        "ur",
        "pt",
        "ar",
        "ru",
        "id",
        "pa",
        "pt_BR",
        "it",
        "ko",
        "tr",
        "vi",
        "nl",
        "sv",
        "pl",
    ):
        po_text = (locale_dir / loc / "LC_MESSAGES" / "findfmt.po").read_text(encoding="utf-8")
        assert "ORGANIZATION" not in po_text
        assert "findfmt 0.8.0" not in po_text
        assert find_fuzzy_entries(po_text) == []
        assert find_obsolete_entries(po_text) == []
        entries = parse_po_catalog(po_text)
        assert len(entries) >= 300
        assert all(e.msgstrs and all(bool(s) for s in e.msgstrs) for e in entries)

    ja_text = (locale_dir / "ja" / "LC_MESSAGES" / "findfmt.po").read_text(encoding="utf-8")
    assert "ファイルをより先に" not in ja_text
    assert "パスを許可する。" not in ja_text

    es_text = (locale_dir / "es" / "LC_MESSAGES" / "findfmt.po").read_text(encoding="utf-8")
    assert "¡Error:" not in es_text

    de_text = (locale_dir / "de" / "LC_MESSAGES" / "findfmt.po").read_text(encoding="utf-8")
    assert "fahre mit dem nächsten" not in de_text
