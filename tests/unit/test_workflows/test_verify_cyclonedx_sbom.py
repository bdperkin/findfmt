"""Unit tests for `tools.workflows.verify_cyclonedx_sbom` CycloneDX SBOM validation (#818)."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING, Any

from tools.workflows import verify_cyclonedx_sbom

if TYPE_CHECKING:
    from pathlib import Path

    import pytest


def test_verify_cyclonedx_sbom_valid_and_failure_branches(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Exercise every validation branch, type guard, and `bom-ref` uniqueness check (#818)."""
    valid_payload: dict[str, Any] = {
        "bomFormat": "CycloneDX",
        "specVersion": "1.7",
        "metadata": {
            "component": {
                "bom-ref": "root-app",
                "name": "findfmt",
                "type": "application",
            },
        },
        "components": [
            {
                "bom-ref": "pkg:pypi/findfmt",
                "name": "findfmt",
                "type": "library",
                "components": [{"name": "nested-ext", "type": "file"}],
            },
            {"name": "Rich", "type": "library"},
        ],
        "services": [
            {
                "bom-ref": "svc:main",
                "name": "registry",
                "services": [{"bom-ref": "svc:sub", "name": "sub"}],
            },
        ],
    }
    valid_file = tmp_path / "valid.cdx.json"
    valid_file.write_text(json.dumps(valid_payload), encoding="utf-8")
    assert (
        verify_cyclonedx_sbom.main(
            [
                str(valid_file),
                "--require-package",
                "findfmt",
                "--require-package",
                "rich",
                "--require-package",
                "nested-ext",
            ],
        )
        == 0
    )
    assert "Verified CycloneDX 1.7 SBOM" in capsys.readouterr().out
    assert (
        verify_cyclonedx_sbom.main(
            [str(valid_file), "--require-package", "nonexistent-pkg"],
        )
        == 1
    )
    assert "Required SBOM component(s) missing" in capsys.readouterr().err
    assert verify_cyclonedx_sbom.main([str(tmp_path / "missing.json")]) == 1
    assert "SBOM file not found" in capsys.readouterr().err
    bad_json = tmp_path / "bad.json"
    bad_json.write_text("{not-json", encoding="utf-8")
    assert verify_cyclonedx_sbom.main([str(bad_json)]) == 1
    assert "Invalid JSON" in capsys.readouterr().err
    invalid_payloads: list[tuple[Any, str]] = [
        (["list-root"], "SBOM root must be a JSON object"),
        (
            {**valid_payload, "bomFormat": "SPDX"},
            "Expected CycloneDX bomFormat/specVersion",
        ),
        (
            {**valid_payload, "specVersion": 17},
            "Expected CycloneDX bomFormat/specVersion",
        ),
        (
            {**valid_payload, "specVersion": "  "},
            "Expected CycloneDX bomFormat/specVersion",
        ),
        (
            {**valid_payload, "metadata": None},
            "Missing or invalid CycloneDX metadata.component",
        ),
        (
            {
                **valid_payload,
                "metadata": {"component": {"name": 42, "type": "application"}},
            },
            "Missing or invalid CycloneDX metadata.component",
        ),
        (
            {
                **valid_payload,
                "metadata": {
                    "component": {
                        "bom-ref": "  ",
                        "name": "findfmt",
                        "type": "application",
                    },
                },
            },
            "Invalid or duplicate CycloneDX bom-ref",
        ),
        ({**valid_payload, "components": []}, "CycloneDX components list is empty"),
        ({**valid_payload, "components": ["not-dict"]}, "Invalid component entry"),
        (
            {**valid_payload, "components": [{"name": 42, "type": True}]},
            "Invalid component entry",
        ),
        (
            {**valid_payload, "components": [{"name": "x", "type": "bogus-type"}]},
            "Invalid component entry",
        ),
        (
            {
                **valid_payload,
                "components": [{"bom-ref": None, "name": "x", "type": "library"}],
            },
            "Invalid or duplicate CycloneDX bom-ref",
        ),
        (
            {
                **valid_payload,
                "components": [{"bom-ref": "root-app", "name": "x", "type": "library"}],
            },
            "Invalid or duplicate CycloneDX bom-ref",
        ),
        (
            {
                **valid_payload,
                "components": [{"name": "x", "type": "library", "components": "bad"}],
            },
            "Nested component.components must be a list",
        ),
        (
            {
                **valid_payload,
                "components": [
                    {
                        "bom-ref": "dup",
                        "name": "x",
                        "type": "library",
                        "components": [
                            {"bom-ref": "dup", "name": "y", "type": "library"},
                        ],
                    },
                ],
            },
            "Invalid or duplicate CycloneDX bom-ref",
        ),
        (
            {
                **valid_payload,
                "metadata": {
                    "component": {
                        "bom-ref": "root-app",
                        "name": "findfmt",
                        "type": "application",
                        "components": [
                            {
                                "bom-ref": "pkg:pypi/findfmt",
                                "name": "sub",
                                "type": "library",
                            },
                        ],
                    },
                },
            },
            "Invalid or duplicate CycloneDX bom-ref",
        ),
        ({**valid_payload, "services": "bad"}, "CycloneDX services must be a list"),
        (
            {**valid_payload, "services": ["not-dict"]},
            "Invalid CycloneDX service entry",
        ),
        (
            {**valid_payload, "services": [{"bom-ref": "root-app", "name": "svc"}]},
            "Invalid or duplicate CycloneDX bom-ref",
        ),
        (
            {
                **valid_payload,
                "services": [{"bom-ref": "svc:1", "services": "bad"}],
            },
            "CycloneDX services must be a list",
        ),
    ]
    for idx, (payload, expected_err) in enumerate(invalid_payloads):
        case_path = tmp_path / f"case_{idx}.json"
        case_path.write_text(json.dumps(payload), encoding="utf-8")
        assert verify_cyclonedx_sbom.main([str(case_path)]) == 1
        assert expected_err in capsys.readouterr().err

    monkeypatch.setattr(sys, "argv", ["verify_cyclonedx_sbom.py", str(valid_file)])
    assert verify_cyclonedx_sbom.main() == 0
