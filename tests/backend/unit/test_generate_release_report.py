"""Tests for scripts/generate_release_report.py.

Covers the pure text helpers, image scaling, each report section builder,
the full PDF build, and the CLI entry point. PDF output is validated by
the ``%PDF`` magic header and a non-empty file.
"""

import json
from unittest import mock

import pytest
from PIL import Image as PILImage

from scripts import generate_release_report as grr


def _make_png(path, size=(12, 9)):
    """Write a tiny valid PNG to ``path`` and return it as a string."""
    PILImage.new("RGB", size, color=(120, 120, 120)).save(path)
    return str(path)


def test_escape_replaces_markup_characters():
    """Ampersands and angle brackets are escaped for reportlab."""
    assert grr._escape("a & b <c> d") == "a &amp; b &lt;c&gt; d"
    assert grr._escape("") == ""


def test_clip_handles_empty_short_and_long():
    """_clip returns a placeholder, the text, or a truncated string."""
    assert grr._clip("   ", 10) == "No description provided."
    assert grr._clip("hello", 10) == "hello"
    clipped = grr._clip("abcdefghij", 5)
    assert clipped.startswith("abcde")
    assert clipped.endswith("[…]")


def test_multiline_escapes_and_breaks_lines():
    """_multiline escapes content and converts newlines to <br/>."""
    assert grr._multiline("a<b>\nc", 50) == "a&lt;b&gt;<br/>c"


def test_scaled_image_preserves_aspect(tmp_path):
    """A real image is scaled to fit within the requested bounds."""
    path = _make_png(tmp_path / "shot.png", size=(200, 100))
    image = grr._scaled_image(path, 100, 100)
    assert image.drawWidth == pytest.approx(100)
    assert image.drawHeight == pytest.approx(50)


def test_scaled_image_rejects_zero_dimensions(tmp_path):
    """A zero-dimension image raises a clear ValueError."""
    path = _make_png(tmp_path / "shot.png")
    fake = mock.Mock()
    fake.getSize.return_value = (0, 0)
    with mock.patch.object(grr, "ImageReader", return_value=fake):
        with pytest.raises(ValueError):
            grr._scaled_image(path, 100, 100)


def test_header_flowables_uses_fallbacks():
    """Header builds even when most metadata is missing."""
    flowables = grr._header_flowables({}, grr._build_styles())
    assert flowables  # title + subtitle + spacer + table + spacer


def test_summary_flowables_empty_and_present():
    """Summary is omitted without notes and present with notes."""
    styles = grr._build_styles()
    assert grr._summary_flowables({"notes": "  "}, styles) == []
    assert grr._summary_flowables({"notes": "Shipped"}, styles)


def test_pr_flowables_empty_list():
    """An empty PR list yields a heading plus an explanatory line."""
    flowables = grr._pr_flowables([], grr._build_styles())
    assert len(flowables) == 2


def test_pr_flowables_full_and_minimal():
    """PRs render with and without optional author/labels/issues."""
    styles = grr._build_styles()
    prs = [
        {
            "number": 1,
            "title": "Full PR",
            "author": "octocat",
            "closes_issues": [10, 11],
            "labels": ["bug", "ci"],
            "body": "Body text",
        },
        {"number": 2, "title": "Minimal PR"},
    ]
    flowables = grr._pr_flowables(prs, styles)
    assert flowables


def test_media_flowables_skips_missing_files(tmp_path):
    """Nonexistent media paths produce no screenshots section."""
    styles = grr._build_styles()
    media = [{"caption": "x", "path": "does-not-exist.png"}]
    assert grr._media_flowables(media, styles, str(tmp_path)) == []


def test_media_flowables_embeds_images_with_and_without_caption(tmp_path):
    """Existing images render, captioned or not; abs+rel paths work."""
    styles = grr._build_styles()
    abs_png = _make_png(tmp_path / "abs.png")
    _make_png(tmp_path / "rel.png")
    media = [
        {"caption": "Captioned", "path": abs_png},
        {"path": "rel.png"},
    ]
    flowables = grr._media_flowables(media, styles, str(tmp_path))
    assert flowables
    assert flowables[0].text == "Screenshots"


def test_build_release_report_writes_pdf(tmp_path):
    """A full build produces a valid, non-empty PDF file."""
    png = _make_png(tmp_path / "a.png")
    data = {
        "title": "mockCMMS v9.9.9",
        "tag": "v9.9.9",
        "published_at": "2026-06-08",
        "repository": "mntc-biw/mockCMMS",
        "notes": "Line one\nLine two",
        "pull_requests": [{"number": 5, "title": "Do thing", "author": "dev"}],
        "media": [{"caption": "Shot", "path": png}],
    }
    out = tmp_path / "report.pdf"
    result = grr.build_release_report(data, str(out), base_dir=str(tmp_path))
    assert result == str(out)
    assert out.exists()
    assert out.read_bytes()[:4] == b"%PDF"


def test_main_reads_json_and_writes_pdf(tmp_path, capsys):
    """The CLI reads the data file and writes the output PDF."""
    data_file = tmp_path / "data.json"
    data_file.write_text(
        json.dumps({"title": "t", "notes": "n", "pull_requests": []}),
        encoding="utf-8",
    )
    out = tmp_path / "out.pdf"
    rc = grr.main(["--data", str(data_file), "--output", str(out)])
    assert rc == 0
    assert out.exists()
    assert "Release report written to" in capsys.readouterr().out
