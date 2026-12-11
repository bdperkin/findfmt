"""HTTP and mock LLM transport layer for `tools/i18n_translate.py`."""

from __future__ import annotations

import contextlib
import json
import os
import re
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from pathlib import Path

__all__ = [
    "DEFAULT_API_URLS",
    "DEFAULT_BATCH_SIZE",
    "DEFAULT_MODELS",
    "DEFAULT_TEMPERATURE",
    "SUPPORTED_BACKENDS",
    "TranslationConfig",
    "TransportFn",
    "_call_with_retry",
    "_default_transport",
    "_mock_transport",
    "_post_json",
]

SUPPORTED_BACKENDS: tuple[str, ...] = ("openai", "anthropic", "ollama", "mock")
DEFAULT_MODELS: dict[str, str] = {
    "openai": "gpt-4o-mini",
    "anthropic": "claude-3-5-haiku-latest",
    "ollama": "qwen2.5:14b",
    "mock": "mock-deterministic-v1",
}
DEFAULT_API_URLS: dict[str, str] = {
    "openai": "https://api.openai.com/v1/chat/completions",
    "anthropic": "https://api.anthropic.com/v1/messages",
    "ollama": "http://localhost:11434/api/chat",
}
DEFAULT_BATCH_SIZE = 25
DEFAULT_TEMPERATURE = 0.0
_HTTP_TOO_MANY_REQUESTS = 429
_HTTP_INTERNAL_ERROR = 500
_MOCK_PLURAL_COUNT_RE = re.compile(r"JSON array of exactly (\d+) strings")
_SINGULAR_PREFIX = "Source singular (msgid): "


@dataclass(frozen=True)
class TranslationConfig:
    """Configuration parameters for AI PO catalog translation."""

    backend: str = "openai"
    model: str | None = None
    batch_size: int = DEFAULT_BATCH_SIZE
    temperature: float = DEFAULT_TEMPERATURE
    dry_run: bool = False
    api_url: str | None = None
    api_key: str | None = None
    max_retries: int = 3
    retry_delay: float = 0.5
    transport: TransportFn | None = None
    sanitize_fn: Callable[[Path], None] | None = None

    def resolved_model(self) -> str:
        """Return explicit model name or the default model for the configured backend."""
        if self.model is not None and self.model.strip():
            return self.model.strip()

        return DEFAULT_MODELS.get(self.backend, "gpt-4o-mini")


TransportFn = Callable[[str, str, TranslationConfig], str]


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str]) -> dict[str, Any]:
    """Send an HTTP POST request with a JSON body and return the decoded JSON dictionary."""
    if not url.startswith(("https://", "http://")):
        msg = f"Unsupported URL scheme in translation endpoint: {url}"
        raise ValueError(msg)

    req_headers = {"Content-Type": "application/json", **headers}
    body_bytes = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=body_bytes, headers=req_headers, method="POST")
    with urllib.request.urlopen(req, timeout=60.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    if not isinstance(data, dict):
        msg = "Expected JSON object response from translation provider"
        raise TypeError(msg)

    return data


def _mock_transport(system_prompt: str, user_prompt: str, _config: TranslationConfig) -> str:
    """Deterministic offline transport for unit tests and local dry verification."""
    loc_match = re.search(r"locale '([^']+)'", system_prompt)
    locale = loc_match.group(1) if loc_match is not None else "xx"
    plural_match = _MOCK_PLURAL_COUNT_RE.search(user_prompt)
    if plural_match is not None:
        count = int(plural_match.group(1))
        raw_src = next(
            (
                ln.removeprefix(_SINGULAR_PREFIX).strip()
                for ln in user_prompt.splitlines()
                if ln.startswith(_SINGULAR_PREFIX)
            ),
            "",
        )
        src = raw_src.strip("'\"").replace("\\n", "\n")
        return json.dumps([f"[{locale}:{i}] {src}" for i in range(count)], ensure_ascii=False)

    start = user_prompt.find("[")
    end = user_prompt.rfind("]")
    items = json.loads(user_prompt[start : end + 1]) if 0 <= start < end else []
    return json.dumps([f"[{locale}] {item['source']}" for item in items], ensure_ascii=False)


def _call_openai(model: str, chat_msgs: list[dict[str, str]], config: TranslationConfig) -> str:
    """Execute an OpenAI-compatible chat completion call."""
    api_key = config.api_key or os.environ.get("OPENAI_API_KEY", "")
    if not api_key:
        msg = "OPENAI_API_KEY environment variable is required for 'openai' backend"
        raise RuntimeError(msg)

    url = config.api_url or os.environ.get("OPENAI_BASE_URL") or DEFAULT_API_URLS["openai"]
    body = {"model": model, "temperature": config.temperature, "messages": chat_msgs}
    resp = _post_json(url, body, {"Authorization": f"Bearer {api_key}"})
    return str(resp["choices"][0]["message"]["content"])


def _call_anthropic(
    model: str,
    system_prompt: str,
    user_prompt: str,
    config: TranslationConfig,
) -> str:
    """Execute an Anthropic Messages API completion call."""
    api_key = config.api_key or os.environ.get("ANTHROPIC_API_KEY", "")
    if not api_key:
        msg = "ANTHROPIC_API_KEY environment variable is required for 'anthropic' backend"
        raise RuntimeError(msg)

    url = config.api_url or DEFAULT_API_URLS["anthropic"]
    body = {
        "model": model,
        "max_tokens": 4096,
        "temperature": config.temperature,
        "system": system_prompt,
        "messages": [{"role": "user", "content": user_prompt}],
    }
    headers = {"x-api-key": api_key, "anthropic-version": "2023-06-01"}
    return str(_post_json(url, body, headers)["content"][0]["text"])


def _call_ollama(model: str, chat_msgs: list[dict[str, str]], config: TranslationConfig) -> str:
    """Execute an Ollama local chat completion call."""
    url = config.api_url or os.environ.get("OLLAMA_HOST") or DEFAULT_API_URLS["ollama"]
    opts = {"temperature": config.temperature}
    body = {"model": model, "stream": False, "options": opts, "messages": chat_msgs}
    return str(_post_json(url, body, {})["message"]["content"])


def _default_transport(system_prompt: str, user_prompt: str, config: TranslationConfig) -> str:
    """Execute a chat completion request against the configured LLM backend."""
    if config.backend == "mock":
        return _mock_transport(system_prompt, user_prompt, config)

    model = config.resolved_model()
    chat_msgs = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    if config.backend == "openai":
        return _call_openai(model, chat_msgs, config)

    if config.backend == "anthropic":
        return _call_anthropic(model, system_prompt, user_prompt, config)

    if config.backend == "ollama":
        return _call_ollama(model, chat_msgs, config)

    msg = f"Unsupported translation backend: {config.backend!r}"
    raise ValueError(msg)


def _call_with_retry(
    transport: TransportFn,
    sys_prompt: str,
    user_prompt: str,
    cfg: TranslationConfig,
    sleep_fn: Callable[[float], None] = time.sleep,
) -> str:
    """Invoke `transport` with exponential backoff on transient HTTP or network errors."""
    attempts = max(1, cfg.max_retries)
    attempt = 0
    while True:
        try:
            return transport(sys_prompt, user_prompt, cfg)
        except urllib.error.HTTPError as err:
            is_retryable = err.code == _HTTP_TOO_MANY_REQUESTS or err.code >= _HTTP_INTERNAL_ERROR
            if not is_retryable or attempt + 1 >= attempts:
                raise

            with contextlib.suppress(OSError):
                err.close()
        except (urllib.error.URLError, TimeoutError):
            if attempt + 1 >= attempts:
                raise

        sleep_fn(cfg.retry_delay * (2**attempt))
        attempt += 1
