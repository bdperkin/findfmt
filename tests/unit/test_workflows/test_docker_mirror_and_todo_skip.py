"""Tests for Docker Hub registry mirror configuration and TODO.md-only PR skip logic."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.conftest import REPO_ROOT, load_repo_yaml


def _resolve_bash_executable() -> str:
    """Resolve a non-WSL bash executable, preferring Git Bash on Windows."""
    if sys.platform == "win32":
        for env_key, default_dir in (
            ("ProgramFiles", r"C:\Program Files"),
            ("ProgramW6432", r"C:\Program Files"),
        ):
            git_bash = Path(os.environ.get(env_key, default_dir)) / "Git" / "bin" / "bash.exe"
            if git_bash.is_file():
                return str(git_bash)

        pytest.skip("Git Bash not installed on this Windows host")

    resolved = shutil.which("bash")
    assert resolved is not None, "Expected bash on POSIX host"
    return resolved


def _git_env() -> dict[str, str]:
    """Return hermetic git environment isolated from host user/system config."""
    env = {
        **os.environ,
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
    }
    env.pop("GITHUB_OUTPUT", None)
    return env


def _git(repo: Path, *args: str) -> None:
    """Run a hermetic git command inside ``repo``."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        env=_git_env(),
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, f"git {args} failed:\n{proc.stdout}\n{proc.stderr}"


def _init_pr_merge_repo(tmp_path: Path, changed_files: dict[str, str]) -> Path:
    """Create a repo whose HEAD is a GitHub-style PR merge commit (HEAD^1=base, HEAD^2=pr)."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "TODO.md").write_text("# TODO\n", encoding="utf-8")
    (repo / "README.md").write_text("# README\n", encoding="utf-8")
    _git(repo, "add", "TODO.md", "README.md")
    _git(repo, "commit", "-m", "chore: initial commit")
    _git(repo, "checkout", "-b", "feature")
    for rel_path, content in changed_files.items():
        target = repo / rel_path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        _git(repo, "add", rel_path)

    _git(repo, "commit", "-m", "docs: update files")
    _git(repo, "checkout", "main")
    _git(repo, "merge", "--no-ff", "feature", "-m", "Merge PR feature into main")
    return repo


def test_workflows_wire_docker_hub_mirror_and_todo_only_skip() -> None:
    """Verify ci.yml, _ci-deps-container.yml, cflite.yml, and release.yml wire mirror.gcr.io."""
    ci_wf = load_repo_yaml(".github/workflows/ci.yml")
    qg = ci_wf["jobs"]["quality-gate"]
    assert qg["outputs"]["skip_container_smoke"] == "${{ steps.todo-only.outputs.skip_container_smoke }}"
    checkout_step = qg["steps"][0]
    assert checkout_step["with"]["fetch-depth"] == 2
    todo_step = next(s for s in qg["steps"] if s.get("id") == "todo-only")
    assert todo_step["run"] == "./tools/workflows/check_todo_only_pr.sh"
    deps_caller = ci_wf["jobs"]["deps-container"]
    assert deps_caller["with"] == {
        "skip_container_smoke": "${{ needs.quality-gate.outputs.skip_container_smoke == 'true' }}",
    }

    deps_wf = load_repo_yaml(".github/workflows/_ci-deps-container.yml")
    triggers = deps_wf.get("on", deps_wf.get(True, {}))
    skip_input = triggers["workflow_call"]["inputs"]["skip_container_smoke"]
    assert skip_input["type"] == "boolean"
    assert skip_input["default"] is False
    smoke_job = deps_wf["jobs"]["container-smoke-test"]
    assert smoke_job["if"] == "${{ !inputs.skip_container_smoke }}"
    step_names = [str(s.get("name", "")) for s in smoke_job["steps"]]
    assert "Configure Docker Hub Mirror" in step_names
    assert step_names.index("Configure Docker Hub Mirror") < step_names.index(
        "Build the Image from a Wheel and Test It",
    )

    release_wf = load_repo_yaml(".github/workflows/release.yml")
    buildx_step = next(
        s
        for s in release_wf["jobs"]["containerize"]["steps"]
        if str(s.get("uses", "")).startswith("docker/setup-buildx-action@")
    )
    buildkit_cfg = str(buildx_step.get("with", {}).get("buildkitd-config-inline", ""))
    assert '[registry."docker.io"]' in buildkit_cfg
    assert 'mirrors = ["mirror.gcr.io"]' in buildkit_cfg

    cflite_wf = load_repo_yaml(".github/workflows/cflite.yml")
    cflite_steps = cflite_wf["jobs"]["fuzzing"]["steps"]
    cflite_names = [str(s.get("name", "")) for s in cflite_steps]
    assert "Configure Docker Hub Mirror" in cflite_names
    mirror_step = next(s for s in cflite_steps if s.get("name") == "Configure Docker Hub Mirror")
    assert mirror_step["run"] == "./tools/workflows/configure_docker_mirror.sh"
    assert cflite_names.index("Configure Docker Hub Mirror") < cflite_names.index(
        "Build Fuzzers (${{ matrix.sanitizer }})",
    )
    build_step = next(s for s in cflite_steps if s.get("id") == "build")
    assert build_step["with"]["keep-unaffected-fuzz-targets"] is True


def test_configure_docker_mirror_script_merges_idempotently(tmp_path: Path) -> None:
    """Verify configure_docker_mirror.sh creates, merges, and deduplicates daemon.json cleanly."""
    if shutil.which("jq") is None:
        pytest.skip("jq not installed on this host")

    bash = _resolve_bash_executable()
    script = (REPO_ROOT / "tools" / "workflows" / "configure_docker_mirror.sh").as_posix()
    daemon_json = tmp_path / "daemon.json"

    # Creates daemon.json when absent
    proc = subprocess.run(
        [bash, script, "--daemon-json", str(daemon_json), "--no-restart"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert json.loads(daemon_json.read_text(encoding="utf-8")) == {
        "registry-mirrors": ["https://mirror.gcr.io"],
    }

    # Preserves existing keys, prepends mirror, and deduplicates on repeated runs
    daemon_json.write_text(
        json.dumps(
            {
                "log-driver": "json-file",
                "registry-mirrors": ["https://existing.example", "https://mirror.gcr.io"],
            },
        ),
        encoding="utf-8",
    )
    proc2 = subprocess.run(
        [bash, script, "--daemon-json", str(daemon_json), "--no-restart"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc2.returncode == 0, proc2.stderr
    assert json.loads(daemon_json.read_text(encoding="utf-8")) == {
        "log-driver": "json-file",
        "registry-mirrors": ["https://mirror.gcr.io", "https://existing.example"],
    }

    # Rejects unknown flags with exit code 2
    bad = subprocess.run(
        [bash, script, "--unknown-flag"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert bad.returncode == 2


@pytest.mark.parametrize(
    ("event_name", "changed_files", "expected_skip"),
    [
        ("pull_request", {"TODO.md": "# Updated\n"}, "true"),
        ("push", {"TODO.md": "# Updated\n"}, "false"),
        ("workflow_dispatch", {"TODO.md": "# Updated\n"}, "false"),
        ("pull_request", {"TODO.md": "# Updated\n", "Dockerfile": "FROM scratch\n"}, "false"),
        ("pull_request", {"README.md": "# Updated\n"}, "false"),
    ],
)
def test_check_todo_only_pr_script(
    tmp_path: Path,
    event_name: str,
    changed_files: dict[str, str],
    expected_skip: str,
) -> None:
    """Verify check_todo_only_pr.sh skips only on TODO.md-only pull_request events."""
    bash = _resolve_bash_executable()
    script = (REPO_ROOT / "tools" / "workflows" / "check_todo_only_pr.sh").as_posix()
    repo = _init_pr_merge_repo(tmp_path, changed_files)
    gh_output = tmp_path / "github_output.txt"
    env = {
        **_git_env(),
        "GITHUB_EVENT_NAME": event_name,
        "GITHUB_OUTPUT": str(gh_output),
    }
    proc = subprocess.run(
        [bash, script, str(repo)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == f"skip_container_smoke={expected_skip}"
    assert gh_output.read_text(encoding="utf-8").strip() == f"skip_container_smoke={expected_skip}"


def test_check_todo_only_pr_fails_safe_without_parent_commit(tmp_path: Path) -> None:
    """Verify check_todo_only_pr.sh returns false when HEAD^1 is unavailable (e.g. depth=1)."""
    bash = _resolve_bash_executable()
    script = (REPO_ROOT / "tools" / "workflows" / "check_todo_only_pr.sh").as_posix()
    repo = tmp_path / "shallow"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "TODO.md").write_text("# TODO\n", encoding="utf-8")
    _git(repo, "add", "TODO.md")
    _git(repo, "commit", "-m", "chore: root commit")
    gh_output = tmp_path / "shallow_output.txt"
    proc = subprocess.run(
        [bash, script, str(repo)],
        env={**_git_env(), "GITHUB_EVENT_NAME": "pull_request", "GITHUB_OUTPUT": str(gh_output)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.strip() == "skip_container_smoke=false"
    assert gh_output.read_text(encoding="utf-8").strip() == "skip_container_smoke=false"
