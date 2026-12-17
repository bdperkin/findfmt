"""TOML configuration formatting and template generation for findfmt (#310)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import TYPE_CHECKING, Any

from findfmt.cli._config_reference_sections import (
    REFERENCE_SECTIONS as _REFERENCE_SECTIONS,
)
from findfmt.exceptions import _sanitize_diagnostic_text
from findfmt.i18n import N_, _

if TYPE_CHECKING:
    from collections.abc import Mapping

__all__ = [
    "format_config_dump",
    "generate_reference_config",
    "generate_sample_config",
]
_PROVENANCE_DISPLAY_LABELS: dict[str, str] = {
    "cli": N_("cli"),
    "config": N_("config"),
    "default": N_("default"),
    "env": N_("env"),
    "project config": N_("project config"),
    "user config": N_("user config"),
}


def _localize_provenance_label(raw_source: str) -> str:
    """Return a localized display comment for known configuration provenance tokens."""
    template = _PROVENANCE_DISPLAY_LABELS.get(raw_source)
    return _(template) if template is not None else raw_source


def _format_toml_value(val: object) -> str:
    """Format a Python value as a TOML scalar or list string."""
    if isinstance(val, bool):
        return "true" if val else "false"

    if isinstance(val, (int, float)):
        return str(val)

    if isinstance(val, list):
        items = ", ".join(
            (json.dumps(str(x), ensure_ascii=False) if isinstance(x, (str, Path)) else str(x)) for x in val
        )
        return f"[{items}]"

    return json.dumps(str(val), ensure_ascii=False)


def format_config_dump(
    path: Path | None,
    config_dict: dict[str, Any],
    sources: Mapping[str, str] | None = None,
) -> str:
    """Format active configuration settings and value provenance for diagnostic display.

    Args:
        path: Path of the active configuration file or None.
        config_dict: Dictionary of active configuration key-value pairs.
        sources: Optional mapping of configuration keys to provenance labels.

    Returns:
        Formatted multi-line diagnostic string ending in a newline.
    """
    active_label = _sanitize_diagnostic_text(str(path)) if path is not None else _("(none)")
    if not config_dict:
        return (
            _("Active configuration: {path} (using built-in defaults)").format(
                path=active_label,
            )
            + "\n"
        )

    fallback_source = "config" if path is not None else "default"
    source_map = sources if sources is not None else {}
    lines = [
        _("Active configuration: {path}").format(path=active_label),
        "",
        "[tool.findfmt]",
    ]
    for key in sorted(config_dict):
        safe_key = _sanitize_diagnostic_text(str(key))
        val_str = _sanitize_diagnostic_text(_format_toml_value(config_dict[key]))
        raw_source = str(source_map.get(key, fallback_source))
        source_label = _sanitize_diagnostic_text(_localize_provenance_label(raw_source))
        lines.append(f"{safe_key} = {val_str}  # {source_label}")

    return "\n".join(lines) + "\n"


def generate_sample_config() -> str:
    """Return a practical sample TOML configuration showcasing popular options."""
    header_lines = _(
        "Sample findfmt configuration (save to ~/.config/findfmt/config.toml\n"
        "or .findfmt.toml, or copy [tool.findfmt] into pyproject.toml).",
    ).splitlines()
    header = "\n".join(f"# {line}" for line in header_lines)
    return (
        f"{header}\n\n"
        "[tool.findfmt]\n"
        'format = "table"\n'
        'table_style = "rounded"\n'
        'color = "auto"\n'
        'pager = "auto"\n'
        "hyperlink = true\n"
        "summary = true\n"
        "dirs_first = true\n"
        "dirs_only = false\n"
        "hidden = false\n"
        "ignore = true\n"
    )


def generate_reference_config() -> str:
    """Generate the comprehensive, annotated reference TOML configuration."""
    lines: list[str] = [
        "# =============================================================================",
        f"# {_('findfmt Annotated Reference Configuration')}",
        "#",
        f"# {_('Generate with: findfmt --generate-config > ~/.config/findfmt/config.toml')}",
        f"# {_('Precedence:    user < project < wrapper < env < CLI')}",
        f"# {_('All default entries below are commented out; uncomment to customize.')}",
        "# =============================================================================",
        "",
        "[tool.findfmt]",
    ]
    for section_title, entries in _REFERENCE_SECTIONS:
        lines.extend(
            [
                "",
                "# -----------------------------------------------------------------------------",
                f"# {_(section_title)}",
                "# -----------------------------------------------------------------------------",
            ],
        )
        for key, default_val, example_when_none, description in entries:
            lines.append(f"\n# {_(description)}")
            if default_val is None:
                lines.append(f"# {key} = {example_when_none}")
            else:
                lines.append(f"# {key} = {_format_toml_value(default_val)}")

    return "\n".join(lines) + "\n"
