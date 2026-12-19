"""Deterministic RTL stub-catalog fixtures and snapshot tests for ar, ur, fa, and he (#450)."""

from __future__ import annotations

import io
import json
import os
from pathlib import Path
from typing import Any

import pytest

from findfmt.formatters.html_formatter import HtmlFormatter
from findfmt.formatters.text import TextFormatter
from findfmt.formatters.tree import RichTreeFormatter
from findfmt.formatters.visual import RichTableFormatter
from findfmt.i18n import override_locale
from findfmt.models import FileInfo
from tests.unit.conftest import REPO_ROOT
from tests.unit.test_i18n.test_i18n_runtime import _generate_mo_bytes

SNAPSHOT_PATH = REPO_ROOT / "tests" / "fixtures" / "rtl_snapshots.json"
RTL_SNAPSHOT_LOCALES: tuple[str, ...] = ("ar", "ur", "fa", "he")
ADVERSARIAL_BIDI_FILENAME = "تقرير_\u202e\u2066\u2067\u2068\u2069gnp.py"
ADVERSARIAL_BIDI_MASKED = "تقرير_?????gnp.py"


def _join_plurals(*forms: str) -> str:
    """Join gettext plural forms with the NUL separator."""
    return "\x00".join(forms)


_RTL_STUB_CATALOGS: dict[str, dict[str, str]] = {
    "ar": {
        "": (
            "Content-Type: text/plain; charset=UTF-8\n"
            "Language: ar\n"
            "Plural-Forms: nplurals=6; plural=(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : "
            "n%100>=3 && n%100<=10 ? 3 : n%100>=11 && n%100<=99 ? 4 : 5);\n"
        ),
        "findfmt Files": "ملفات findfmt",
        "Path": "المسار",
        "Tags": "الوسوم",
        "MIME Type": "نوع MIME",
        "Size": "الحجم",
        "Executable": "قابل للتنفيذ",
        "Symlink": "رابط رمزي",
        "Shebang": "الشيباغ",
        "User": "المستخدم",
        "Group": "المجموعة",
        "Directory Tree": "شجرة المجلدات",
        "B": "ب",
        "--- findfmt summary ---": "--- ملخص findfmt ---",
        "Total size:": "الحجم الإجمالي:",
        "Top tags:": "أكثر الوسوم:",
        "Matched file:\x00Matched files:": _join_plurals(
            "لا ملفات مطابقة:",
            "ملف مطابق:",
            "ملفان مطابقان:",
            "ملفات مطابقة:",
            "ملفاً مطابقاً:",
            "ملف مطابق:",
        ),
    },
    "ur": {
        "": (
            "Content-Type: text/plain; charset=UTF-8\n"
            "Language: ur\n"
            "Plural-Forms: nplurals=2; plural=(n != 1);\n"
        ),
        "findfmt Files": "findfmt فائلیں",
        "Path": "راستہ",
        "Tags": "ٹیگز",
        "MIME Type": "MIME قسم",
        "Size": "حجم",
        "Executable": "قابلِ عمل",
        "Symlink": "علامتی لنک",
        "Shebang": "شی بینگ",
        "User": "صارف",
        "Group": "گروپ",
        "Directory Tree": "ڈائریکٹری درخت",
        "B": "ب",
        "--- findfmt summary ---": "--- findfmt خلاصہ ---",
        "Total size:": "کل حجم:",
        "Top tags:": "اہم ٹیگز:",
        "Matched file:\x00Matched files:": _join_plurals("مماثل فائل:", "مماثل فائلیں:"),
    },
    "fa": {
        "": (
            "Content-Type: text/plain; charset=UTF-8\n"
            "Language: fa\n"
            "Plural-Forms: nplurals=2; plural=(n > 1);\n"
        ),
        "findfmt Files": "فهرست findfmt",
        "Path": "مسیر",
        "Tags": "برچسب",
        "MIME Type": "نوع MIME",
        "Size": "اندازه",
        "Executable": "اجرایی",
        "Symlink": "پیوند نمادین",
        "Shebang": "شیبنگ",
        "User": "کاربر",
        "Group": "گروه",
        "Directory Tree": "درخت پوشه",
        "B": "ب",
        "--- findfmt summary ---": "--- خلاصه findfmt ---",
        "Total size:": "اندازه کل:",
        "Top tags:": "برچسب برتر:",
        "Matched file:\x00Matched files:": _join_plurals("پرونده مطابق:", "پرونده های مطابق:"),
    },
    "he": {
        "": (
            "Content-Type: text/plain; charset=UTF-8\n"
            "Language: he\n"
            "Plural-Forms: nplurals=3; plural=(n == 1 ? 0 : n == 2 ? 1 : 2);\n"
        ),
        "findfmt Files": "קובצי findfmt",
        "Path": "נתיב",
        "Tags": "תגיות",
        "MIME Type": "סוג MIME",
        "Size": "גודל",
        "Executable": "בר-הרצה",
        "Symlink": "קישור סמלי",
        "Shebang": "שורה ראשונה",
        "User": "משתמש",
        "Group": "קבוצה",
        "Directory Tree": "עץ תיקיות",
        "B": "ב",
        "--- findfmt summary ---": "--- סיכום findfmt ---",
        "Total size:": "גודל כולל:",
        "Top tags:": "תגיות מובילות:",
        "Matched file:\x00Matched files:": _join_plurals(
            "קובץ תואם:",
            "שני קבצים תואמים:",
            "קבצים תואמים:",
        ),
    },
}


def build_rtl_stub_localedir(base_dir: Path) -> Path:
    """Compile deterministic stub .mo catalogs for ar, ur, fa, and he under base_dir."""
    for loc, entries in _RTL_STUB_CATALOGS.items():
        mo_dir = base_dir / loc / "LC_MESSAGES"
        mo_dir.mkdir(parents=True, exist_ok=True)
        (mo_dir / "findfmt.mo").write_bytes(_generate_mo_bytes(entries))

    return base_dir


def build_rtl_fixture_files(*, include_adversarial: bool = False) -> list[FileInfo]:
    """Build deterministic in-memory mixed RTL/LTR FileInfo fixtures with combining marks."""
    specs = [
        (
            "دليل_عربي",
            "مَرْحَبًا.py",
            frozenset({"python", "text"}),
            "text/x-python",
            256,
            "أحمد",
            "فريق",
            True,
            "#!/usr/bin/env python3",
        ),
        (
            "پاکِسْتان",
            "رِپوْرْٹ.txt",
            frozenset({"text"}),
            "text/plain",
            128,
            "علی",
            "گروپ",
            False,
            None,
        ),
        (
            "فارسی",
            "گُزارِش.json",
            frozenset({"json", "text"}),
            "application/json",
            64,
            "سارا",
            "تیم",
            False,
            None,
        ),
        (
            "תיקייה",
            "שָׁלוֹם.md",
            frozenset({"markdown", "text"}),
            "text/markdown",
            320,
            "דניאל",
            "צוות",
            False,
            None,
        ),
        (
            "src",
            "cli_--format_2026.py",
            frozenset({"python", "text"}),
            "text/x-python",
            512,
            "alice",
            "dev",
            True,
            "#!/usr/bin/env python3",
        ),
    ]
    files = [
        FileInfo(
            path=Path(folder) / fname,
            relative_path=Path(folder) / fname,
            tags=tags,
            mime_type=mime,
            size_bytes=size,
            owner_user=user,
            owner_group=group,
            is_executable=is_exec,
            shebang=shebang,
        )
        for folder, fname, tags, mime, size, user, group, is_exec, shebang in specs
    ]
    if include_adversarial:
        files.append(
            FileInfo(
                path=Path("دليل_عربي") / ADVERSARIAL_BIDI_FILENAME,
                relative_path=Path("دليل_عربي") / ADVERSARIAL_BIDI_FILENAME,
                tags=frozenset({"python"}),
                mime_type="text/x-python",
                size_bytes=96,
                owner_user="أحمد",
                owner_group="فريق",
            ),
        )

    return files


def normalize_sep(text: str) -> str:
    """Normalize platform path separators to POSIX '/' for cross-OS snapshot comparison."""
    return text.replace("\\", "/") if os.sep == "\\" else text


def render_rtl_snapshot_bundle(
    locale_code: str,
    localedir: Path,
    files: list[FileInfo],
) -> dict[str, str]:
    """Render deterministic table, tree, text, and html snapshots under a stub RTL locale."""
    with override_locale(locale_code, localedir=localedir):
        table_out = RichTableFormatter(
            console_width=130,
            force_color=False,
            show_user=True,
            show_size=True,
            table_style="rounded",
        ).format(files)
        tree_out = RichTreeFormatter(
            console_width=120,
            force_color=False,
            show_user=True,
            show_size=True,
        ).format(files)
        text_out = TextFormatter(
            show_tags=True,
            show_user=True,
            show_size=True,
        ).format(files)
        html_out = HtmlFormatter(
            base_href="https://example.com/repo",
            show_user=True,
            show_size=True,
        ).format(files)

    return {
        "table": normalize_sep(table_out),
        "tree": normalize_sep(tree_out),
        "text": normalize_sep(text_out),
        "html": html_out,
    }


def _load_snapshots() -> dict[str, dict[str, str]]:
    """Load checked-in golden RTL snapshots from tests/fixtures/rtl_snapshots.json."""
    raw: Any = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    return {str(k): {str(fk): str(fv) for fk, fv in v.items()} for k, v in raw.items()}


@pytest.mark.parametrize("locale_code", RTL_SNAPSHOT_LOCALES)
def test_rtl_formatter_snapshots_match_golden_fixture(tmp_path: Path, locale_code: str) -> None:
    """Verify table, tree, text, and html outputs match checked-in RTL snapshots for ar/ur/fa/he."""
    localedir = build_rtl_stub_localedir(tmp_path)
    files = build_rtl_fixture_files(include_adversarial=False)
    expected = _load_snapshots()[locale_code]
    actual = render_rtl_snapshot_bundle(locale_code, localedir, files)

    assert actual["table"] == expected["table"]
    assert actual["tree"] == expected["tree"]
    assert actual["text"] == expected["text"]
    assert actual["html"] == expected["html"]


@pytest.mark.parametrize("locale_code", RTL_SNAPSHOT_LOCALES)
def test_rtl_formatter_streaming_matches_format_snapshots(tmp_path: Path, locale_code: str) -> None:
    """Verify stream() produces identical RTL output to format() across all four formatters."""
    localedir = build_rtl_stub_localedir(tmp_path)
    files = build_rtl_fixture_files(include_adversarial=False)
    expected = _load_snapshots()[locale_code]

    with override_locale(locale_code, localedir=localedir):
        formatters = {
            "table": RichTableFormatter(
                console_width=130,
                force_color=False,
                show_user=True,
                show_size=True,
                table_style="rounded",
            ),
            "tree": RichTreeFormatter(
                console_width=120,
                force_color=False,
                show_user=True,
                show_size=True,
            ),
            "text": TextFormatter(show_tags=True, show_user=True, show_size=True),
            "html": HtmlFormatter(
                base_href="https://example.com/repo",
                show_user=True,
                show_size=True,
            ),
        }
        for key, formatter in formatters.items():
            buf = io.StringIO()
            formatter.stream(files, buf)
            assert normalize_sep(buf.getvalue()) == expected[key]
