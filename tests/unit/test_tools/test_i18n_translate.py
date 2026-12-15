"""Unit tests for AI gettext translation engine and `tools/i18n.py translate` subcommand."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import urllib.error
from email.message import Message

if sys.version_info >= (3, 12):
    from typing import override
else:
    from typing_extensions import override

import pytest
from tools import i18n_transport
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


class _DummyHTTPResponse:
    """Stub for `http.client.HTTPResponse` returned by `_DummyHTTPConnection`."""

    def __init__(
        self,
        payload: object,
        *,
        status: int = 200,
        reason: str = "OK",
        raw_bytes: bytes | None = None,
    ) -> None:
        self.status = status
        self.reason = reason
        self.headers = Message()
        self._bytes = raw_bytes if raw_bytes is not None else json.dumps(payload).encode("utf-8")

    def read(self, amt: int | None = None) -> bytes:
        return self._bytes if amt is None else self._bytes[:amt]


class _DummyHTTPConnection:
    """Stub for `http.client.HTTPConnection` / `HTTPSConnection`."""

    def __init__(
        self,
        response: _DummyHTTPResponse | None = None,
        *,
        exc: BaseException | None = None,
    ) -> None:
        self._response = response
        self._exc = exc
        self.requests: list[tuple[str, str, bytes | None, dict[str, str]]] = []
        self.closed = False

    def request(
        self,
        method: str,
        url: str,
        body: bytes | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.requests.append((method, url, body, dict(headers or {})))
        if self._exc is not None:
            raise self._exc

    def getresponse(self) -> _DummyHTTPResponse:
        assert self._response is not None
        return self._response

    def close(self) -> None:
        self.closed = True


def test_config_and_po_string_formatting() -> None:
    """Verify TranslationConfig model resolution and PO string escaping/multiline formatting."""
    assert TranslationConfig(backend="openai").resolved_model() == "gpt-4o-mini"
    assert TranslationConfig(backend="anthropic").resolved_model() == "claude-3-5-haiku-latest"
    assert TranslationConfig(backend="ollama", model="llama3").resolved_model() == "llama3"
    assert escape_po_string('a\\b"c\td\re') == 'a\\\\b\\"c\\td\\re'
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
    injected = apply_header_attribution(
        header,
        'openai"\n',
        'gpt\r\n"Plural-Forms: evil\x1b[31m\\',
    )
    gen_lines = [ln for ln in injected.splitlines() if ln.startswith('"X-Generator:')]
    assert len(gen_lines) == 1
    assert "\r" not in gen_lines[0]
    assert "\x1b" not in gen_lines[0]
    assert 'openai\\"/gpt\\"Plural-Forms: evil[31m\\\\' in gen_lines[0]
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
    """Verify stdlib HTTP transport for openai, anthropic, and ollama providers (#926)."""

    def _patch_conn(conn: _DummyHTTPConnection) -> None:
        monkeypatch.setattr(i18n_transport, "_open_connection", lambda *_a, **_k: conn)

    _patch_conn(_DummyHTTPConnection(_DummyHTTPResponse(["not-dict"])))
    with pytest.raises(TypeError, match="Expected JSON object"):
        _post_json("https://api.openai.com/v1/chat/completions?v=1", {}, {})

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        _default_transport("sys", "usr", TranslationConfig(backend="openai"))

    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        _default_transport("sys", "usr", TranslationConfig(backend="anthropic"))

    oai_resp = _DummyHTTPResponse({"choices": [{"message": {"content": '["ok-oai"]'}}]})
    _patch_conn(_DummyHTTPConnection(oai_resp))
    oai_cfg = TranslationConfig(backend="openai", api_key="sk-test")
    assert _default_transport("sys", "usr", oai_cfg) == '["ok-oai"]'
    _patch_conn(
        _DummyHTTPConnection(_DummyHTTPResponse({"content": [{"text": '["ok-ant"]'}]})),
    )
    ant_cfg = TranslationConfig(backend="anthropic", api_key="ant-test")
    assert _default_transport("sys", "usr", ant_cfg) == '["ok-ant"]'
    for oll_url in (
        "http://localhost:11434/api/chat",
        "http://127.0.0.1:11434/api/chat",
        "http://[::1]:11434/api/chat",
        "http://127.0.0.2:11434/api/chat",
        "https://ollama.example.com/api/chat",
    ):
        _patch_conn(
            _DummyHTTPConnection(
                _DummyHTTPResponse({"message": {"content": '["ok-oll"]'}}),
            ),
        )
        oll_cfg = TranslationConfig(backend="ollama", api_url=oll_url)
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
