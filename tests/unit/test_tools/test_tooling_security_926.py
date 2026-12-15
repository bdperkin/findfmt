"""Security regression tests for maintainer tooling hygiene (#926)."""

from __future__ import annotations

import contextlib
import http.client
import subprocess
import tomllib
import urllib.error
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
import yaml
from tools import i18n_transport
from tools.codecov_yaml_updater import (
    safe_load_unique,
    update_individual_components_yaml,
)
from tools.i18n_transport import (
    TranslationConfig,
    _default_transport,
    _open_connection,
    _post_json,
    _validate_endpoint_url,
)
from tools.sync_labels import InvalidLabelNameError, sync_labels
from tools.sync_labels import main as sync_labels_main

from tests.unit.conftest import REPO_ROOT
from tests.unit.test_tools.test_i18n_translate import (
    _DummyHTTPConnection,
    _DummyHTTPResponse,
)


def test_sync_labels_rejects_leading_hyphen_before_subprocess(tmp_path: Path) -> None:
    """Verify sync_labels rejects label names starting with '-' in both live and dry-run modes."""
    labels_file = tmp_path / "labels.yml"
    labels_file.write_text(
        '- name: "--repo=attacker/repo"\n  color: "ff0000"\n  description: "bad"\n',
        encoding="utf-8",
    )
    with (
        patch.object(subprocess, "run") as mock_run,
        pytest.raises(InvalidLabelNameError, match="must not start with '-'"),
    ):
        sync_labels(labels_file, dry_run=False)

    mock_run.assert_not_called()
    with pytest.raises(InvalidLabelNameError, match="must not start with '-'"):
        sync_labels(labels_file, dry_run=True)

    assert sync_labels_main(["--file", str(labels_file)]) == 1


def test_sync_labels_invokes_gh_for_valid_label(tmp_path: Path) -> None:
    """Verify sync_labels invokes gh label create cleanly for valid non-hyphen label names."""
    labels_file = tmp_path / "labels.yml"
    labels_file.write_text(
        '- name: "area:cli"\n  color: "#0052cc"\n  description: "CLI changes"\n',
        encoding="utf-8",
    )
    fake_proc = MagicMock(returncode=0, stderr="")
    with patch.object(subprocess, "run", return_value=fake_proc) as mock_run:
        sync_labels(labels_file, dry_run=False)

    mock_run.assert_called_once_with(
        [
            "gh",
            "label",
            "create",
            "area:cli",
            "--color",
            "0052cc",
            "--description",
            "CLI changes",
            "--force",
        ],
        capture_output=True,
        text=True,
        check=False,
    )


def test_codecov_yaml_updater_uses_explicit_safe_loader() -> None:
    """Verify yaml.compose calls pass explicit Loader=yaml.SafeLoader."""
    sample = "coverage:\n  status:\n    project: default\n"
    with patch.object(yaml, "compose", wraps=yaml.compose) as spy_compose:
        parsed = safe_load_unique(sample)
        assert isinstance(parsed, dict)
        updated = update_individual_components_yaml(
            sample,
            parsed,
            [{"component_id": "core", "name": "Core", "paths": ["src/**"]}],
        )

    assert "component_management:" in updated
    assert [call.kwargs.get("Loader") for call in spy_compose.call_args_list] == [
        yaml.SafeLoader,
        yaml.SafeLoader,
    ]


def test_pyproject_pins_hatch_vcs_and_narrows_tools_ruff_security_ignores() -> None:
    """Verify hatch-vcs has a lower bound and tools/**/* keeps high-signal Ruff S rules enabled."""
    with (REPO_ROOT / "pyproject.toml").open("rb") as fh:
        data = tomllib.load(fh)

    for section_name, deps in (
        ("build-system.requires", data["build-system"]["requires"]),
        ("dependency-groups.build", data["dependency-groups"]["build"]),
    ):
        hatch_specs = [spec for spec in deps if spec.startswith("hatch-vcs")]
        assert len(hatch_specs) == 1, f"Expected single hatch-vcs entry in {section_name}"
        assert ">=" in hatch_specs[0], f"Unbounded hatch-vcs in {section_name}: {hatch_specs[0]!r}"

    tools_ignores = set(data["tool"]["ruff"]["lint"]["per-file-ignores"]["tools/**/*"])
    assert "S" not in tools_ignores, "Broad 'S' ignore must not be enabled for tools/**/*"
    for high_signal_rule in ("S108", "S301", "S310", "S501", "S506", "S602"):
        assert high_signal_rule not in tools_ignores, f"{high_signal_rule} must remain enabled in tools/**/*"


def test_i18n_transport_security_guardrails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify URL scheme/loopback policy, redirect rejection, response byte caps, and error mapping."""
    with pytest.raises(ValueError, match="Unsupported URL scheme"):
        _post_json("ftp://example.com", {}, {})

    userinfo_url = "https://" + "alice" + ":" + "example" + "@api.openai.com/v1/chat/completions"
    with pytest.raises(ValueError, match="Userinfo credentials"):
        _post_json(userinfo_url, {}, {})

    with pytest.raises(ValueError, match="Missing host"):
        _post_json("https:///v1/chat/completions", {}, {})

    with pytest.raises(ValueError, match="HTTPS is required"):
        _post_json("http://localhost:8080/v1/chat/completions", {}, {})

    with pytest.raises(ValueError, match="loopback hosts"):
        _post_json("http://192.0.2.10:11434/api/chat", {}, {}, allow_loopback_http=True)

    with pytest.raises(ValueError, match="loopback hosts"):
        _post_json(
            "http://localhost.evil.example/api/chat",
            {},
            {},
            allow_loopback_http=True,
        )

    dummy_bearer = "placeholder"
    with pytest.raises(ValueError, match="HTTPS is required"):
        _default_transport(
            "sys",
            "usr",
            TranslationConfig(
                backend="openai",
                api_key=dummy_bearer,
                api_url="http://api.openai.com/v1",
            ),
        )

    with pytest.raises(ValueError, match="HTTPS is required"):
        _default_transport(
            "sys",
            "usr",
            TranslationConfig(
                backend="anthropic",
                api_key=dummy_bearer,
                api_url="http://api.anthropic.com/v1",
            ),
        )

    def _patch_conn(conn: _DummyHTTPConnection) -> None:
        monkeypatch.setattr(i18n_transport, "_open_connection", lambda *_a, **_k: conn)

    redir_conn = _DummyHTTPConnection(
        _DummyHTTPResponse({}, status=302, reason="Found"),
    )
    _patch_conn(redir_conn)
    with pytest.raises(ValueError, match="redirects are not permitted"):
        _post_json(
            "https://api.openai.com/v1/chat/completions",
            {},
            {"Authorization": "Bearer secret"},
        )

    assert redir_conn.closed
    err_conn = _DummyHTTPConnection(
        _DummyHTTPResponse({}, status=429, reason="Too Many Requests"),
    )
    _patch_conn(err_conn)
    with pytest.raises(urllib.error.HTTPError) as http_exc:
        _post_json("https://api.openai.com/v1/chat/completions", {}, {})

    with contextlib.closing(http_exc.value) as http_err:
        assert http_err.code == 429

    oversize_conn = _DummyHTTPConnection(_DummyHTTPResponse(None, raw_bytes=b"x" * 65))
    _patch_conn(oversize_conn)
    with pytest.raises(ValueError, match="exceeded maximum size"):
        _post_json(
            "https://api.openai.com/v1/chat/completions",
            {},
            {},
            max_response_bytes=64,
        )

    _patch_conn(_DummyHTTPConnection(exc=TimeoutError("timed out")))
    with pytest.raises(TimeoutError):
        _post_json("https://api.openai.com/v1/chat/completions", {}, {})

    _patch_conn(_DummyHTTPConnection(exc=http.client.RemoteDisconnected("closed")))
    with pytest.raises(urllib.error.URLError):
        _post_json("https://api.openai.com/v1/chat/completions", {}, {})


def test_open_connection_selects_https_and_http_clients() -> None:
    """Verify `_open_connection` constructs HTTPSConnection for https and HTTPConnection for http."""
    https_parsed = _validate_endpoint_url(
        "https://api.openai.com/v1/chat/completions",
        allow_loopback_http=False,
    )
    https_conn = _open_connection(https_parsed, timeout=5.0)
    try:
        assert isinstance(https_conn, http.client.HTTPSConnection)
    finally:
        https_conn.close()

    http_parsed = _validate_endpoint_url(
        "http://127.0.0.1:11434/api/chat",
        allow_loopback_http=True,
    )
    http_conn = _open_connection(http_parsed, timeout=5.0)
    try:
        assert type(http_conn) is http.client.HTTPConnection
    finally:
        http_conn.close()
