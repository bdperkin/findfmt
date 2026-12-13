"""Unit tests for AI gettext translation engine and `tools/i18n.py translate` subcommand."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import urllib.error
import urllib.request
from email.message import Message
from typing import Self

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pytest
from tools.i18n_translate import (
    TranslationConfig,
    _call_with_retry,
    _default_transport,
    _extract_json_array,
    _post_json,
    _validate_and_unmask,
    apply_header_attribution,
    build_batch_user_prompt,
    escape_po_string,
    format_po_msgstr,
    is_untranslated_block,
    update_block_msgstrs,
)


class _DummyResponse:
    """Context manager stub for `urllib.request.urlopen` responses."""

    def __init__(self, payload: object) -> None:
        self._bytes = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._bytes

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_args: object) -> None:
        pass


def test_config_and_po_string_formatting() -> None:
    """Verify TranslationConfig model resolution and PO string escaping/multiline formatting."""
    assert TranslationConfig(backend="openai").resolved_model() == "gpt-4o-mini"
    assert TranslationConfig(backend="anthropic").resolved_model() == "claude-3-5-haiku-latest"
    assert TranslationConfig(backend="ollama", model="llama3").resolved_model() == "llama3"

    assert escape_po_string('a\\b"c\td') == 'a\\\\b\\"c\\td'
    assert format_po_msgstr("msgstr", "simple") == ['msgstr "simple"']
    assert format_po_msgstr("msgstr", "line1\nline2\n") == [
        'msgstr ""',
        '"line1\\n"',
        '"line2\\n"',
    ]
    assert format_po_msgstr("msgstr[0]", "line1\nline2") == [
        'msgstr[0] ""',
        '"line1\\n"',
        '"line2"',
    ]


def test_header_attribution_and_block_helpers() -> None:
    """Verify header X-Generator attribution, block msgstr replacement, and block filtering."""
    header = 'msgid ""\nmsgstr ""\n"Language: es\\n"\n"Content-Type: text/plain; charset=utf-8\\n"'
    updated = apply_header_attribution(header, "openai", "gpt-4o-mini")
    assert '"X-Generator: findfmt-i18n (openai/gpt-4o-mini)\\n"' in updated
    assert '"Content-Type: text/plain; charset=utf-8\\n"' in updated

    replaced = apply_header_attribution(updated, "anthropic", "claude-3-5-haiku-latest")
    assert replaced.count("X-Generator:") == 1
    assert '"X-Generator: findfmt-i18n (anthropic/claude-3-5-haiku-latest)\\n"' in replaced

    singular_blk = '#: src/a.py:1\nmsgid "hello"\nmsgstr ""'
    assert update_block_msgstrs(singular_blk, ("hola",), is_plural=False) == (
        '#: src/a.py:1\nmsgid "hello"\nmsgstr "hola"'
    )
    plural_blk = '#: src/a.py:2\nmsgid "one"\nmsgid_plural "many"\nmsgstr[0] ""\nmsgstr[1] ""'
    assert update_block_msgstrs(plural_blk, ("uno", "muchos"), is_plural=True) == (
        '#: src/a.py:2\nmsgid "one"\nmsgid_plural "many"\nmsgstr[0] "uno"\nmsgstr[1] "muchos"'
    )

    assert is_untranslated_block("") is None
    assert is_untranslated_block(header) is None
    assert is_untranslated_block('#~ msgid "old"\n#~ msgstr ""') is None
    assert is_untranslated_block('#, fuzzy\nmsgid "f"\nmsgstr ""') is None
    assert is_untranslated_block('msgid "done"\nmsgstr "hecho"') is None
    entry = is_untranslated_block(singular_blk)
    assert entry is not None
    assert entry.msgid == "hello"


def test_prompt_json_extraction_and_validation() -> None:
    """Verify batch prompt construction, JSON array extraction, and placeholder/flag validation."""
    prompt = build_batch_user_prompt([(0, "Hello __PH_0__")], "es")
    assert "__PH_0__" in prompt
    assert _extract_json_array('```json\n["Hola", "Mundo"]\n```') == ["Hola", "Mundo"]

    with pytest.raises(ValueError, match="not valid JSON array"):
        _extract_json_array("not json at all")

    with pytest.raises(ValueError, match="list of strings"):
        _extract_json_array("[1, 2]")

    valid = _validate_and_unmask(
        "Use --format with {name}",
        "Usar --format con __PH_0__",
        {"__PH_0__": "{name}"},
    )
    assert valid == "Usar --format con {name}"

    with pytest.raises(ValueError, match="Translation validation failed"):
        _validate_and_unmask("Use --format", "Usar --formato", {})


def test_post_json_and_provider_transports(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify stdlib HTTP transport for openai, anthropic, ollama, and error paths."""
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        _post_json("ftp://example.com", {}, {})

    monkeypatch.setattr(urllib.request, "urlopen", lambda *_a, **_k: _DummyResponse(["not-dict"]))
    with pytest.raises(TypeError, match="Expected JSON object"):
        _post_json("https://api.openai.com/v1/chat/completions", {}, {})

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        _default_transport("sys", "usr", TranslationConfig(backend="openai"))

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        _default_transport("sys", "usr", TranslationConfig(backend="anthropic"))

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_k: _DummyResponse({"choices": [{"message": {"content": '["ok-oai"]'}}]}),
    )
    oai_cfg = TranslationConfig(backend="openai", api_key="sk-test")
    assert _default_transport("sys", "usr", oai_cfg) == '["ok-oai"]'

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_k: _DummyResponse({"content": [{"text": '["ok-ant"]'}]}),
    )
    ant_cfg = TranslationConfig(backend="anthropic", api_key="ant-test")
    assert _default_transport("sys", "usr", ant_cfg) == '["ok-ant"]'

    monkeypatch.setattr(
        urllib.request,
        "urlopen",
        lambda *_a, **_k: _DummyResponse({"message": {"content": '["ok-oll"]'}}),
    )
    oll_cfg = TranslationConfig(backend="ollama")
    assert _default_transport("sys", "usr", oll_cfg) == '["ok-oll"]'

    with pytest.raises(ValueError, match="Unsupported translation backend"):
        _default_transport("sys", "usr", TranslationConfig(backend="unknown"))


def test_call_with_retry_backoff() -> None:
    """Verify exponential backoff retry on HTTP 429/5xx, URLError, and non-retryable 400."""
    sleeps: list[float] = []
    calls = 0
    url = "https://x"

    close_calls = 0
    retry_stream = io.BytesIO()

    class _BrokenCloseHTTPError(urllib.error.HTTPError):
        """HTTPError stub whose close() fails after releasing its underlying stream."""

        @override
        def close(self) -> None:
            """Release the stub stream, then raise OSError to test retry resilience."""
            nonlocal close_calls
            close_calls += 1
            super().close()
            msg = "close failed"
            raise OSError(msg)

    def _flaky_transport(_sys: str, _usr: str, _cfg: TranslationConfig) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            raise _BrokenCloseHTTPError(url, 429, "Rate limit", Message(), retry_stream)

        if calls == 2:
            raise urllib.error.URLError(TimeoutError())

        return '["recovered"]'

    cfg = TranslationConfig(backend="mock", max_retries=3, retry_delay=0.25)
    assert _call_with_retry(_flaky_transport, "s", "u", cfg, sleeps.append) == '["recovered"]'
    assert close_calls == 1
    assert retry_stream.closed
    assert sleeps == [0.25, 0.5]

    def _bad_req(_sys: str, _usr: str, _cfg: TranslationConfig) -> str:
        raise urllib.error.HTTPError(url, 400, "Bad request", Message(), io.BytesIO())

    with pytest.raises(urllib.error.HTTPError) as bad_req_exc:
        _call_with_retry(_bad_req, "s", "u", cfg, sleeps.append)

    with contextlib.closing(bad_req_exc.value) as bad_err:
        assert bad_err.code == 400

    assert sleeps == [0.25, 0.5]

    def _always_timeout(_sys: str, _usr: str, _cfg: TranslationConfig) -> str:
        raise TimeoutError

    with pytest.raises(TimeoutError):
        _call_with_retry(_always_timeout, "s", "u", cfg, sleeps.append)
