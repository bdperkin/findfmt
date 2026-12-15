"""Deterministic adversarial fuzz and property tests for config loaders and pattern matchers (#790)."""

from __future__ import annotations

import random
import time
import warnings
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from findfmt.cli._config_trust import MAX_CONFIG_BYTES
from findfmt.cli.config_schema import ACCEPTED_CONFIG_KEYS, validate_and_convert_config
from findfmt.cli.env_config import load_env_config
from findfmt.cli.file_config import (
    load_toml_config,
    reset_active_config,
    resolve_and_load_config,
)
from findfmt.cli.main import app
from findfmt.exceptions import TraversalError
from findfmt.models import FileInfo, TraversalConfig
from findfmt.traversal.filters import matches_filter
from findfmt.traversal.patterns import (
    PatternMatcher,
    compile_pattern_spec,
    split_pattern_alternations,
)

_TOML_HOSTILE_SNIPPETS: tuple[bytes, ...] = (
    b"",
    b"\xff\xfe\x00\x01",
    b"hidden = 123\n",
    b"hidden = 'true'\n",
    b"max_depth = -1\n",
    b"max_depth = true\n",
    b"max_depth = 1.5\n",
    b"max_depth = inf\n",
    b"max_depth = nan\n",
    b"max_depth = 999999999999999999999999999999999\n",
    b"file_limit = -999\n",
    b"format = 2026-01-01\n",
    b"format = '\x1b[31minvalid'\n",
    b"tags = [1, true, { a = 1 }]\n",
    b"tags = 'python'\ntag = 'rust'\n",
    b"format = 'json'\noutput_format = 'yaml'\n",
    b"classifier = ['nonexistent_backend']\n",
    b"ignore_types = ['nonexistent_ignore']\n",
    b"gitignore_file = 42\n",
    b"ignore_files = [42]\n",
    b"color = 123\n",
    b"pager = []\n",
    b"unknown_key_\x1b[31m = true\n",
    b"[tool]\nfindfmt = 123\n",
    b"a = " + (b"[" * 400) + (b"]" * 400) + b"\n",
    b"hidden = true\n" + (b"# pad\n" * ((MAX_CONFIG_BYTES // 6) + 20)),
)
_ENV_HOSTILE_VALUES: tuple[str, ...] = (
    "",
    "   ",
    "true",
    "false",
    "maybe",
    "0",
    "-1",
    "42",
    "9" * 5000,
    "[1, 2]",
    "['python', 'rust']",
    "[" * 300 + "]" * 300,
    "[\x00]",
    "\x1b[31m\u202evalue",
    "a,b,c",
    "auto",
    "always",
    "never",
)
_GLOB_TOKENS: tuple[str, ...] = (
    "*",
    "**",
    "?",
    "/",
    "|",
    "[",
    "]",
    "[!",
    "a-z",
    "z-a",
    "a",
    "b",
    ".py",
    "\\",
    "\n",
    "\x1b",
)


def test_fuzz_toml_config_loaders_and_pyproject_sections(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Malformed, hostile-typed, deeply nested, and oversized TOML files exit cleanly with code 2."""
    rng = random.Random(790_003)
    sorted_keys = sorted(ACCEPTED_CONFIG_KEYS)
    key_choices = [*sorted_keys, "bogus_key", "tool.findfmt.bad"]
    random_tomls: list[bytes] = []
    for _ in range(40):
        key = rng.choice(key_choices)
        val = rng.choice(
            [
                "true",
                "false",
                "0",
                "-5",
                "1.25",
                "2026-05-01",
                "'ok'",
                "[1, 'x']",
                "{k = 1}",
            ],
        )
        random_tomls.append(f"{key} = {val}\n".encode())

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        for idx, payload in enumerate([*_TOML_HOSTILE_SNIPPETS, *random_tomls]):
            filename = "pyproject.toml" if idx % 3 == 0 else f"cfg_{idx}.toml"
            case_dir = tmp_path / f"case_{idx}"
            case_dir.mkdir()
            cfg_path = case_dir / filename
            cfg_path.write_bytes(payload)
            caught_exit: typer.Exit | None = None
            try:
                raw = load_toml_config(cfg_path, is_explicit=True)
                assert isinstance(raw, dict)
                if raw:
                    converted = validate_and_convert_config(raw, cfg_path)
                    assert isinstance(converted, dict)
            except typer.Exit as exc:
                caught_exit = exc

            if caught_exit is not None:
                assert caught_exit.exit_code == 2

            err = capsys.readouterr().err
            assert "\x1b" not in err


def test_fuzz_project_config_trust_boundary_and_env_permutations(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Untrusted project configs strip restricted keys and FINDFMT_* permutations never crash."""
    repo_dir = tmp_path / "untrusted_repo"
    (repo_dir / ".git").mkdir(parents=True)
    (repo_dir / ".findfmt.toml").write_text(
        'hidden = true\nfollow_symlinks = true\nallow_outside_root = true\nhtml = "javascript:alert(1)"\n',
        encoding="utf-8",
    )
    monkeypatch.delenv("FINDFMT_CONFIG", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "empty_xdg"))
    reset_active_config()
    try:
        active_path, defaults = resolve_and_load_config(cwd=repo_dir)
        assert active_path == (repo_dir / ".findfmt.toml").resolve()
        assert defaults.get("hidden") is True
        assert "follow_symlinks" not in defaults
        assert "allow_outside_root" not in defaults
        assert "html" not in defaults
    finally:
        reset_active_config()

    rng = random.Random(790_004)
    key_pool = [
        *sorted(ACCEPTED_CONFIG_KEYS),
        "",
        "UNKNOWN_KEY",
        "NO_EXTENSIONS",
        "CONFIG",
    ]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", DeprecationWarning)
        for _ in range(120):
            env_map: dict[str, str] = {}
            for _k in range(rng.randint(1, 4)):
                suffix = rng.choice(key_pool).upper()
                env_map[f"FINDFMT_{suffix}"] = rng.choice(_ENV_HOSTILE_VALUES)

            caught_exit: typer.Exit | None = None
            try:
                raw_env, converted_env = load_env_config(env_map)
                assert isinstance(raw_env, dict)
                assert isinstance(converted_env, dict)
            except typer.Exit as exc:
                caught_exit = exc

            if caught_exit is not None:
                assert caught_exit.exit_code == 2

            assert "\x1b" not in capsys.readouterr().err
    # Oversized (>1 MiB) FINDFMT_TAGS list literal is rejected with exit code 2
    with pytest.raises(typer.Exit) as oversized_exc:
        load_env_config({"FINDFMT_TAGS": "[" + ('"a",' * 300_000) + "]"})

    assert oversized_exc.value.exit_code == 2


def test_fuzz_glob_and_shebang_patterns_no_redos_or_raw_errors() -> None:
    """Adversarial -P/-I wildcards, bracket classes, and --shebang filters stay fast and safe."""
    rng = random.Random(790_005)
    pathological_patterns = [
        ("*a" * 30) + "b",
        ("a**b" * 15),
        ("?" * 80) + "z",
        "[" * 500,
        "]" * 500,
        "[z-a]",
        "[!z-a]",
        "*.py|[z-a]|*.rs",
        "[[[a-z]]]*",
        "a|b|c|" * 40,
        "a" * 5000,
        "**/**/**/**/**/foo",
        "foo\x00bar",
        "*.py\n*.rs",
    ]
    random_patterns = [
        "".join(rng.choice(_GLOB_TOKENS) for _ in range(rng.randint(1, 20))) for _ in range(120)
    ]
    probe_paths = (
        "a" * 200 + "c",
        "src/nested/deep/module_test.py",
        "weird\nname.py",
    )
    started = time.perf_counter()
    for idx, pat in enumerate([*pathological_patterns, *random_patterns]):
        parts = split_pattern_alternations(pat)
        assert isinstance(parts, list)
        ignore_case = idx % 2 == 0
        caught_err: TraversalError | None = None
        try:
            if idx < len(pathological_patterns):
                spec = compile_pattern_spec((pat,), ignore_case=ignore_case)
                if spec is not None:
                    assert isinstance(spec.match_file(probe_paths[0]), bool)

            matcher = PatternMatcher(
                include_patterns=(pat,),
                exclude_patterns=(pat,) if idx % 3 == 0 else (),
                ignore_case=ignore_case,
                match_dirs=True,
            )
            candidate = probe_paths[idx % len(probe_paths)]
            assert isinstance(matcher.matches_file(candidate), bool)
            assert isinstance(matcher.matches_dir(candidate), bool)
            assert isinstance(matcher.should_exclude(candidate, is_dir=False), bool)
        except TraversalError as err:
            caught_err = err

        if caught_err is not None:
            assert "Invalid glob pattern" in str(caught_err)
            assert "\x1b" not in str(caught_err)

    elapsed = time.perf_counter() - started
    assert elapsed < 10.0, f"Pattern fuzzing exceeded bounded runtime budget: {elapsed:.2f}s"
    # Fuzz --shebang filter matching across hostile shebang values and filter expressions
    sample = FileInfo(
        path=Path("script"),
        relative_path=Path("script"),
        tags=frozenset({"file", "text", "python"}),
        shebang="python3 -u\x1b[31m",
    )
    for expr in [
        None,
        "",
        "python",
        "python3",
        "bash",
        "[z-a]",
        "*a" * 40,
        "\x00",
        "\u202e",
    ]:
        cfg = TraversalConfig(shebang_filter=expr)
        matched = matches_filter(sample, cfg)
        assert isinstance(matched, bool)


def test_fuzz_cli_boundary_invalid_patterns_and_bad_config_exit_code_2(
    tmp_path: Path,
) -> None:
    """Invalid -P/-I patterns and malformed --config files exit cleanly with code 2 on CLI boundary."""
    runner = CliRunner()
    bad_cfg = tmp_path / "broken.toml"
    bad_cfg.write_text("hidden = [not valid toml\n", encoding="utf-8")
    res_cfg = runner.invoke(app, ["--config", str(bad_cfg), str(tmp_path)])
    assert res_cfg.exit_code == 2
    assert "Traceback" not in res_cfg.stderr
    for flag in ("-P", "-I"):
        res_pat = runner.invoke(app, ["--no-config", flag, "[z-a]", str(tmp_path)])
        assert res_pat.exit_code == 2
        assert "Traceback" not in res_pat.stderr
        assert "\x1b" not in res_pat.stderr
