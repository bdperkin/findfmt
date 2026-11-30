"""Maintenance script for gettext message catalog extraction, updates, and compilation."""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from pathlib import Path

from tools.i18n_prompts import (
    CLI_GLOSSARY,
    PLURAL_RULE_SPECS,
    build_plural_prompt,
    build_system_prompt,
    extract_cli_flags,
    get_plural_rule_spec,
    parse_plural_forms_header,
    validate_cli_flags_preserved,
)
from tools.i18n_sync import (
    add_translation_cli_args,
    sync_pending_locales,
    validate_and_check_catalogs,
)
from tools.i18n_translate import (
    TranslationConfig,
    translate_catalogs,
)
from tools.i18n_validation import (
    parse_po_catalog,
    validate_catalogs,
)

try:
    from tools.hatch_build import compile_po_to_mo
except ImportError:
    try:
        from hatch_build import compile_po_to_mo  # type: ignore[no-redef] - local import fallback
    except ImportError:
        compile_po_to_mo = None  # type: ignore[assignment] - optional dependency fallback

__all__ = [
    "CLI_GLOSSARY",
    "PLURAL_RULE_SPECS",
    "build_plural_prompt",
    "build_system_prompt",
    "compile_catalogs",
    "extract_cli_flags",
    "extract_messages",
    "get_plural_rule_spec",
    "init_catalog",
    "main",
    "parse_plural_forms_header",
    "parse_po_catalog",
    "prune_untranslated_obsolete",
    "update_catalogs",
    "validate_catalogs",
    "validate_cli_flags_preserved",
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

    pattern = re.compile(r"(^#: |\s)(?:[A-Za-z]:[\\/]|/)[^\s:]*?[\\/](src[\\/][^\s:]+:\d+)")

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
        base_args = [pybabel_bin, "extract", "-k", "_", "-k", "ngettext:1,2", "--project", domain]
        meta_args = ["--version", "0.8.0", "--msgid-bugs-address", bugs_address, "-o", cmd_pot]
        proc = subprocess.run([*base_args, *meta_args, cmd_source], cwd=cwd, check=False)
        if proc.returncode == 0:
            _sanitize_po_locations(pot_file, root=PROJECT_ROOT)

        return proc.returncode

    xgettext_bin = shutil.which("xgettext")
    if xgettext_bin is not None:
        py_files = [
            _to_rel_path_str(p, PROJECT_ROOT) if cwd == PROJECT_ROOT else str(p)
            for p in sorted(source_dir.rglob("*.py"))
        ]
        xg_args = [xgettext_bin, "--language=Python", "--keyword=_", "--keyword=ngettext:1,2"]
        out_args = [f"--msgid-bugs-address={bugs_address}", "--from-code=UTF-8", "-o", cmd_pot]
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
        sys.stderr.write(f"Error: Template file {pot_file} not found. Run 'extract' first.\n")
        return 1

    target_po = locale_dir / locale / "LC_MESSAGES" / f"{domain}.po"
    cwd = _get_working_dir(pot_file, locale_dir)
    cmd_pot = _to_rel_path_str(pot_file) if cwd else str(pot_file)
    cmd_locale = _to_rel_path_str(locale_dir) if cwd else str(locale_dir)

    pybabel_bin = shutil.which("pybabel")
    if pybabel_bin is not None:
        cmd = [pybabel_bin, "init", "-i", cmd_pot, "-d", cmd_locale, "-l", locale, "-D", domain]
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
        first = next((i for i, line in enumerate(lines) if line.startswith("#~ msgstr")), None)
        empty = first is not None and all(_EMPTY_MSGSTR.fullmatch(ln) for ln in lines[first:])
        if not (empty and all(line.startswith("#") for line in lines)):
            kept.append(block)

    po_path.write_text("\n\n".join(kept), encoding="utf-8")
    return len(blocks) - len(kept)


def _sanitize_and_prune_locale_pos(locale_dir: Path, domain: str, *, prune: bool = True) -> None:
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
        proc = subprocess.run([msgmerge_bin, "--update", cmd_target, cmd_pot], cwd=cwd, check=False)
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
        sys.stderr.write(f"Error: Template file {pot_file} not found. Run 'extract' first.\n")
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
        return _update_catalogs_with_msgmerge(msgmerge_bin, locale_dir, domain, cmd_pot, cwd)

    _sanitize_and_prune_locale_pos(locale_dir, domain, prune=False)
    sys.stderr.write("Warning: Neither 'pybabel' nor 'msgmerge' found for catalog updates.\n")
    return 0


def compile_catalogs(
    locale_dir: Path = DEFAULT_LOCALE_DIR,
    domain: str = DEFAULT_DOMAIN,
) -> int:
    """Validate and compile all PO catalogs under locale_dir to binary MO catalogs."""
    if validate_and_check_catalogs(locale_dir, domain) != 0:
        return 1

    pybabel_bin = shutil.which("pybabel")
    if pybabel_bin is not None:
        cmd = [pybabel_bin, "compile", "-d", str(locale_dir), "-D", domain]
        return subprocess.run(cmd, check=False).returncode

    po_files = list(locale_dir.glob(f"*/LC_MESSAGES/{domain}.po"))
    msgfmt_bin = shutil.which("msgfmt")
    if msgfmt_bin is not None:
        codes = [
            subprocess.run(
                [msgfmt_bin, "-o", str(p.with_suffix(".mo")), str(p)],
                check=False,
            ).returncode
            for p in po_files
        ]
        return next((c for c in codes if c != 0), 0)

    if compile_po_to_mo is None:
        sys.stderr.write("Error: No suitable compiler found for catalogs.\n")
        return 1

    try:
        for po_path in po_files:
            compile_po_to_mo(po_path, po_path.with_suffix(".mo"))
    except Exception as err:  # noqa: BLE001 - CLI top-level error boundary
        sys.stderr.write(f"Error compiling catalogs: {err}\n")
        return 1

    return 0


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser for i18n management."""
    parser = argparse.ArgumentParser(
        prog="i18n.py",
        description="Extract, update, validate, and compile gettext translation catalogs.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    domain_p = argparse.ArgumentParser(add_help=False)
    domain_p.add_argument("--domain", default=DEFAULT_DOMAIN, help="Catalog domain.")

    loc_p = argparse.ArgumentParser(add_help=False)
    loc_p.add_argument("--localedir", type=Path, default=DEFAULT_LOCALE_DIR, help="Locale dir.")

    pot_p = argparse.ArgumentParser(add_help=False)
    pot_p.add_argument("--pot", type=Path, default=DEFAULT_POT_FILE, help="Input POT file.")

    sub_extract = subparsers.add_parser(
        "extract",
        parents=[domain_p],
        help="Extract translatable strings to POT file.",
    )
    sub_extract.add_argument("--source", type=Path, default=DEFAULT_SOURCE_DIR, help="Source dir.")
    sub_extract.add_argument("--output", type=Path, default=DEFAULT_POT_FILE, help="Output POT.")

    sub_init = subparsers.add_parser(
        "init",
        parents=[domain_p, pot_p, loc_p],
        help="Initialize a new locale PO catalog.",
    )
    sub_init.add_argument("locale", help="Locale code (e.g. en, es, fr, de, ja).")

    subparsers.add_parser("update", parents=[domain_p, pot_p, loc_p], help="Update PO catalogs.")
    sub_tr = subparsers.add_parser(
        "translate",
        parents=[domain_p, loc_p],
        help="Translate untranslated PO catalog entries with an AI backend.",
    )
    sub_tr.add_argument("locale", nargs="?", default=None, help="Target locale code.")
    sub_tr.add_argument("--locale", dest="locale_opt", default=None, help="Target locale code.")
    add_translation_cli_args(sub_tr)
    subparsers.add_parser(
        "validate",
        parents=[domain_p, loc_p],
        help="Validate placeholders, markup, POT sync, and completed-locale coverage.",
    )
    subparsers.add_parser("compile", parents=[domain_p, loc_p], help="Compile PO to MO files.")

    sub_sync = subparsers.add_parser(
        "sync",
        parents=[domain_p, loc_p],
        help="Extract, update, fill English, AI-translate completed locales, and compile.",
    )
    sub_sync.add_argument("--source", type=Path, default=DEFAULT_SOURCE_DIR, help="Source dir.")
    add_translation_cli_args(sub_sync)

    sub_all = subparsers.add_parser(
        "all",
        parents=[domain_p, loc_p],
        help="Run extract, update, validate, and compile lifecycle steps.",
    )
    sub_all.add_argument("--source", type=Path, default=DEFAULT_SOURCE_DIR, help="Source dir.")
    return parser


def _build_translation_config(args: argparse.Namespace) -> TranslationConfig:
    """Construct `TranslationConfig` from parsed CLI arguments."""
    return TranslationConfig(
        backend=args.backend,
        model=args.model,
        batch_size=args.batch_size,
        temperature=args.temperature,
        dry_run=args.dry_run,
        sanitize_fn=lambda p: _sanitize_po_locations(p, root=PROJECT_ROOT),
    )


def _run_translate(args: argparse.Namespace) -> int:
    """Run AI translation subcommand from parsed CLI arguments."""
    return translate_catalogs(
        args.locale_opt or args.locale,
        all_locales=args.all_locales,
        locale_dir=args.localedir,
        domain=args.domain,
        config=_build_translation_config(args),
    )


def _run_all_extract_and_update(args: argparse.Namespace) -> int:
    """Run extract and update lifecycle steps for `sync` and `all`."""
    pot = args.localedir / f"{args.domain}.pot"
    code = extract_messages(args.source, pot, args.domain)
    return code if code != 0 else update_catalogs(pot, args.localedir, args.domain)


def _run_sync(args: argparse.Namespace) -> int:
    """Run extract, update, English identity fill, AI translation, and compile."""
    code = _run_all_extract_and_update(args)
    if code != 0:
        return code

    cfg = _build_translation_config(args)
    code = sync_pending_locales(
        args.localedir,
        args.domain,
        all_locales=args.all_locales,
        config=cfg,
    )
    return code if (code != 0 or cfg.dry_run) else compile_catalogs(args.localedir, args.domain)


def _run_all(args: argparse.Namespace) -> int:
    """Run extract, update, validate, and compile lifecycle steps in sequence."""
    code = _run_all_extract_and_update(args)
    return code if code != 0 else compile_catalogs(args.localedir, args.domain)


def _dispatch_command(args: argparse.Namespace) -> int:
    """Dispatch parsed command to the matching handler function."""
    handlers = {
        "extract": lambda: extract_messages(args.source, args.output, args.domain),
        "init": lambda: init_catalog(args.locale, args.pot, args.localedir, args.domain),
        "update": lambda: update_catalogs(args.pot, args.localedir, args.domain),
        "translate": lambda: _run_translate(args),
        "sync": lambda: _run_sync(args),
        "validate": lambda: validate_and_check_catalogs(args.localedir, args.domain),
        "compile": lambda: compile_catalogs(args.localedir, args.domain),
        "all": lambda: _run_all(args),
    }
    return handlers[args.command]()


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for i18n maintenance tool."""
    parser = build_parser()
    args = parser.parse_args(argv)
    return _dispatch_command(args)


if __name__ == "__main__":
    sys.exit(main())
