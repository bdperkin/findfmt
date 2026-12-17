"""Catalog extraction, initialization, PO location sanitization, and update helpers for `tools/i18n.py`."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

__all__ = [
    "BUGS_ADDRESS",
    "DEFAULT_DOMAIN",
    "DEFAULT_LANGUAGES",
    "DEFAULT_LOCALE_DIR",
    "DEFAULT_POT_FILE",
    "DEFAULT_SOURCE_DIR",
    "PROJECT_ROOT",
    "_get_working_dir",
    "_sanitize_and_prune_locale_pos",
    "_sanitize_po_locations",
    "_to_rel_path_str",
    "_update_catalogs_with_msgmerge",
    "extract_messages",
    "init_catalog",
    "prune_untranslated_obsolete",
    "update_catalogs",
]
DEFAULT_DOMAIN = "findfmt"
PROJECT_ROOT = Path(__file__).resolve().parent.parent
_EMPTY_MSGSTR = re.compile(r'#~ msgstr(?:\[\d+\])? ""')
DEFAULT_SOURCE_DIR = PROJECT_ROOT / "src" / "findfmt"
DEFAULT_LOCALE_DIR = PROJECT_ROOT / "src" / "findfmt" / "locale"
DEFAULT_POT_FILE = DEFAULT_LOCALE_DIR / f"{DEFAULT_DOMAIN}.pot"
BUGS_ADDRESS = "https://github.com/bdperkin/findfmt/issues"
DEFAULT_LANGUAGES = ["en", "es", "fr", "de", "ja"]


def _to_rel_path_str(path: Path, base: Path = PROJECT_ROOT) -> str:
    """Return path as a relative string if inside base, else as absolute string."""
    try:
        if path.resolve().is_relative_to(base.resolve()):
            return path.resolve().relative_to(base.resolve()).as_posix()
    except (ValueError, OSError):
        pass

    return str(path)


def _get_working_dir(*paths: Path, base: Path = PROJECT_ROOT) -> Path | None:
    """Return base as working directory if all given paths are inside base."""
    try:
        if all(p.resolve().is_relative_to(base.resolve()) for p in paths):
            return base
    except (ValueError, OSError):
        pass

    return None


def _sanitize_po_locations(file_path: Path, root: Path = PROJECT_ROOT) -> None:
    """Ensure file location comments in a PO/POT file use relative paths."""
    if not file_path.is_file():
        return

    content = file_path.read_text(encoding="utf-8")
    lines = content.splitlines(keepends=True)
    modified = False
    new_lines: list[str] = []
    res_root = str(root.resolve()).rstrip("/")
    plain_root = str(root).rstrip("/")
    prefixes = [
        f"{res_root}/",
        f"{plain_root}/",
        f"{res_root.replace('/', chr(92))}\\",
        f"{plain_root.replace('/', chr(92))}\\",
    ]
    unique_prefixes = list(dict.fromkeys(prefixes))
    pattern = re.compile(
        r"(^#: |\s)(?:[A-Za-z]:[\\/]|/)[^\s:]*?[\\/](src[\\/][^\s:]+:\d+)",
    )

    def _repl(m: re.Match[str]) -> str:
        """Normalize matched absolute source path prefixes to POSIX relative paths."""
        prefix = str(m.group(1))
        rel = str(m.group(2)).replace("\\", "/")
        return f"{prefix}{rel}"

    for line in lines:
        if line.startswith("#: "):
            new_line = line
            for prefix in unique_prefixes:
                if prefix in new_line:
                    new_line = new_line.replace(prefix, "")

            new_line = pattern.sub(_repl, new_line)
            if new_line != line:
                modified = True

            new_lines.append(new_line)
        else:
            new_lines.append(line)

    if modified:
        file_path.write_text("".join(new_lines), encoding="utf-8")


def extract_messages(
    source_dir: Path = DEFAULT_SOURCE_DIR,
    pot_file: Path = DEFAULT_POT_FILE,
    domain: str = DEFAULT_DOMAIN,
    bugs_address: str = BUGS_ADDRESS,
) -> int:
    """Extract translatable strings from source files into a POT template file."""
    pot_file.parent.mkdir(parents=True, exist_ok=True)
    sys.stdout.write(f"Extracting messages from {source_dir} -> {pot_file}\n")
    cwd = _get_working_dir(source_dir, pot_file)
    cmd_source = _to_rel_path_str(source_dir) if cwd else str(source_dir)
    cmd_pot = _to_rel_path_str(pot_file) if cwd else str(pot_file)
    pybabel_bin = shutil.which("pybabel")
    if pybabel_bin is not None:
        base_args = [
            pybabel_bin,
            "extract",
            "-k",
            "_",
            "-k",
            "N_",
            "-k",
            "ngettext:1,2",
            "--project",
            domain,
        ]
        meta_args = [
            "--version",
            "0.8.0",
            "--msgid-bugs-address",
            bugs_address,
            "-o",
            cmd_pot,
        ]
        proc = subprocess.run(
            [*base_args, *meta_args, cmd_source],
            cwd=cwd,
            check=False,
        )
        if proc.returncode == 0:
            _sanitize_po_locations(pot_file, root=PROJECT_ROOT)

        return proc.returncode

    xgettext_bin = shutil.which("xgettext")
    if xgettext_bin is not None:
        py_files = [
            _to_rel_path_str(p, PROJECT_ROOT) if cwd == PROJECT_ROOT else str(p)
            for p in sorted(source_dir.rglob("*.py"))
        ]
        xg_args = [
            xgettext_bin,
            "--language=Python",
            "--keyword=_",
            "--keyword=N_",
            "--keyword=ngettext:1,2",
        ]
        out_args = [
            f"--msgid-bugs-address={bugs_address}",
            "--from-code=UTF-8",
            "-o",
            cmd_pot,
        ]
        proc = subprocess.run([*xg_args, *out_args, *py_files], cwd=cwd, check=False)
        if proc.returncode == 0:
            _sanitize_po_locations(pot_file, root=PROJECT_ROOT)

        return proc.returncode

    sys.stderr.write("Error: Neither 'pybabel' nor 'xgettext' was found in PATH.\n")
    return 1


def init_catalog(
    locale: str,
    pot_file: Path = DEFAULT_POT_FILE,
    locale_dir: Path = DEFAULT_LOCALE_DIR,
    domain: str = DEFAULT_DOMAIN,
) -> int:
    """Initialize a new language PO catalog from a POT template."""
    if not pot_file.is_file():
        sys.stderr.write(
            f"Error: Template file {pot_file} not found. Run 'extract' first.\n",
        )
        return 1

    target_po = locale_dir / locale / "LC_MESSAGES" / f"{domain}.po"
    cwd = _get_working_dir(pot_file, locale_dir)
    cmd_pot = _to_rel_path_str(pot_file) if cwd else str(pot_file)
    cmd_locale = _to_rel_path_str(locale_dir) if cwd else str(locale_dir)
    pybabel_bin = shutil.which("pybabel")
    if pybabel_bin is not None:
        cmd = [
            pybabel_bin,
            "init",
            "-i",
            cmd_pot,
            "-d",
            cmd_locale,
            "-l",
            locale,
            "-D",
            domain,
        ]
        proc = subprocess.run(cmd, cwd=cwd, check=False)
        if proc.returncode == 0:
            _sanitize_po_locations(target_po, root=PROJECT_ROOT)

        return proc.returncode

    msginit_bin = shutil.which("msginit")
    if msginit_bin is not None:
        target_po.parent.mkdir(parents=True, exist_ok=True)
        cmd_target = _to_rel_path_str(target_po) if cwd else str(target_po)
        cmd = [
            msginit_bin,
            f"--input={cmd_pot}",
            f"--output={cmd_target}",
            f"--locale={locale}",
            "--no-translator",
        ]
        proc = subprocess.run(cmd, cwd=cwd, check=False)
        if proc.returncode == 0:
            _sanitize_po_locations(target_po, root=PROJECT_ROOT)

        return proc.returncode
    # Pure Python copy fallback
    target_po.parent.mkdir(parents=True, exist_ok=True)
    content = pot_file.read_text(encoding="utf-8")
    content = content.replace("Language: \\n", f"Language: {locale}\\n").replace(
        "Language: \n",
        f"Language: {locale}\n",
    )
    target_po.write_text(content, encoding="utf-8")
    _sanitize_po_locations(target_po, root=PROJECT_ROOT)
    sys.stdout.write(f"Created catalog {target_po} (fallback)\n")
    return 0


def prune_untranslated_obsolete(po_path: Path) -> int:
    """Drop obsolete ``#~`` entries without a translation; translated ones are kept."""
    blocks = po_path.read_text(encoding="utf-8").split("\n\n")
    kept = []
    for block in blocks:
        lines = block.strip("\n").splitlines()
        first = next(
            (i for i, line in enumerate(lines) if line.startswith("#~ msgstr")),
            None,
        )
        empty = first is not None and all(_EMPTY_MSGSTR.fullmatch(ln) for ln in lines[first:])
        if not (empty and all(line.startswith("#") for line in lines)):
            kept.append(block)

    po_path.write_text("\n\n".join(kept), encoding="utf-8")
    return len(blocks) - len(kept)


def _sanitize_and_prune_locale_pos(
    locale_dir: Path,
    domain: str,
    *,
    prune: bool = True,
) -> None:
    """Normalize relative locations and optionally prune empty obsolete entries across PO files."""
    for po_path in locale_dir.glob(f"*/LC_MESSAGES/{domain}.po"):
        _sanitize_po_locations(po_path, root=PROJECT_ROOT)
        if prune:
            prune_untranslated_obsolete(po_path)


def _update_catalogs_with_msgmerge(
    msgmerge_bin: str,
    locale_dir: Path,
    domain: str,
    cmd_pot: str,
    cwd: Path | None,
) -> int:
    """Update existing PO catalogs sequentially using GNU msgmerge."""
    for po_path in locale_dir.glob(f"*/LC_MESSAGES/{domain}.po"):
        cmd_target = _to_rel_path_str(po_path) if cwd else str(po_path)
        proc = subprocess.run(
            [msgmerge_bin, "--update", cmd_target, cmd_pot],
            cwd=cwd,
            check=False,
        )
        if proc.returncode != 0:
            return proc.returncode

        _sanitize_po_locations(po_path, root=PROJECT_ROOT)
        prune_untranslated_obsolete(po_path)

    return 0


def update_catalogs(
    pot_file: Path = DEFAULT_POT_FILE,
    locale_dir: Path = DEFAULT_LOCALE_DIR,
    domain: str = DEFAULT_DOMAIN,
) -> int:
    """Update all existing language PO catalogs from POT template."""
    if not pot_file.is_file():
        sys.stderr.write(
            f"Error: Template file {pot_file} not found. Run 'extract' first.\n",
        )
        return 1

    cwd = _get_working_dir(pot_file, locale_dir)
    cmd_pot = _to_rel_path_str(pot_file) if cwd else str(pot_file)
    cmd_locale = _to_rel_path_str(locale_dir) if cwd else str(locale_dir)
    pybabel_bin = shutil.which("pybabel")
    if pybabel_bin is not None:
        cmd = [pybabel_bin, "update", "-i", cmd_pot, "-d", cmd_locale, "-D", domain]
        proc = subprocess.run(cmd, cwd=cwd, check=False)
        if proc.returncode == 0:
            _sanitize_and_prune_locale_pos(locale_dir, domain)

        return proc.returncode

    msgmerge_bin = shutil.which("msgmerge")
    if msgmerge_bin is not None:
        return _update_catalogs_with_msgmerge(
            msgmerge_bin,
            locale_dir,
            domain,
            cmd_pot,
            cwd,
        )

    _sanitize_and_prune_locale_pos(locale_dir, domain, prune=False)
    sys.stderr.write(
        "Warning: Neither 'pybabel' nor 'msgmerge' found for catalog updates.\n",
    )
    return 0
