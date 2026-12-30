"""Maintenance script for gettext message catalog extraction, updates, and compilation."""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

from tools.i18n_catalog import (
    BUGS_ADDRESS,
    DEFAULT_DOMAIN,
    DEFAULT_LANGUAGES,
    DEFAULT_LOCALE_DIR,
    DEFAULT_POT_FILE,
    DEFAULT_SOURCE_DIR,
    PROJECT_ROOT,
    _get_working_dir,
    _sanitize_and_prune_locale_pos,
    _sanitize_po_locations,
    _to_rel_path_str,
    _update_catalogs_with_msgmerge,
    extract_messages,
    init_catalog,
    prune_untranslated_obsolete,
    update_catalogs,
)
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
from tools.i18n_translate import TranslationConfig, translate_catalogs
from tools.i18n_validation import parse_po_catalog, validate_catalogs

try:
    from tools.hatch_build import compile_po_to_mo
except ImportError:
    try:
        # type: ignore[no-redef] - local import fallback
        from hatch_build import compile_po_to_mo
    except ImportError:
        # type: ignore[assignment] - optional dependency fallback
        compile_po_to_mo = None

__all__ = [
    "BUGS_ADDRESS",
    "CLI_GLOSSARY",
    "DEFAULT_DOMAIN",
    "DEFAULT_LANGUAGES",
    "DEFAULT_LOCALE_DIR",
    "DEFAULT_POT_FILE",
    "DEFAULT_SOURCE_DIR",
    "PLURAL_RULE_SPECS",
    "PROJECT_ROOT",
    "_get_working_dir",
    "_sanitize_and_prune_locale_pos",
    "_sanitize_po_locations",
    "_to_rel_path_str",
    "_update_catalogs_with_msgmerge",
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
    loc_p.add_argument(
        "--localedir",
        type=Path,
        default=DEFAULT_LOCALE_DIR,
        help="Locale dir.",
    )
    pot_p = argparse.ArgumentParser(add_help=False)
    pot_p.add_argument(
        "--pot",
        type=Path,
        default=DEFAULT_POT_FILE,
        help="Input POT file.",
    )
    sub_extract = subparsers.add_parser(
        "extract",
        parents=[domain_p],
        help="Extract translatable strings to POT file.",
    )
    sub_extract.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE_DIR,
        help="Source dir.",
    )
    sub_extract.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_POT_FILE,
        help="Output POT.",
    )
    sub_init = subparsers.add_parser(
        "init",
        parents=[domain_p, pot_p, loc_p],
        help="Initialize a new locale PO catalog.",
    )
    sub_init.add_argument(
        "locale",
        help=(
            "Locale code (e.g. en, en_GB, es, fr, de, ja, zh_CN, zh_TW, hi, bn, ur, pt, pt_BR, ar, ru, id,"
            " pa, it, ko, tr, vi, nl, sv, pl)."
        ),
    )
    subparsers.add_parser(
        "update",
        parents=[domain_p, pot_p, loc_p],
        help="Update PO catalogs.",
    )
    sub_tr = subparsers.add_parser(
        "translate",
        parents=[domain_p, loc_p],
        help="Translate untranslated PO catalog entries with an AI backend.",
    )
    sub_tr.add_argument("locale", nargs="?", default=None, help="Target locale code.")
    sub_tr.add_argument(
        "--locale",
        dest="locale_opt",
        default=None,
        help="Target locale code.",
    )
    add_translation_cli_args(sub_tr)
    subparsers.add_parser(
        "validate",
        parents=[domain_p, loc_p],
        help="Validate placeholders, markup, POT sync, and completed-locale coverage.",
    )
    subparsers.add_parser(
        "compile",
        parents=[domain_p, loc_p],
        help="Compile PO to MO files.",
    )
    sub_sync = subparsers.add_parser(
        "sync",
        parents=[domain_p, loc_p],
        help="Extract, update, fill English, AI-translate completed locales, and compile.",
    )
    sub_sync.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE_DIR,
        help="Source dir.",
    )
    add_translation_cli_args(sub_sync)
    sub_all = subparsers.add_parser(
        "all",
        parents=[domain_p, loc_p],
        help="Run extract, update, validate, and compile lifecycle steps.",
    )
    sub_all.add_argument(
        "--source",
        type=Path,
        default=DEFAULT_SOURCE_DIR,
        help="Source dir.",
    )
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
        "init": lambda: init_catalog(
            args.locale,
            args.pot,
            args.localedir,
            args.domain,
        ),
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
