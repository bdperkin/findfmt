"""Tag badge formatting and color mapping for visual renderers."""

from __future__ import annotations

import functools

import rich.markup

from findfmt.utils._bidi import isolate_bidi_text
from findfmt.utils.strings import _sanitize_terminal_text

__all__ = ["TAG_COLOR_MAP", "format_tag_badge"]
TAG_COLOR_MAP: dict[str, str] = {
    "binary": "red",
    "c": "bright_cyan",
    "cpp": "blue",
    "executable": "yellow",
    "json": "cyan",
    "markdown": "bright_magenta",
    "python": "bright_blue",
    "rust": "bright_red",
    "shell": "bright_yellow",
    "text": "green",
    "yaml": "magenta",
}


@functools.lru_cache(maxsize=512)
def format_tag_badge(tag: str) -> str:
    """Render a colorful tag pill badge in Rich markup format."""
    clean_tag = _sanitize_terminal_text(tag)
    color = TAG_COLOR_MAP.get(clean_tag.lower(), "cyan")
    escaped_tag = isolate_bidi_text(rich.markup.escape(clean_tag))
    return f"[black on {color}] {escaped_tag} [/]"
