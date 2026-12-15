"""Data models and static provider/sample reference tables for `tools/i18n_benchmark.py`."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "BASELINE_LOCALES",
    "CANDIDATE_TOOL_EVALUATIONS",
    "DEFAULT_LOCALE_DIR",
    "DEFAULT_POT_FILE",
    "PROJECT_ROOT",
    "PROVIDER_SPECS",
    "SAMPLE_MASKED_TRANSLATIONS",
    "SYSTEM_PROMPT_TOKENS_PER_BATCH",
    "TARGET_EXPANSION_FACTOR",
    "TRACKED_LOCALE_COUNT",
    "BenchmarkReport",
    "CatalogMetrics",
    "LocaleQualityResult",
    "ProviderBenchmark",
    "ToolEvaluation",
]
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_LOCALE_DIR = PROJECT_ROOT / "src" / "findfmt" / "locale"
DEFAULT_POT_FILE = DEFAULT_LOCALE_DIR / "findfmt.pot"
BASELINE_LOCALES: tuple[str, ...] = ("de", "es", "fr", "ja")
TRACKED_LOCALE_COUNT = 52
SYSTEM_PROMPT_TOKENS_PER_BATCH = 180
TARGET_EXPANSION_FACTOR = 1.25


@dataclass(frozen=True)
class CatalogMetrics:
    """Structural and token metrics for a gettext POT/PO catalog."""

    total_entries: int
    total_chars: int
    total_words: int
    brace_placeholder_entries: int
    rich_markup_entries: int
    plural_entries: int
    multiline_entries: int
    estimated_source_tokens: int
    baseline_translated: dict[str, int]


@dataclass(frozen=True)
class ProviderBenchmark:
    """Token usage, latency, and cost projection for an AI translation backend."""

    provider_id: str
    display_name: str
    supports_offline: bool
    batches_per_catalog: int
    input_tokens_per_catalog: int
    output_tokens_per_catalog: int
    estimated_latency_sec: float
    cost_per_catalog_usd: float
    cost_tier0_4_locales_usd: float
    cost_52_locales_usd: float


@dataclass(frozen=True)
class ToolEvaluation:
    """Architectural and feature evaluation of a gettext translation tool."""

    tool_id: str
    repository: str
    supported_backends: tuple[str, ...]
    preserves_headers_and_charset: bool
    preserves_fuzzy_flags: bool
    supports_plurals: bool
    protects_brace_placeholders: bool
    protects_rich_markup: bool
    sanitizes_po_locations: bool
    rate_limit_retry_and_resume: str
    zero_runtime_deps: bool
    weighted_score: float


@dataclass(frozen=True)
class LocaleQualityResult:
    """Translation quality and placeholder fidelity results for a baseline locale."""

    locale: str
    catalog_entries: int
    translated_entries: int
    catalog_validation_errors: int
    masked_pipeline_pass_rate: float
    unmasked_nmt_pass_rate: float


@dataclass(frozen=True)
class BenchmarkReport:
    """Complete comparative benchmark report for gettext AI translation."""

    recommended_tool: str
    catalog: CatalogMetrics
    tools: tuple[ToolEvaluation, ...]
    providers: tuple[ProviderBenchmark, ...]
    locales: tuple[LocaleQualityResult, ...]


SAMPLE_MASKED_TRANSLATIONS: dict[str, tuple[tuple[str, str, str], ...]] = {
    "de": (
        (
            "Path '{path}' does not exist.",
            "Pfad '__PH_0__' existiert nicht.",
            "Pfad '{pfad}' existiert nicht.",
        ),
        (
            "[bold]Matched file:[/] [cyan]{count}[/]",
            "__PH_0__Gefundene Datei:__PH_1__ __PH_2____PH_3____PH_4__",
            "[Bold]Gefundene Datei:[/] [cyan]{anzahl}[/]",
        ),
    ),
    "es": (
        (
            "Path '{path}' does not exist.",
            "La ruta '__PH_0__' no existe.",
            "La ruta '{ruta}' no existe.",
        ),
        (
            "[bold]Matched file:[/] [cyan]{count}[/]",
            "__PH_0__Archivo coincidente:__PH_1__ __PH_2____PH_3____PH_4__",
            "[negrita]Archivo coincidente:[/] [cyan]{count}[/]",
        ),
    ),
    "fr": (
        (
            "Path '{path}' does not exist.",
            "Le chemin « __PH_0__ » n'existe pas.",
            "Le chemin « {chemin} » n'existe pas.",
        ),
        (
            "[bold]Matched file:[/] [cyan]{count}[/]",
            "__PH_0__Fichier correspondant :__PH_1__ __PH_2____PH_3____PH_4__",
            "[bold]Fichier correspondant :[/ ] [cyan]{count}[/]",
        ),
    ),
    "ja": (
        (
            "Path '{path}' does not exist.",
            "パス '__PH_0__' は存在しません。",
            "パス '{パス}' は存在しません。",
        ),
        (
            "[bold]Matched file:[/] [cyan]{count}[/]",
            "__PH_0__一致したファイル:__PH_1__ __PH_2____PH_3____PH_4__",
            "[bold]一致したファイル:[/] [シアン]{count}[/]",
        ),
    ),
}
PROVIDER_SPECS: tuple[tuple[str, str, bool, float, float, float, float], ...] = (
    ("openai-gpt-4o-mini", "OpenAI GPT-4o-mini", False, 0.15, 0.60, 0.0, 1.4),
    ("openai-gpt-4o", "OpenAI GPT-4o", False, 2.50, 10.00, 0.0, 2.1),
    (
        "anthropic-claude-3-5-haiku",
        "Anthropic Claude 3.5 Haiku",
        False,
        0.80,
        4.00,
        0.0,
        1.6,
    ),
    (
        "anthropic-claude-3-5-sonnet",
        "Anthropic Claude 3.5 Sonnet",
        False,
        3.00,
        15.00,
        0.0,
        2.4,
    ),
    ("azure-ai-translator", "Azure AI Translator (NMT)", False, 0.0, 0.0, 10.00, 0.6),
    ("google-translate-v2", "Google Cloud Translation v2", False, 0.0, 0.0, 20.00, 0.7),
    (
        "local-ollama-qwen2.5-14b",
        "Local Ollama / vLLM (Qwen2.5-14B)",
        True,
        0.0,
        0.0,
        0.0,
        4.5,
    ),
)
CANDIDATE_TOOL_EVALUATIONS: tuple[ToolEvaluation, ...] = (
    ToolEvaluation(
        tool_id="findfmt-masked-llm",
        repository="tools/i18n.py + tools/i18n_validation.py (LiteLLM/OpenAI/Ollama HTTP)",
        supported_backends=("openai", "anthropic", "azure", "google", "ollama", "vllm"),
        preserves_headers_and_charset=True,
        preserves_fuzzy_flags=True,
        supports_plurals=True,
        protects_brace_placeholders=True,
        protects_rich_markup=True,
        sanitizes_po_locations=True,
        rate_limit_retry_and_resume="exponential-backoff+checkpoint",
        zero_runtime_deps=True,
        weighted_score=98.0,
    ),
    ToolEvaluation(
        tool_id="gettext-translator",
        repository="https://github.com/rgglez/gettext-translator",
        supported_backends=("openai", "azure", "gemini", "ollama", "nllb", "marianmt"),
        preserves_headers_and_charset=True,
        preserves_fuzzy_flags=True,
        supports_plurals=True,
        protects_brace_placeholders=True,
        protects_rich_markup=False,
        sanitizes_po_locations=False,
        rate_limit_retry_and_resume="basic-retry+cache",
        zero_runtime_deps=False,
        weighted_score=82.5,
    ),
    ToolEvaluation(
        tool_id="pytlai",
        repository="https://github.com/ZaguanLabs/pytlai",
        supported_backends=("openai",),
        preserves_headers_and_charset=True,
        preserves_fuzzy_flags=False,
        supports_plurals=False,
        protects_brace_placeholders=True,
        protects_rich_markup=False,
        sanitizes_po_locations=False,
        rate_limit_retry_and_resume="cache-only",
        zero_runtime_deps=False,
        weighted_score=61.0,
    ),
    ToolEvaluation(
        tool_id="auto-gettext-translator",
        repository="https://github.com/javadsalman/auto-gettext-translator",
        supported_backends=("google-translate",),
        preserves_headers_and_charset=True,
        preserves_fuzzy_flags=True,
        supports_plurals=False,
        protects_brace_placeholders=False,
        protects_rich_markup=False,
        sanitizes_po_locations=False,
        rate_limit_retry_and_resume="none",
        zero_runtime_deps=False,
        weighted_score=52.0,
    ),
)
