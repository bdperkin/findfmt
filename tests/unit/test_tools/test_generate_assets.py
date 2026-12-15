"""Unit tests for tools/generate_assets.py."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from tools import generate_assets


def _proc(returncode: int = 0, stderr: str = "") -> subprocess.CompletedProcess[str]:
    return subprocess.CompletedProcess(
        args=["tool"],
        returncode=returncode,
        stdout="",
        stderr=stderr,
    )


def test_find_converter_precedence_and_missing() -> None:
    """find_converter prefers inkscape, falls back to magick, and raises when both are absent."""
    with patch(
        "tools.generate_assets.shutil.which",
        side_effect=lambda name: f"/bin/{name}",
    ):
        assert generate_assets.find_converter() == "inkscape"

    with patch(
        "tools.generate_assets.shutil.which",
        side_effect=lambda name: "/bin/magick" if name == "magick" else None,
    ):
        assert generate_assets.find_converter() == "magick"

    with (
        patch("tools.generate_assets.shutil.which", return_value=None),
        pytest.raises(
            generate_assets.ConverterNotFoundError,
            match="Neither 'inkscape' nor 'magick'",
        ),
    ):
        generate_assets.find_converter()


def test_render_svg_to_png_inkscape_magick_and_errors(tmp_path: Path) -> None:
    """render_svg_to_png builds inkscape/magick commands and raises RenderError on failure."""
    svg = tmp_path / "icon.svg"
    svg.write_text("<svg/>", encoding="utf-8")
    out_ink = tmp_path / "out" / "ink.png"
    out_mag = tmp_path / "out" / "mag.png"
    with (
        patch("tools.generate_assets.find_converter", return_value="inkscape"),
        patch(
            "tools.generate_assets.subprocess.run",
            return_value=_proc(0),
        ) as mock_run,
    ):
        generate_assets.render_svg_to_png(svg, out_ink, width=128)

    cmd_ink = mock_run.call_args.args[0]
    assert cmd_ink == [
        "inkscape",
        str(svg),
        f"--export-filename={out_ink}",
        "--export-width=128",
        "--export-height=128",
    ]
    assert out_ink.parent.is_dir()
    with patch(
        "tools.generate_assets.subprocess.run",
        return_value=_proc(0),
    ) as mock_run:
        generate_assets.render_svg_to_png(
            svg,
            out_mag,
            width=1280,
            height=640,
            converter="magick",
        )

    cmd_mag = mock_run.call_args.args[0]
    assert cmd_mag == [
        "magick",
        "-background",
        "none",
        "-size",
        "1280x640",
        str(svg),
        str(out_mag),
    ]
    with (
        patch(
            "tools.generate_assets.subprocess.run",
            return_value=_proc(1, stderr="boom\n"),
        ),
        pytest.raises(generate_assets.RenderError, match="boom"),
    ):
        generate_assets.render_svg_to_png(svg, out_mag, width=64, converter="magick")


def test_build_favicon_ico_and_optimize_png_and_sync_file(tmp_path: Path) -> None:
    """Favicon assembly, PNG optimization, and static file syncing handle present/missing magick."""
    layers = [tmp_path / "16.png", tmp_path / "32.png"]
    ico = tmp_path / "nested" / "favicon.ico"
    with (
        patch("tools.generate_assets.shutil.which", return_value=None),
        pytest.raises(
            generate_assets.MagickNotFoundError,
            match="'magick' executable is required",
        ),
    ):
        generate_assets.build_favicon_ico(layers, ico)

    with (
        patch("tools.generate_assets.shutil.which", return_value="/usr/bin/magick"),
        patch(
            "tools.generate_assets.subprocess.run",
            return_value=_proc(0),
        ) as mock_run,
    ):
        generate_assets.build_favicon_ico(layers, ico)

    assert mock_run.call_args.args[0] == [
        "/usr/bin/magick",
        str(layers[0]),
        str(layers[1]),
        str(ico),
    ]
    with (
        patch("tools.generate_assets.shutil.which", return_value="/usr/bin/magick"),
        patch(
            "tools.generate_assets.subprocess.run",
            return_value=_proc(2, stderr="bad ico"),
        ),
        pytest.raises(generate_assets.FaviconAssemblyError, match="bad ico"),
    ):
        generate_assets.build_favicon_ico(layers, ico)

    png = tmp_path / "preview.png"
    png.write_bytes(b"png")
    with (
        patch("tools.generate_assets.shutil.which", return_value=None),
        patch("tools.generate_assets.subprocess.run") as mock_opt_noop,
    ):
        generate_assets.optimize_png(png)

    mock_opt_noop.assert_not_called()
    with (
        patch("tools.generate_assets.shutil.which", return_value="/usr/bin/magick"),
        patch(
            "tools.generate_assets.subprocess.run",
            return_value=_proc(0),
        ) as mock_opt,
    ):
        generate_assets.optimize_png(png, max_colors=256)

    assert mock_opt.call_args.args[0] == [
        "/usr/bin/magick",
        str(png),
        "-colors",
        "256",
        str(png),
    ]
    target = tmp_path / "static" / "preview.png"
    generate_assets.sync_file(png, target)
    assert target.read_bytes() == b"png"


def test_build_all_assets_and_cli_main(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """build_all_assets generates, cleans up 48px layer, and syncs; main handles success and errors."""
    assets_dir = tmp_path / "assets"
    docs_static = tmp_path / "docs" / "_static"
    preview_svg = tmp_path / "social-preview.svg"
    icon_svg = tmp_path / "icon.svg"
    preview_svg.write_text("<svg>preview</svg>", encoding="utf-8")
    icon_svg.write_text("<svg>icon</svg>", encoding="utf-8")

    def _fake_run(
        cmd: list[str],
        **_kwargs: object,
    ) -> subprocess.CompletedProcess[str]:
        if cmd[0] == "inkscape":
            out_arg = next(a for a in cmd if a.startswith("--export-filename="))
            Path(out_arg.split("=", 1)[1]).write_bytes(b"PNG")
        elif cmd[0].endswith("magick") and "-colors" not in cmd:
            Path(cmd[-1]).write_bytes(b"ICO")

        return _proc(0)

    args = generate_assets.parse_arguments(
        [
            "--assets-dir",
            str(assets_dir),
            "--docs-static-dir",
            str(docs_static),
            "--preview-svg",
            str(preview_svg),
            "--icon-svg",
            str(icon_svg),
        ],
    )
    assert args.assets_dir == assets_dir
    with (
        patch(
            "tools.generate_assets.shutil.which",
            side_effect=lambda name: f"/usr/bin/{name}",
        ),
        patch("tools.generate_assets.subprocess.run", side_effect=_fake_run),
    ):
        rc = generate_assets.main(
            [
                "--assets-dir",
                str(assets_dir),
                "--docs-static-dir",
                str(docs_static),
                "--preview-svg",
                str(preview_svg),
                "--icon-svg",
                str(icon_svg),
            ],
        )

    assert rc == 0
    assert not (assets_dir / "favicon-48x48.png").exists()
    assert (docs_static / "icon.svg").read_text(encoding="utf-8") == "<svg>icon</svg>"
    assert (docs_static / "favicon.ico").read_bytes() == b"ICO"
    assert (docs_static / "favicon-16x16.png").read_bytes() == b"PNG"
    assert (docs_static / "favicon-32x32.png").read_bytes() == b"PNG"
    assert (docs_static / "apple-touch-icon.png").read_bytes() == b"PNG"
    assert "All assets successfully generated and synced." in capsys.readouterr().out
    with patch(
        "tools.generate_assets.find_converter",
        side_effect=generate_assets.ConverterNotFoundError,
    ):
        fail_rc = generate_assets.main(["--assets-dir", str(assets_dir)])

    assert fail_rc == 1
    assert "Asset generation failed:" in capsys.readouterr().err
