"""Runtime environment inspection and backend status reporting for CLI diagnostics."""

from __future__ import annotations

import importlib
import sys
from typing import TYPE_CHECKING

from findfmt import _resolve_package_version
from findfmt.exceptions import _sanitize_diagnostic_text as sanitize_diagnostic_text
from findfmt.i18n import _

if TYPE_CHECKING:
    from collections.abc import Callable

    import typer

__all__: list[str] = []


def get_git_version() -> str | None:
    """Retrieve git executable version string if git is available.

    Returns:
        Git version string or None if git is not detected.
    """
    git_path = importlib.import_module("findfmt.utils._safe_which").safe_which("git")
    if git_path is None:
        return None

    subprocess = importlib.import_module("subprocess")
    try:
        proc = subprocess.run(
            [git_path, "--version"],
            capture_output=True,
            text=True,
            check=False,
            timeout=2.0,
        )
        if proc.returncode == 0:
            return str(proc.stdout).strip()
    except (OSError, subprocess.SubprocessError):
        pass

    return None


def _get_package_status(package_name: str, version_fn: Callable[[str], str]) -> str:
    """Return installed version string for ``package_name`` or localized 'not installed'."""
    metadata_mod = importlib.import_module("importlib.metadata")
    try:
        return version_fn(package_name)
    except metadata_mod.PackageNotFoundError:
        return _("not installed")


def _get_puremagic_status(
    version_fn: Callable[[str], str],
    python_version_fn: Callable[[], tuple[int, int]],
) -> str:
    """Return installed ``puremagic`` version, missing-extra status, or Python >=3.12 note."""
    puremagic_mod = importlib.import_module("findfmt.classifiers.puremagic_backend")
    if python_version_fn() < puremagic_mod.PUREMAGIC_MIN_PYTHON:
        return _("requires Python >={min_python}").format(min_python="3.12")

    return _get_package_status("puremagic", version_fn)


def _format_config_status(ctx: typer.Context | None) -> str:
    """Resolve and sanitize the active or invalid configuration status line value."""
    config_path = None
    config_error = False
    if ctx is not None:
        raw_obj = getattr(ctx, "obj", None)
        obj_map = raw_obj if isinstance(raw_obj, dict) else {}
        config_path = ctx.meta.get("findfmt_config_path", obj_map.get("findfmt_config_path"))
        config_error = bool(
            ctx.meta.get("findfmt_config_error", obj_map.get("findfmt_config_error", False)),
        )

    if config_path is None and not config_error:
        config_path = importlib.import_module("findfmt.cli.file_config").get_active_config_path()

    if config_error:
        return (
            _("{path} (invalid)").format(path=sanitize_diagnostic_text(str(config_path)))
            if config_path is not None
            else _("invalid")
        )

    return sanitize_diagnostic_text(str(config_path)) if config_path is not None else _("none")


def build_diagnostics_report(
    ctx: typer.Context | None,
    *,
    version_fn: Callable[[str], str],
    python_version_fn: Callable[[], tuple[int, int]],
    git_version_fn: Callable[[], str | None],
) -> str:
    """Compile the multi-line runtime environment diagnostics report."""
    platform_mod = importlib.import_module("platform")
    get_active_backend = importlib.import_module("findfmt.core").get_active_backend
    backend_diag = importlib.import_module("findfmt.cli._tree_magic_diagnostics")
    lines: list[str] = [f"findfmt {_resolve_package_version(version_fn)}"]
    py_ver = sys.version.split()[0]
    plat = platform_mod.platform()
    lines.append(f"Python: {py_ver} ({plat})")
    lines.append(_("Backend: {backend}").format(backend=get_active_backend()))
    lines.append(f"identify: {_get_package_status('identify', version_fn)}")
    lines.append(f"filetype: {_get_package_status('filetype', version_fn)}")
    lines.append(f"puremagic: {_get_puremagic_status(version_fn, python_version_fn)}")
    lines.append(f"file_format: {backend_diag.get_file_format_status_label()}")
    lines.append(
        f"mimetype_detector: {backend_diag.get_mimetype_detector_status_label()}",
    )
    lines.append(f"tree_magic: {backend_diag.get_tree_magic_status_label()}")
    lines.append(f"magika: {backend_diag.get_magika_status_label()}")
    git_ver = git_version_fn()
    lines.append(f"Git: {git_ver or _('not found')}")
    lines.append(_("Configuration: {status}").format(status=_format_config_status(ctx)))
    return "\n".join(lines) + "\n"
