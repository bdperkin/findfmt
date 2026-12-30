"""Parameterized CLI --help and --help-all localization tests across all shipped locales (#969)."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pytest
from typer.testing import CliRunner

from findfmt.cli import app
from findfmt.cli.entrypoints import main_findfiles
from findfmt.i18n import override_locale

if TYPE_CHECKING:
    from pathlib import Path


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
        ("nl", "Tagfiltering", "Toon dit bericht en sluit af.", "Volledige CLI-referentie"),
        ("sv", "Taggfiltrering", "Visa detta meddelande och avsluta.", "Fullständig CLI-referens"),
        ("pl", "Filtrowanie tagów", "Wyświetl tę wiadomość i zakończ.", "Pełna dokumentacja CLI"),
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
