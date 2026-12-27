"""Unit tests for #969: core locale/POSIX/OS-sync fixes and deferred N_() CLI help translation."""

from __future__ import annotations

import ast
import locale
from types import SimpleNamespace
from typing import TYPE_CHECKING, cast
from unittest.mock import patch

import pytest
import typer
import typer.core
from tools.i18n_sync import _extract_call_msgid
from typer.testing import CliRunner

from findfmt._i18n_locale import (
    build_locale_candidates,
    detect_locales_from_env,
    is_posix_c_locale,
    locale_language_key,
    normalize_locale_tag,
)
from findfmt._i18n_numbers import (
    LocaleSyncState,
    format_integer_for_locale,
    format_number_for_locale,
)
from findfmt.cli import app
from findfmt.cli._pager_helpers import (
    _extract_locale_arg,
    _localize_command_for_help,
    _localize_param,
)
from findfmt.cli.entrypoints import main_findfiles
from findfmt.cli.pager import FindfmtCommand
from findfmt.i18n import (
    N_,
    _,
    format_number,
    get_current_translation,
    is_system_locale_synced,
    override_locale,
    set_locale,
)
from findfmt.utils._time_format import resolve_time_format

if TYPE_CHECKING:
    from pathlib import Path

    from typer.core import _click


def test_locale_normalization_and_posix_helpers() -> None:
    """Verify POSIX C detection, BCP-47 normalization, and candidate expansion."""
    assert is_posix_c_locale("C") is True
    assert is_posix_c_locale("POSIX") is True
    assert is_posix_c_locale("C.UTF-8") is True
    assert is_posix_c_locale("C.utf8") is True
    assert is_posix_c_locale("C@euro") is True
    assert is_posix_c_locale("en_US.UTF-8") is False

    assert normalize_locale_tag("C.UTF-8") == "C.UTF-8"
    assert normalize_locale_tag("pt-BR") == "pt_BR"
    assert normalize_locale_tag("zh-CN.UTF-8") == "zh_CN.UTF-8"
    assert normalize_locale_tag("sr-RS@latin") == "sr_RS@latin"
    assert normalize_locale_tag("de-DE.UTF-8@euro") == "de_DE.UTF-8@euro"

    assert locale_language_key("pt-BR.UTF-8@euro") == ("pt_br", "pt")
    assert build_locale_candidates("es") == [
        "es",
        "es.UTF-8",
        "es.utf8",
        "es_ES.UTF-8",
        "es_ES.utf8",
        "es_ES",
    ]
    assert build_locale_candidates("es_ES.UTF-8") == ["es_ES.UTF-8"]
    assert build_locale_candidates("sr-RS@latin") == [
        "sr_RS@latin",
        "sr_RS.UTF-8@latin",
        "sr_RS.utf8@latin",
    ]
    assert "ar_SA.UTF-8" in build_locale_candidates("ar")
    assert "he_IL.UTF-8" in build_locale_candidates("he")
    assert "uk_UA.UTF-8" in build_locale_candidates("uk")
    assert "nb_NO.UTF-8" in build_locale_candidates("nb")


def test_detect_locales_posix_c_and_language_precedence() -> None:
    """Verify GNU gettext rules: POSIX C/C.UTF-8 suppresses LANGUAGE; only LANGUAGE splits on ':'."""
    assert detect_locales_from_env({"LC_ALL": "C", "LANGUAGE": "es:fr"}) == ["C"]
    assert detect_locales_from_env({"LC_ALL": "C.UTF-8", "LANGUAGE": "es:fr"}) == ["C.UTF-8"]
    assert detect_locales_from_env({"LANG": "C.utf8", "LANGUAGE": "ja"}) == ["C.utf8"]
    assert detect_locales_from_env({"LC_MESSAGES": "POSIX", "LANGUAGE": "de"}) == ["POSIX"]
    assert detect_locales_from_env({"LC_ALL": "en_US.UTF-8", "LANGUAGE": "es:fr"}) == [
        "es",
        "fr",
        "en_US.UTF-8",
    ]


def test_deferred_marker_and_empty_msgid_guard() -> None:
    """Verify N_() is a pure no-op and _('') never returns PO header metadata."""
    with override_locale("es"):
        assert N_("Tag Filtering") == "Tag Filtering"
        assert _("") == ""
        assert _("Tag Filtering") == "Filtrado de etiquetas"

    with override_locale("C.UTF-8"):
        assert get_current_translation().gettext("Tag Filtering") == "Tag Filtering"
        assert set_locale("C.utf8") == "C.utf8"


def test_uninstalled_os_locale_uses_regional_fallbacks() -> None:
    """Verify failed OS setlocale avoids stale host localeconv and nl_langinfo leakage."""
    with (
        patch("findfmt.i18n.locale.setlocale", side_effect=locale.Error("not installed")),
        override_locale("de_DE"),
    ):
        assert is_system_locale_synced() is False
        assert format_number(1234.5, decimals=1, grouping=True) == "1.234,5"
        assert format_number(1234.0, decimals=0, grouping=True) == "1.234"
        assert resolve_time_format() == "%d.%m.%Y %H:%M:%S"

    with override_locale("C"):
        assert (
            format_number_for_locale(
                1234.0,
                LocaleSyncState("de_DE", use_system_locale=True),
                decimals=0,
                grouping=True,
            )
            == "1.234"
        )
        assert (
            format_integer_for_locale(
                1234,
                LocaleSyncState("de_DE", use_system_locale=True),
                grouping=True,
            )
            == "1.234"
        )
        with patch("findfmt._i18n_numbers.locale.format_string", return_value="1.234,5"):
            assert (
                format_number_for_locale(
                    1234.5,
                    LocaleSyncState("de_DE", use_system_locale=True),
                    decimals=1,
                    grouping=True,
                )
                == "1.234,5"
            )

        with patch("findfmt._i18n_numbers.locale.format_string", return_value="1.234"):
            assert (
                format_integer_for_locale(
                    1234,
                    LocaleSyncState("de_DE", use_system_locale=True),
                    grouping=True,
                )
                == "1.234"
            )

    with patch("findfmt.i18n._sync_system_locale", return_value=True) as mock_sync:
        with override_locale(None):
            pass

        assert mock_sync.call_args_list[0].args == (None,)

    assert (
        format_number_for_locale(
            1234.0,
            LocaleSyncState("de_DE", use_system_locale=False),
            decimals=0,
            grouping=True,
        )
        == "1.234"
    )
    assert (
        format_number_for_locale(
            1234.5,
            LocaleSyncState("vi-VN", use_system_locale=False),
            decimals=1,
            grouping=True,
        )
        == "1.234,5"
    )


def test_extract_locale_arg_and_command_localization_helpers() -> None:
    """Verify --locale/--lang pre-parsing and shallow-copy help localization edge cases."""
    assert _extract_locale_arg(["--help"]) is None
    assert _extract_locale_arg(["--locale", "es", "--help"]) == "es"
    assert _extract_locale_arg(["--locale=fr", "--lang=de"]) == "de"
    assert _extract_locale_arg(["--lang", "ja", "--", "--locale", "es"]) == "ja"
    assert _extract_locale_arg(["--locale"]) is None

    raw_arg = cast("_click.Parameter", SimpleNamespace(name="plain"))
    assert _localize_param(raw_arg, _) is not raw_arg

    # Simulate Click Option (typer <0.25) exposing .help without .rich_help_panel.
    click_help_opt = cast(
        "_click.Parameter",
        SimpleNamespace(help="Show this message and exit."),
    )
    with override_locale("es"):
        localized_click_opt = _localize_param(click_help_opt, _)
        assert getattr(localized_click_opt, "help", None) == "Mostrar este mensaje y salir."

    mini = typer.Typer()

    @mini.command()
    def _bare(_name: str = "") -> None:
        return

    opt_no_help = typer.main.get_command(mini).params[0]
    localized_opt = _localize_param(opt_no_help, _)
    assert isinstance(localized_opt, typer.core.TyperOption)
    assert localized_opt.help is None

    bare_cmd = FindfmtCommand(name="bare", help=None, epilog=None, add_help_option=False)
    ctx = bare_cmd.context_class(bare_cmd)
    localized_cmd = _localize_command_for_help(bare_cmd, ctx)
    assert localized_cmd.help is None
    assert localized_cmd.epilog is None
    assert localized_cmd.get_help_option(ctx) is None


@pytest.mark.parametrize(
    ("loc", "help_panel", "help_opt", "manual_header"),
    [
        ("en", "Tag Filtering", "Show this message and exit.", "Comprehensive CLI Reference"),
        ("en_GB", "Tag Filtering", "Show this message and exit.", "Comprehensive CLI Reference"),
        ("es", "Filtrado de etiquetas", "Mostrar este mensaje y salir.", "Referencia completa de la CLI"),
        ("fr", "Filtrage par balises", "Afficher ce message et quitter.", "Référence complète de la CLI"),
        ("de", "Tag-Filterung", "Diese Meldung anzeigen und beenden.", "Umfassende CLI-Referenz"),
        (
            "ja",
            "タグによるフィルタリング",
            "このメッセージを表示して終了します。",
            "包括的な CLI リファレンス",
        ),
        (
            "zh_CN",
            "标签过滤",
            "显示此帮助信息并退出。",
            "完整 CLI 参考",
        ),
        (
            "zh_TW",
            "標籤篩選",
            "顯示此說明訊息並結束。",
            "完整 CLI 參考手冊",
        ),
        (
            "hi",
            "टैग फ़िल्टरिंग",
            "यह संदेश दिखाएँ और बाहर निकलें।",
            "विस्तृत CLI संदर्भ",
        ),
        ("bn", "ট্যাগ ফিল্টারিং", "এই বার্তাটি দেখান এবং প্রস্থান করুন।", "বিস্তারিত CLI নির্দেশিকা"),
        ("ur", "ٹیگ فلٹرنگ", "یہ پیغام دکھائیں اور باہر نکلیں\u06d4", "مکمل CLI رہنما"),
        ("pt", "Filtragem por Etiquetas", "Mostrar esta mensagem e sair.", "Referência Completa da CLI"),
        ("ar", "تصفية الوسوم", "عرض هذه الرسالة والخروج.", "الدليل الشامل لواجهة سطر الأوامر"),
        ("ru", "Фильтрация по тегам", "Показать это сообщение и выйти.", "Полное руководство по CLI"),
        ("id", "Penyaringan Tag", "Tampilkan pesan ini dan keluar.", "Referensi CLI Lengkap"),
        ("pa", "ਟੈਗ ਫਿਲਟਰਿੰਗ", "ਇਹ ਸੁਨੇਹਾ ਦਿਖਾਓ ਅਤੇ ਬਾਹਰ ਨਿਕਲੋ।", "ਵਿਆਪਕ CLI ਹਵਾਲਾ"),
        ("pt_BR", "Filtragem por Tags", "Mostrar esta mensagem e sair.", "Referência Completa da CLI"),
        ("it", "Filtro per Tag", "Mostra questo messaggio ed esci.", "Riferimento Completo della CLI"),
        ("ko", "태그 필터링", "이 메시지를 표시하고 종료합니다.", "전체 CLI 레퍼런스"),
        ("tr", "Etiket Filtreleme", "iletiyi göster ve ç\u0131k.", "Kapsaml\u0131 CLI Başvurusu"),
        ("vi", "Lọc theo thẻ", "Hiển thị thông báo này rồi thoát.", "khảo CLI đầy đủ"),
    ],
)
def test_cli_help_and_help_all_localized_across_locales(
    loc: str,
    help_panel: str,
    help_opt: str,
    manual_header: str,
) -> None:
    """Verify --help and --help-all translate at render time across all shipped locales."""
    runner = CliRunner()
    with override_locale("C"):
        res_before = runner.invoke(app, ["--locale", loc, "--help"])
        assert res_before.exit_code == 0
        assert help_panel in res_before.output
        assert help_opt in res_before.output

        res_after = runner.invoke(app, ["--help", "--locale", loc])
        assert res_after.exit_code == 0
        assert help_panel in res_after.output

        res_all = runner.invoke(app, ["--locale", loc, "--help-all"])
        assert res_all.exit_code == 0
        assert manual_header in res_all.output
        assert (
            f"{help_panel}:" in res_all.output
            or f"{help_panel}\xa0:" in res_all.output
            or f"{help_panel}\uff1a" in res_all.output
        )


def test_cli_help_config_locale_env_and_wrapper_localization(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify FINDFMT_LOCALE, config locale, sequential switches, and wrapper --help."""
    runner = CliRunner()
    cfg_file = tmp_path / ".findfmt.toml"
    cfg_file.write_text('locale = "de"\n', encoding="utf-8")

    with override_locale("C"):
        res_cfg = runner.invoke(app, ["--config", str(cfg_file), "--help"])
        assert res_cfg.exit_code == 0
        assert "Tag-Filterung" in res_cfg.output

        # Explicit CLI --locale overrides config locale.
        res_override = runner.invoke(app, ["--config", str(cfg_file), "--locale", "es", "--help"])
        assert res_override.exit_code == 0
        assert "Filtrado de etiquetas" in res_override.output

        # FINDFMT_LOCALE env var works for --help without mutating canonical msgids.
        res_env = runner.invoke(app, ["--help"], env={"FINDFMT_LOCALE": "fr"})
        assert res_env.exit_code == 0
        assert "Filtrage par balises" in res_env.output

        # Subsequent C locale invocation still renders pristine English msgids.
        res_c = runner.invoke(app, ["--locale", "C", "--help"])
        assert res_c.exit_code == 0
        assert "Tag Filtering" in res_c.output

        # Wrapper entry point localizes its own help description after --locale resolves.
        monkeypatch.setattr("sys.argv", ["findfiles", "--locale", "es", "--help"])
        exit_code = main_findfiles()
        assert exit_code == 0
        captured = capsys.readouterr().out
        assert "Filtrado de etiquetas" in captured
        assert "Mostrar este mensaje y salir." in captured
        assert "Buscar todos los archivos y directorios" in captured


def test_i18n_sync_extracts_deferred_n_marker() -> None:
    """Verify tools.i18n_sync recognizes N_() alongside _() during AST sync."""
    tree = ast.parse('label = N_("Help & Diagnostics")\n')
    stmt = tree.body[0]
    assert isinstance(stmt, ast.Assign)
    assert isinstance(stmt.value, ast.Call)
    assert _extract_call_msgid(stmt.value) == "Help & Diagnostics"
