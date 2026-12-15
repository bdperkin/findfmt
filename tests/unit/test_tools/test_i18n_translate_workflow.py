"""Unit tests for AI translation workflow execution, resume, and CLI dispatch."""

from __future__ import annotations

from pathlib import Path

import pytest
from tools.i18n import _sanitize_po_locations, main
from tools.i18n_translate import (
    TranslationConfig,
    _default_transport,
    translate_catalogs,
    translate_po_file,
)

SAMPLE_PO_CONTENT = (
    '# Spanish translations for findfmt.\nmsgid ""\nmsgstr ""\n'
    '"Project-Id-Version: findfmt 1.1.3\\n"\n'
    '"Language: es\\n"\n'
    '"Plural-Forms: nplurals=2; plural=(n != 1);\\n"\n'
    '"Content-Type: text/plain; charset=utf-8\\n"\n\n'
    "#: /home/dev/findfmt/src/findfmt/diagnostics.py:10\n"
    'msgid "already done"\nmsgstr "ya hecho"\n\n'
    "#: /home/dev/findfmt/src/findfmt/cli/main.py:25\n"
    'msgid "Path \'{path}\' with --format"\nmsgstr ""\n\n'
    "#: /home/dev/findfmt/src/findfmt/cli/runner.py:40\n"
    'msgid "[bold]Matched:[/] {count}"\nmsgstr ""\n\n'
    '#: /home/dev/findfmt/src/findfmt/summary.py:15\nmsgid "{count} file"\n'
    'msgid_plural "{count} files"\nmsgstr[0] ""\nmsgstr[1] ""\n'
)


def test_translate_po_file_dry_run_and_full_execution(tmp_path: Path) -> None:
    """Verify dry-run preview, batching, plural translation, attribution, and sanitization."""
    po_path = tmp_path / "es" / "LC_MESSAGES" / "findfmt.po"
    po_path.parent.mkdir(parents=True)
    po_path.write_text(SAMPLE_PO_CONTENT, encoding="utf-8")
    dry_cfg = TranslationConfig(backend="mock", batch_size=2, dry_run=True)
    dry_res = translate_po_file(po_path, "es", dry_cfg)
    assert dry_res.total_entries == 4
    assert dry_res.untranslated_entries == 3
    assert dry_res.translated_entries == 0
    assert dry_res.batches_processed == 2
    assert dry_res.dry_run is True
    assert po_path.read_text(encoding="utf-8") == SAMPLE_PO_CONTENT
    run_cfg = TranslationConfig(backend="mock", batch_size=2)
    res = translate_po_file(
        po_path,
        "es",
        run_cfg,
        sanitize_fn=lambda p: _sanitize_po_locations(p, root=Path("/home/dev/findfmt")),
    )
    assert res.untranslated_entries == 3
    assert res.translated_entries == 3
    assert res.batches_processed == 2
    assert res.dry_run is False
    final_text = po_path.read_text(encoding="utf-8")
    assert '"X-Generator: findfmt-i18n (mock/mock-deterministic-v1)\\n"' in final_text
    assert '"Content-Type: text/plain; charset=utf-8\\n"' in final_text
    assert "/home/dev/findfmt" not in final_text
    assert "#: src/findfmt/cli/main.py:25" in final_text
    assert "msgstr \"[es] Path '{path}' with --format\"" in final_text
    assert 'msgstr[0] "[es:0] {count} file"' in final_text
    assert 'msgstr[1] "[es:1] {count} file"' in final_text
    # Re-running when all entries are translated is a no-op
    noop_res = translate_po_file(po_path, "es", run_cfg)
    assert noop_res.untranslated_entries == 0
    assert noop_res.translated_entries == 0
    assert noop_res.batches_processed == 0
    # Batch length mismatch & plural form count mismatch raise ValueError
    po_path.write_text(SAMPLE_PO_CONTENT, encoding="utf-8")
    with pytest.raises(ValueError, match="Expected 2 batch translations, got 1"):
        translate_po_file(po_path, "es", run_cfg, transport=lambda *_a: '["only one"]')

    plural_only_po = tmp_path / "plural_only.po"
    plural_only_po.write_text(
        'msgid "{count} file"\nmsgid_plural "{count} files"\nmsgstr[0] ""\nmsgstr[1] ""\n',
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="Expected 2 plural forms for es, got 1"):
        translate_po_file(
            plural_only_po,
            "es",
            run_cfg,
            transport=lambda *_a: '["{count} archivo"]',
        )
    # Translate headerless catalog cleanly
    translate_po_file(plural_only_po, "es", run_cfg)
    assert 'msgstr[0] "[es:0] {count} file"' in plural_only_po.read_text(
        encoding="utf-8",
    )


def test_partial_resume_after_network_failure(tmp_path: Path) -> None:
    """Verify completed batches are checkpointed before a mid-run failure and resume cleanly."""
    po_path = tmp_path / "fr" / "LC_MESSAGES" / "findfmt.po"
    po_path.parent.mkdir(parents=True)
    po_path.write_text(SAMPLE_PO_CONTENT, encoding="utf-8")
    call_count = 0

    def _fail_on_second_batch(sys_p: str, usr_p: str, cfg: TranslationConfig) -> str:
        nonlocal call_count
        call_count += 1
        if call_count >= 2:
            msg = "Simulated mid-run network outage"
            raise RuntimeError(msg)

        return _default_transport(sys_p, usr_p, cfg)

    cfg = TranslationConfig(backend="mock", batch_size=2, max_retries=1)
    with pytest.raises(RuntimeError, match="Simulated mid-run network outage"):
        translate_po_file(
            po_path,
            "fr",
            cfg,
            transport=_fail_on_second_batch,
            sanitize_fn=lambda p: _sanitize_po_locations(
                p,
                root=Path("/home/dev/findfmt"),
            ),
        )
    # Batch 1 (2 singular entries) was checkpointed to disk; batch 2 (1 plural entry) remains
    partial_text = po_path.read_text(encoding="utf-8")
    assert "msgstr \"[fr] Path '{path}' with --format\"" in partial_text
    assert "/home/dev/findfmt" not in partial_text
    resumed = translate_po_file(po_path, "fr", cfg)
    assert resumed.untranslated_entries == 1
    assert resumed.translated_entries == 1
    assert resumed.batches_processed == 1


def test_translate_catalogs_and_cli_dispatch(tmp_path: Path) -> None:
    """Verify `translate_catalogs` and `tools/i18n.py translate` CLI options and error handling."""
    locale_dir = tmp_path / "locale"
    es_po = locale_dir / "es" / "LC_MESSAGES" / "findfmt.po"
    es_po.parent.mkdir(parents=True)
    es_po.write_text(SAMPLE_PO_CONTENT, encoding="utf-8")
    # Missing locale / --all error
    assert translate_catalogs(locale_dir=locale_dir) == 1
    # Non-existent locale catalog error
    assert translate_catalogs("de", locale_dir=locale_dir) == 1
    # Empty directory with --all error
    assert translate_catalogs(all_locales=True, locale_dir=tmp_path / "empty") == 1
    # CLI dry-run via --locale
    assert (
        main(
            [
                "translate",
                "--locale",
                "es",
                "--localedir",
                str(locale_dir),
                "--backend",
                "mock",
                "--dry-run",
            ],
        )
        == 0
    )
    # CLI full translation via --all
    assert (
        main(
            [
                "translate",
                "--all",
                "--localedir",
                str(locale_dir),
                "--backend",
                "mock",
                "--batch-size",
                "2",
            ],
        )
        == 0
    )
    assert "msgstr \"[es] Path '{path}' with --format\"" in es_po.read_text(
        encoding="utf-8",
    )
    # Error return code when transport raises ValueError
    es_po.write_text(SAMPLE_PO_CONTENT, encoding="utf-8")
    bad_code = translate_catalogs(
        "es",
        locale_dir=locale_dir,
        config=TranslationConfig(backend="mock", transport=lambda *_a: "invalid json"),
    )
    assert bad_code == 1
