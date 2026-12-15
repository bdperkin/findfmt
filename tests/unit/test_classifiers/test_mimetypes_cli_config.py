"""CLI, configuration, and `--from-file` / `--offline` tests for `--classifier` (#112)."""

from __future__ import annotations

import json
import mimetypes
import stat
from pathlib import Path
from typing import Any, cast

import pytest
from typer.testing import CliRunner

from findfmt import (
    ClassificationOutcome,
    ClassifierContext,
    TraversalConfig,
    clear_classifiers,
    register_classifier,
)
from findfmt.classifiers.mimetypes_backend import classify_virtual_entry
from findfmt.cli import app
from findfmt.cli.entrypoints import main_findfilefmt
from findfmt.core import find_files
from findfmt.parsers.engine import classify_file_offline


@pytest.fixture(autouse=True)
def _clean_registry(monkeypatch: pytest.MonkeyPatch) -> object:
    """Ensure Tier 4 custom registry and `.py` MIME mapping are deterministic per test."""
    clear_classifiers()
    mimetypes.guess_type("warmup.txt")
    db = getattr(mimetypes, "_db", None)
    strict_map = db.types_map[1] if db is not None else None
    if isinstance(strict_map, dict):
        monkeypatch.setitem(strict_map, ".py", "text/x-python")

    yield
    clear_classifiers()


def test_cli_classifier_flag_chains_and_wrapper_integration(tmp_path: Path) -> None:
    """Verify `--classifier` CLI flag, comma/repeated chains, wrapper parsing, and error exit 2."""
    runner = CliRunner()
    py_file = tmp_path / "mod.py"
    py_file.write_text("x = 1\n", encoding="utf-8")
    sh_no_ext = tmp_path / "run_job"
    sh_no_ext.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    sh_no_ext.chmod(sh_no_ext.stat().st_mode | stat.S_IXUSR)
    # Standalone --classifier mimetypes omits identify-only 'python' and 'shell' tags
    res_mime = runner.invoke(
        app,
        ["--no-config", "--classifier", "mimetypes", "-f", "json", str(tmp_path)],
    )
    assert res_mime.exit_code == 0
    by_name = {Path(item["path"]).name: item for item in json.loads(res_mime.stdout)}
    assert "python" not in by_name["mod.py"]["tags"]
    assert "text" in by_name["mod.py"]["tags"]
    assert by_name["run_job"]["mime_type"] is None
    assert by_name["run_job"]["shebang"] is None
    # Comma-separated and repeated --classifier flags chain mimetypes -> identify
    for chain_args in (
        ["--classifier", "mimetypes,identify"],
        ["--classifier", "mimetypes", "--classifier", "identify"],
    ):
        res_chain = runner.invoke(
            app,
            ["--no-config", *chain_args, "-f", "json", str(tmp_path)],
        )
        assert res_chain.exit_code == 0
        chained = {Path(item["path"]).name: item for item in json.loads(res_chain.stdout)}
        assert "python" not in chained["mod.py"]["tags"]
        assert "shell" in chained["run_job"]["tags"]
        assert chained["run_job"]["shebang"] == "#!/bin/sh"
    # Unknown classifier exits with code 2 and descriptive diagnostic
    res_bad = runner.invoke(
        app,
        ["--no-config", "--classifier", "nonexistent", str(tmp_path)],
    )
    assert res_bad.exit_code == 2
    # findfilefmt wrapper consumes `--classifier mimetypes` value without eating positional TAG
    code = main_findfilefmt(
        ["--no-config", "--classifier", "mimetypes", "text", str(tmp_path)],
    )
    assert code == 0


def test_toml_and_env_classifier_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `classifier` / `classifiers` in TOML, `FINDFMT_CLASSIFIER`, and `--show-config`."""
    runner = CliRunner()
    (tmp_path / "sample.py").write_text("y = 2\n", encoding="utf-8")
    cfg_toml = tmp_path / "custom.toml"
    cfg_toml.write_text('classifier = ["mimetypes", "identify"]\n', encoding="utf-8")
    res_toml = runner.invoke(app, ["--config", str(cfg_toml), "--show-config"])
    assert res_toml.exit_code == 0
    assert 'classifier = ["mimetypes", "identify"]' in res_toml.stdout
    # Alias `classifiers` accepted as scalar string
    alias_toml = tmp_path / "alias.toml"
    alias_toml.write_text('classifiers = "mimetypes"\n', encoding="utf-8")
    res_alias = runner.invoke(
        app,
        ["--config", str(alias_toml), "-f", "json", str(tmp_path)],
    )
    assert res_alias.exit_code == 0
    items = [item for item in json.loads(res_alias.stdout) if item["path"].endswith("sample.py")]
    assert len(items) == 1
    assert "python" not in items[0]["tags"]
    # Environment variable FINDFMT_CLASSIFIER overrides TOML and validates unknown engines
    monkeypatch.setenv("FINDFMT_CLASSIFIER", "mimetypes")
    res_env = runner.invoke(app, ["--no-config", "--show-config"])
    assert res_env.exit_code == 0
    assert 'classifier = ["mimetypes"]' in res_env.stdout
    monkeypatch.setenv("FINDFMT_CLASSIFIER", "invalid_engine")
    res_bad_env = runner.invoke(app, ["--no-config", str(tmp_path)])
    assert res_bad_env.exit_code == 2


def test_from_file_and_offline_virtual_classification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify `--from-file` (online & `--offline`) and `classify_virtual_entry` across chains."""
    existing = tmp_path / "real.py"
    existing.write_text("z = 3\n", encoding="utf-8")
    manifest = tmp_path / "list.txt"
    manifest.write_text(
        "real.py\nvirt.py\nvirt_no_ext\nlink.py -> real.py\n",
        encoding="utf-8",
    )
    # Online --from-file with mimetypes (hits both existing and virtual fallback branches)
    cfg_online = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(manifest),
        offline=False,
        classifiers=("mimetypes",),
    )
    online_by_rel = {f.relative_path.name: f for f in find_files(cfg_online)}
    assert "python" not in online_by_rel["real.py"].tags
    assert "text" in online_by_rel["real.py"].tags
    assert "python" not in online_by_rel["virt.py"].tags
    assert "symlink" in online_by_rel["link.py"].tags
    # Offline --from-file with ("mimetypes", "identify")
    cfg_offline = TraversalConfig(
        root_paths=(tmp_path,),
        from_file=str(manifest),
        offline=True,
        classifiers=("mimetypes", "identify"),
    )
    off_by_rel = {f.relative_path.name: f for f in find_files(cfg_offline)}
    assert "python" not in off_by_rel["virt.py"].tags

    # Direct classify_file_offline & classify_virtual_entry Tier 4 and Windows branches

    def _virt_custom(ctx: ClassifierContext) -> ClassificationOutcome | None:
        assert ctx.read_header(64) == b""
        if ctx.path.name == "custom.virt":
            return ClassificationOutcome(
                matched=True,
                tags=frozenset({"virt-tag"}),
                mime_type="text/x-virt",
            )

        return None

    register_classifier("virtcustom", _virt_custom)
    info_virt = classify_file_offline(
        Path("custom.virt"),
        relative_path=Path("custom.virt"),
        classifiers=("virtcustom",),
    )
    assert {"virt-tag", "mime:text/x-virt", "text"} <= set(info_virt.tags)
    info_cb = classify_file_offline(
        Path("custom.virt"),
        relative_path=Path("custom.virt"),
        custom_classifier=_virt_custom,
    )
    assert "virt-tag" in info_cb.tags
    info_cb_miss = classify_file_offline(
        Path("fallback.py"),
        relative_path=Path("fallback.py"),
        custom_classifier=_virt_custom,
    )
    assert "python" in info_cb_miss.tags
    register_classifier("virtnone", lambda _ctx: None)
    tags_unmatched, mime_unmatched, _, _ = classify_virtual_entry(
        Path("unmatched_no_ext"),
        classifiers=("virtnone",),
        custom_classifier=lambda _ctx: ClassificationOutcome(
            matched=False,
            tags=frozenset({"virt-marker"}),
        ),
    )
    assert mime_unmatched is None
    assert "virt-marker" in tags_unmatched
    assert tags_unmatched <= frozenset({"virt-marker", "non-executable"})
    with pytest.raises(TypeError, match="callable"):
        classify_virtual_entry(Path("a.py"), custom_classifier=cast("Any", "bad"))

    register_classifier(
        "virt_payload",
        lambda ctx: (
            ClassificationOutcome(matched=True, tags=frozenset({"virt-payload"}))
            if ctx.path.name == "payload"
            else None
        ),
    )
    payload_tags, _, _, _ = classify_virtual_entry(
        Path("payload"),
        classifiers=("identify", "virt_payload"),
    )
    assert "virt-payload" in payload_tags
    makefile_tags, _, _, _ = classify_virtual_entry(
        Path("Makefile"),
        classifiers=("identify", "virt_payload"),
    )
    assert "makefile" in makefile_tags
    assert "virt-payload" not in makefile_tags
    exe_path = Path("run.exe")
    with monkeypatch.context() as mp:
        mp.setattr("os.name", "nt")
        mp.setenv("PATHEXT", ".COM;.EXE;.BAT;.CMD")
        nt_info = classify_file_offline(
            exe_path,
            relative_path=exe_path,
            classifiers=("mimetypes",),
        )

    assert nt_info.is_executable is True
    assert nt_info.indicator == "*"
