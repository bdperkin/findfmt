"""Static glossary, pluralization rule tables, and prompt data models for `tools/i18n_prompts.py`."""

from __future__ import annotations

from dataclasses import dataclass

__all__ = [
    "CLI_GLOSSARY",
    "PLURAL_RULE_SPECS",
    "GlossaryEntry",
    "PluralRuleSpec",
    "TemperatureEvaluation",
]


@dataclass(frozen=True)
class GlossaryEntry:
    """Technical terminology entry with translation directive and reference translations."""

    term: str
    category: str
    directive: str
    translations: dict[str, str]


@dataclass(frozen=True)
class PluralRuleSpec:
    """Target language gettext pluralization rule specification for ngettext prompting."""

    family: str
    nplurals: int
    plural_expr: str
    locales: tuple[str, ...]
    form_descriptions: tuple[str, ...]


@dataclass(frozen=True)
class TemperatureEvaluation:
    """Model temperature and prompt token overhead evaluation entry."""

    temperature: float
    determinism_score: float
    flag_preservation_rate: float
    glossary_adherence_rate: float
    token_overhead_per_batch: int
    recommended: bool


def _tr(de: str, es: str, fr: str, ja: str) -> dict[str, str]:
    """Build baseline locale reference dictionary."""
    return {"de": de, "es": es, "fr": fr, "ja": ja}


CLI_GLOSSARY: tuple[GlossaryEntry, ...] = (
    GlossaryEntry(
        "shebang",
        "loanword",
        "Keep 'shebang' (#!) untranslated or paired with native qualifier.",
        _tr("Shebang", "shebang", "shebang", "シェバン (shebang)"),
    ),
    GlossaryEntry(
        "MIME tag",
        "domain",
        "Keep 'MIME' uppercase; translate 'tag' using standard technical noun.",
        _tr("MIME-Tag", "etiqueta MIME", "balise MIME", "MIMEタグ"),
    ),
    GlossaryEntry(
        "POSIX",
        "loanword",
        "Keep 'POSIX' uppercase and untranslated.",
        _tr("POSIX", "POSIX", "POSIX", "POSIX"),
    ),
    GlossaryEntry(
        "regex",
        "domain",
        "Keep 'regex' or translate as standard 'regular expression'.",
        _tr(
            "regulärer Ausdruck (Regex)",
            "expresión regular (regex)",
            "expression régulière (regex)",
            "正規表現 (regex)",
        ),
    ),
    GlossaryEntry(
        "glob",
        "domain",
        "Keep 'glob' as technical pattern term or qualify as 'glob pattern'.",
        _tr("Glob-Muster", "patrón glob", "motif glob", "globパターン"),
    ),
    GlossaryEntry(
        "symlink",
        "domain",
        "Translate as 'symbolic link' using the target OS/CLI standard term.",
        _tr(
            "symbolischer Link (Symlink)",
            "enlace simbólico",
            "lien symbolique",
            "シンボリックリンク",
        ),
    ),
    GlossaryEntry(
        "traversal",
        "domain",
        "Translate as directory tree traversal / walk (never physical travel).",
        _tr(
            "Verzeichnisdurchlauf",
            "recorrido de directorios",
            "parcours de répertoires",
            "ディレクトリ走査",
        ),
    ),
    GlossaryEntry(
        "pruning",
        "domain",
        "Translate as subtree exclusion / pruning (never agricultural pruning).",
        _tr(
            "Verzeichnis-Pruning (Ausschluss)",
            "poda de subdirectorios",
            "élagage de sous-répertoires",
            "サブツリー除外 (prune)",
        ),
    ),
    GlossaryEntry(
        "hidden files",
        "domain",
        "Translate using standard OS filesystem terminology for dotfiles.",
        _tr(
            "versteckte Dateien",
            "archivos ocultos",
            "fichiers cachés",
            "隠しファイル",
        ),
    ),
    GlossaryEntry(
        "pager",
        "domain",
        "Keep 'pager' or translate as terminal output pager (e.g., less).",
        _tr(
            "Terminal-Pager",
            "paginador de terminal",
            "afficheur page par page (pager)",
            "ページャ (pager)",
        ),
    ),
)
PLURAL_RULE_SPECS: dict[str, PluralRuleSpec] = {
    "one-form": PluralRuleSpec(
        "one-form",
        1,
        "0",
        ("zh", "zh_CN", "zh_TW", "ja", "ko", "id", "ms", "vi", "th", "lo", "my", "km"),
        ("msgstr[0]: invariant form used for all counts (n >= 0)",),
    ),
    "two-form-standard": PluralRuleSpec(
        "two-form-standard",
        2,
        "(n != 1)",
        (
            "en",
            "en_GB",
            "de",
            "es",
            "it",
            "pt",
            "nl",
            "sv",
            "ur",
            "el",
            "tr",
        ),
        (
            "msgstr[0]: singular form (n == 1)",
            "msgstr[1]: plural form (n == 0 or n > 1)",
        ),
    ),
    "two-form-zero-singular": PluralRuleSpec(
        "two-form-zero-singular",
        2,
        "(n > 1)",
        ("fr", "pt_BR", "hi", "bn", "pa", "fa", "am"),
        (
            "msgstr[0]: singular form (n == 0 or n == 1)",
            "msgstr[1]: plural form (n > 1)",
        ),
    ),
    "three-form-slavic": PluralRuleSpec(
        "three-form-slavic",
        3,
        "(n%10==1 && n%100!=11 ? 0 : n%10>=2 && n%10<=4 && (n%100<10 || n%100>=20) ? 1 : 2)",
        ("ru", "uk", "be", "sr", "hr", "bs"),
        (
            "msgstr[0]: singular for counts ending in 1 (except 11: 1, 21, 31, ...)",
            "msgstr[1]: paucal (genitive singular) for counts ending in 2..4 (except 12..14)",
            "msgstr[2]: plural (genitive plural) for 0, 5..20, and all other counts",
        ),
    ),
    "three-form-polish": PluralRuleSpec(
        "three-form-polish",
        3,
        "(n==1 ? 0 : n%10>=2 && n%10<=4 && (n%100<12 || n%100>14) ? 1 : 2)",
        ("pl",),
        (
            "msgstr[0]: singular strictly for n == 1",
            "msgstr[1]: paucal for counts ending in 2..4 (except 12..14)",
            "msgstr[2]: plural for 0, 5..21, and all other counts",
        ),
    ),
    "three-form-czech": PluralRuleSpec(
        "three-form-czech",
        3,
        "(n == 1 ? 0 : n >= 2 && n <= 4 ? 1 : 2)",
        ("cs", "sk"),
        (
            "msgstr[0]: singular for n == 1",
            "msgstr[1]: few for n in 2..4",
            "msgstr[2]: other for n == 0 or n >= 5",
        ),
    ),
    "three-form-hebrew": PluralRuleSpec(
        "three-form-hebrew",
        3,
        "(n == 1 ? 0 : n == 2 ? 1 : 2)",
        ("he",),
        (
            "msgstr[0]: singular for n == 1",
            "msgstr[1]: dual for n == 2",
            "msgstr[2]: plural/other for n == 0 or n >= 3",
        ),
    ),
    "three-form-romanian": PluralRuleSpec(
        "three-form-romanian",
        3,
        "(n == 1 ? 0 : n == 0 || n != 1 && n % 100 >= 1 && n % 100 <= 19 ? 1 : 2)",
        ("ro",),
        (
            "msgstr[0]: singular for n == 1",
            "msgstr[1]: few for n == 0 or n % 100 in 1..19",
            "msgstr[2]: other for remaining counts",
        ),
    ),
    "three-form-lithuanian": PluralRuleSpec(
        "three-form-lithuanian",
        3,
        "(n % 10 == 1 && (n % 100 < 11 || n % 100 > 19) ? 0 : "
        "n % 10 >= 2 && n % 10 <= 9 && (n % 100 < 11 || n % 100 > 19) ? 1 : 2)",
        ("lt",),
        (
            "msgstr[0]: singular for counts ending in 1 (except 11..19)",
            "msgstr[1]: few for counts ending in 2..9 (except 12..19)",
            "msgstr[2]: other for 0, 10..20, and multiples of 10",
        ),
    ),
    "three-form-latvian": PluralRuleSpec(
        "three-form-latvian",
        3,
        "(n % 10 == 0 || n % 100 >= 11 && n % 100 <= 19 ? 0 : n % 10 == 1 && n % 100 != 11 ? 1 : 2)",
        ("lv",),
        (
            "msgstr[0]: zero form for multiples of 10 or 11..19",
            "msgstr[1]: singular for counts ending in 1 (except 11)",
            "msgstr[2]: plural/other for remaining counts",
        ),
    ),
    "four-form-slovenian": PluralRuleSpec(
        "four-form-slovenian",
        4,
        "(n % 100 == 1 ? 0 : n % 100 == 2 ? 1 : (n % 100 == 3 || n % 100 == 4) ? 2 : 3)",
        ("sl",),
        (
            "msgstr[0]: singular for n % 100 == 1",
            "msgstr[1]: dual for n % 100 == 2",
            "msgstr[2]: few for n % 100 in 3..4",
            "msgstr[3]: other for remaining counts",
        ),
    ),
    "six-form-arabic": PluralRuleSpec(
        "six-form-arabic",
        6,
        ("(n==0 ? 0 : n==1 ? 1 : n==2 ? 2 : n%100>=3 && n%100<=10 ? 3 : n%100>=11 && n%100<=99 ? 4 : 5)"),
        ("ar",),
        (
            "msgstr[0]: zero form (n == 0)",
            "msgstr[1]: singular form (n == 1)",
            "msgstr[2]: dual form (n == 2)",
            "msgstr[3]: few form (n % 100 in 3..10)",
            "msgstr[4]: many form (n % 100 in 11..99)",
            "msgstr[5]: other form (n >= 100 with n % 100 in 0..2)",
        ),
    ),
}
