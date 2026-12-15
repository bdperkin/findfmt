"""Behavioral unit tests for release shell scripts and inline create-github-release steps (#807)."""

from __future__ import annotations

import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[3]


def _write_executable(path: Path, content: str) -> Path:
    """Write a POSIX shell stub and mark it executable."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return path


def _load_release_workflow() -> dict[str, Any]:
    """Parse .github/workflows/release.yml."""
    with (REPO_ROOT / ".github" / "workflows" / "release.yml").open(
        encoding="utf-8",
    ) as handle:
        data = yaml.safe_load(handle)

    assert isinstance(data, dict)
    return data


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_verify_release_tag_script_validates_version_ref_commit_changelog_and_milestone(
    tmp_path: Path,
) -> None:
    """Confirm verify_release_tag.sh enforces tag, commit SHA, CHANGELOG section, and 0 open issues."""
    script_path = REPO_ROOT / "tools" / "workflows" / "verify_release_tag.sh"
    fake_repo = tmp_path / "repo"
    (fake_repo / "tools").mkdir(parents=True)
    for helper in (
        "verify_release_version.py",
        "verify_release_repo.py",
        "release_notes.py",
    ):
        shutil.copy2(REPO_ROOT / "tools" / helper, fake_repo / "tools" / helper)

    (fake_repo / "pyproject.toml").write_text(
        '[tool.hatch]\nversion.fallback-version = "1.4.3.dev0"\n',
        encoding="utf-8",
    )
    (fake_repo / "src" / "findfmt").mkdir(parents=True)
    (fake_repo / "src" / "findfmt" / "__init__.py").write_text(
        '_FALLBACK_VERSION: str = "1.4.3.dev0"\n',
        encoding="utf-8",
    )
    (fake_repo / "CHANGELOG.md").write_text(
        "# Changelog\n\n## [1.4.3] - 2026-12-01\n\n### Fixed\n\n- Polished CI helpers.\n",
        encoding="utf-8",
    )
    git_stub = _write_executable(
        tmp_path / "git_stub",
        "#!/bin/sh\n"
        'last=""\n'
        'for arg in "$@"; do last="$arg"; done\n'
        'case "$last" in\n'
        '  HEAD) echo "${MOCK_HEAD_SHA:-deadbeef}" ;;\n'
        '  *"^{commit}") echo "${MOCK_TAG_SHA:-deadbeef}" ;;\n'
        '  *) echo "deadbeef" ;;\n'
        "esac\n",
    )
    gh_stub = _write_executable(
        tmp_path / "gh_stub",
        "#!/bin/sh\n"
        'if [ "${MOCK_GH_FAIL:-0}" = "1" ]; then\n'
        '  echo "HTTP 502 Bad Gateway" >&2\n'
        "  exit 1\n"
        "fi\n"
        'printf "%s\\n" "${MOCK_MILESTONES_JSON:-[]}"\n',
    )
    jq_stub = _write_executable(
        tmp_path / "jq_stub",
        '#!/bin/sh\nprintf "%s" "${MOCK_OPEN_ISSUES-0}"\n',
    )
    base_env = {
        **os.environ,
        "FINDFMT_REPO_ROOT": str(fake_repo),
        "PYTHON_BIN": sys.executable,
        "GIT_BIN": str(git_stub),
        "GH_BIN": str(gh_stub),
        "JQ_BIN": str(jq_stub),
        "GITHUB_REF": "refs/tags/v1.4.3",
        "GITHUB_REPOSITORY": "bdperkin/findfmt",
    }
    ok = subprocess.run(
        ["sh", str(script_path), "v1.4.3"],
        env={**base_env, "MOCK_OPEN_ISSUES": "0"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stderr
    ok_absent = subprocess.run(
        ["sh", str(script_path), "v1.4.3"],
        env={**base_env, "MOCK_OPEN_ISSUES": ""},
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok_absent.returncode == 0, ok_absent.stderr
    bad_ref = subprocess.run(
        ["sh", str(script_path), "v1.4.3"],
        env={**base_env, "GITHUB_REF": "refs/heads/main"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_ref.returncode == 1
    assert "does not match 'refs/tags/v1.4.3'" in bad_ref.stderr
    bad_sha = subprocess.run(
        ["sh", str(script_path), "v1.4.3"],
        env={**base_env, "MOCK_HEAD_SHA": "aaa111", "MOCK_TAG_SHA": "bbb222"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_sha.returncode == 1
    assert "HEAD (aaa111) does not match" in bad_sha.stderr
    open_ms = subprocess.run(
        ["sh", str(script_path), "v1.4.3"],
        env={**base_env, "MOCK_OPEN_ISSUES": "2"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert open_ms.returncode == 1
    assert "still has 2 open issue(s)" in open_ms.stderr
    gh_err = subprocess.run(
        ["sh", str(script_path), "v1.4.3"],
        env={**base_env, "MOCK_GH_FAIL": "1", "MOCK_OPEN_ISSUES": ""},
        capture_output=True,
        text=True,
        check=False,
    )
    assert gh_err.returncode == 1
    assert "HTTP 502 Bad Gateway" in gh_err.stderr


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_verify_container_image_script_checks_version_toolchains_and_rust_backend(
    tmp_path: Path,
) -> None:
    """Confirm verify_container_image.sh checks --version, leaked build tools, and active Rust backend."""
    script_path = REPO_ROOT / "tools" / "workflows" / "verify_container_image.sh"
    engine_stub = _write_executable(
        tmp_path / "docker_stub",
        "#!/bin/sh\n"
        "# args: run --rm [--entrypoint <ep>] <image> ...\n"
        "shift 2\n"
        'if [ "$1" = "--entrypoint" ]; then\n'
        '  ep="$2"\n'
        "  shift 3\n"
        '  if [ "$ep" = "sh" ]; then\n'
        '    [ "${MOCK_LEAK_TOOL:-0}" = "1" ] && exit 1\n'
        "    exit 0\n"
        "  fi\n"
        '  [ "${MOCK_INACTIVE_RUST:-0}" = "1" ] && exit 1\n'
        "  exit 0\n"
        "fi\n"
        'printf "%s\\n" "${MOCK_CONTAINER_VERSION:-findfmt 1.4.3}"\n',
    )
    ok = subprocess.run(
        ["sh", str(script_path), "findfmt:verify", "v1.4.3"],
        env={**os.environ, "CONTAINER_ENGINE": str(engine_stub)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert ok.returncode == 0, ok.stderr
    assert ok.stdout.strip() == "findfmt 1.4.3"
    bad_ver = subprocess.run(
        ["sh", str(script_path), "findfmt:verify", "v1.4.3"],
        env={
            **os.environ,
            "CONTAINER_ENGINE": str(engine_stub),
            "MOCK_CONTAINER_VERSION": "findfmt 1.4.2",
        },
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_ver.returncode == 1
    assert "expected 'findfmt 1.4.3'" in bad_ver.stderr
    leaked = subprocess.run(
        ["sh", str(script_path), "findfmt:verify", "1.4.3"],
        env={**os.environ, "CONTAINER_ENGINE": str(engine_stub), "MOCK_LEAK_TOOL": "1"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert leaked.returncode == 1
    usage_err = subprocess.run(
        ["sh", str(script_path), "findfmt:verify"],
        env={k: v for k, v in os.environ.items() if k != "RELEASE_TAG"},
        capture_output=True,
        text=True,
        check=False,
    )
    assert usage_err.returncode == 2


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX shell stub harness")
def test_create_github_release_inline_steps_preserve_no_checkout_and_behave_idempotently(
    tmp_path: Path,
) -> None:
    """Verify create-github-release sparse-checks out tools/workflows and runs finalize_github_release.sh."""
    jq_bin = shutil.which("jq")
    if jq_bin is None:
        pytest.skip("jq required to execute finalize_github_release.sh")

    job = _load_release_workflow()["jobs"]["create-github-release"]
    steps_by_name = {str(s.get("name", "")): s for s in job["steps"]}
    checkout = steps_by_name["Checkout Workflow Scripts"]
    assert checkout["with"] == {
        "ref": "${{ inputs.tag || github.ref }}",
        "fetch-depth": 1,
        "persist-credentials": False,
        "sparse-checkout": "tools/workflows",
    }
    assert steps_by_name["Delete Superseded Draft Releases"]["run"] == (
        './tools/workflows/finalize_github_release.sh delete-superseded-drafts "$RELEASE_TAG"'
    )
    assert steps_by_name["Close Release Milestone"]["run"] == (
        './tools/workflows/finalize_github_release.sh close-milestone "$RELEASE_TAG"'
    )
    script_path = REPO_ROOT / "tools" / "workflows" / "finalize_github_release.sh"
    api_log = tmp_path / "gh_api.log"
    gh_stub = _write_executable(
        tmp_path / "gh_stub",
        "#!/bin/sh\n"
        'if [ "${MOCK_GH_FAIL:-0}" = "1" ]; then exit 1; fi\n'
        'printf "%s\\n" "$*" >> "$GH_API_LOG"\n'
        'if [ "$2" = "--paginate" ]; then\n'
        '  printf "%s\\n" "${MOCK_GH_PAGINATE_JSON:-[]}"\n'
        "fi\n",
    )
    env_base = {
        **os.environ,
        "GH_BIN": str(gh_stub),
        "JQ_BIN": jq_bin,
        "GH_API_LOG": str(api_log),
        "GITHUB_REPOSITORY": "bdperkin/findfmt",
        "RELEASE_TAG": "v1.4.3",
    }
    releases_payload = (
        '[{"id": 101, "draft": true, "tag_name": "v1.4.3", "name": "v1.4.3"},'
        ' {"id": 102, "draft": false, "tag_name": "v1.4.3", "name": "v1.4.3"},'
        ' {"id": 103, "draft": true, "tag_name": "", "name": "v1.4.4"}]'
    )
    del_proc = subprocess.run(
        ["sh", str(script_path), "delete-superseded-drafts", "v1.4.3"],
        env={**env_base, "MOCK_GH_PAGINATE_JSON": releases_payload},
        capture_output=True,
        text=True,
        check=False,
    )
    assert del_proc.returncode == 0, del_proc.stderr
    calls = api_log.read_text(encoding="utf-8")
    assert "api -X DELETE repos/bdperkin/findfmt/releases/101" in calls
    assert "releases/102" not in calls
    assert "releases/103" not in calls
    for payload, expected_rc, expected_patch in (
        ("[]", 0, False),
        (
            '[{"number": 40, "title": "v1.4.3", "state": "closed", "open_issues": 0}]',
            0,
            False,
        ),
        (
            '[{"number": 40, "title": "v1.4.3", "state": "open", "open_issues": 1}]',
            1,
            False,
        ),
        (
            '[{"number": 40, "title": "v1.4.3", "state": "open", "open_issues": 0}]',
            0,
            True,
        ),
    ):
        api_log.write_text("", encoding="utf-8")
        ms_proc = subprocess.run(
            ["sh", str(script_path), "close-milestone", "v1.4.3"],
            env={**env_base, "MOCK_GH_PAGINATE_JSON": payload},
            capture_output=True,
            text=True,
            check=False,
        )
        assert ms_proc.returncode == expected_rc, (payload, ms_proc.stderr)
        patch_seen = "api -X PATCH repos/bdperkin/findfmt/milestones/40 -f state=closed" in (
            api_log.read_text(encoding="utf-8")
        )
        assert patch_seen is expected_patch

    for subcmd in ("delete-superseded-drafts", "close-milestone"):
        api_fail = subprocess.run(
            ["sh", str(script_path), subcmd, "v1.4.3"],
            env={**env_base, "MOCK_GH_FAIL": "1"},
            capture_output=True,
            text=True,
            check=False,
        )
        assert api_fail.returncode == 1

    bad_mode = subprocess.run(
        ["sh", str(script_path), "unknown"],
        env=env_base,
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad_mode.returncode == 2
