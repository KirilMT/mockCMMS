"""Generate a PDF release report for mockCMMS.

The report is rendered from a JSON data file (produced by the release
workflow via the GitHub API) and attached to the GitHub Release as a
standalone asset. It contains a header with release metadata, the release
summary, a per-pull-request breakdown, and any screenshots committed under
``docs/release-media/<tag>/``.

Data-gathering (the GitHub API) is intentionally kept OUT of this module so
rendering is deterministic and easy to test offline. The expected JSON
shape is::

    {
      "title": "mockCMMS v2.9.1",
      "version": "2.9.1",
      "tag": "v2.9.1",
      "published_at": "2026-06-08",
      "repository": "mntc-biw/mockCMMS",
      "notes": "<release notes markdown>",
      "pull_requests": [
        {
          "number": 152,
          "title": "Notify Teams on release",
          "author": "octocat",
          "url": "https://.../pull/152",
          "closes_issues": [151],
          "labels": ["enhancement"],
          "body": "<pr description>"
        }
      ],
      "media": [
        {"caption": "Dashboard", "path": "docs/release-media/v2.9.1/a.png"}
      ]
    }

Run it with::

    python scripts/generate_release_report.py --data data.json --output r.pdf
"""

from __future__ import annotations

import argparse
import json
import os
from typing import Any, Dict, List, Optional, Sequence

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

MAX_PR_BODY_CHARS = 800
MAX_NOTES_CHARS = 6000


def _escape(text: str) -> str:
    """Escape characters that confuse reportlab's mini-HTML paragraphs."""
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _clip(text: str, limit: int) -> str:
    """Trim ``text`` to ``limit`` characters, adding an ellipsis if cut."""
    cleaned = (text or "").strip()
    if not cleaned:
        return "No description provided."
    if len(cleaned) > limit:
        return cleaned[:limit].rstrip() + " […]"
    return cleaned


def _multiline(text: str, limit: int) -> str:
    """Escape ``text`` and convert newlines to reportlab line breaks."""
    return _escape(_clip(text, limit)).replace("\n", "<br/>")


def _scaled_image(path: str, max_width: float, max_height: float) -> Image:
    """Return a reportlab ``Image`` scaled to fit within the given bounds.

    Aspect ratio is preserved. The image is never enlarged beyond the bounds; large
    screenshots are shrunk to fit the page.
    """
    width_px, height_px = ImageReader(path).getSize()
    if width_px <= 0 or height_px <= 0:
        raise ValueError(f"Image has no dimensions: {path}")
    scale = min(max_width / width_px, max_height / height_px)
    return Image(path, width=width_px * scale, height=height_px * scale)


def _build_styles() -> Dict[str, ParagraphStyle]:
    """Create the paragraph styles used throughout the report."""
    base = getSampleStyleSheet()
    styles: Dict[str, ParagraphStyle] = {
        "title": base["Title"],
        "h2": base["Heading2"],
        "body": base["Normal"],
        "pr_title": ParagraphStyle(
            "pr_title",
            parent=base["Heading4"],
            spaceBefore=8,
            spaceAfter=0,
        ),
        "pr_meta": ParagraphStyle(
            "pr_meta",
            parent=base["Normal"],
            textColor=colors.HexColor("#666666"),
            fontSize=8,
            spaceAfter=2,
        ),
        "caption": ParagraphStyle(
            "caption",
            parent=base["Normal"],
            textColor=colors.HexColor("#666666"),
            fontSize=8,
            spaceBefore=2,
            spaceAfter=10,
        ),
    }
    return styles


def _header_flowables(
    data: Dict[str, Any], styles: Dict[str, ParagraphStyle]
) -> List[Any]:
    """Build the title + metadata table at the top of the report."""
    title = _escape(str(data.get("title") or "mockCMMS release"))
    flowables: List[Any] = [
        Paragraph(title, styles["title"]),
        Paragraph("Release report", styles["pr_meta"]),
        Spacer(1, 0.3 * cm),
    ]
    rows = [
        ["Version", str(data.get("tag") or data.get("version") or "—")],
        ["Published", str(data.get("published_at") or "—")],
        ["Repository", str(data.get("repository") or "—")],
    ]
    table = Table(rows, colWidths=[3.5 * cm, 12.5 * cm])
    table.setStyle(
        TableStyle(
            [
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("TEXTCOLOR", (0, 0), (0, -1), colors.HexColor("#444444")),
                ("FONTNAME", (0, 0), (0, -1), "Helvetica-Bold"),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                (
                    "LINEBELOW",
                    (0, 0),
                    (-1, -1),
                    0.25,
                    colors.HexColor("#DDDDDD"),
                ),
            ]
        )
    )
    flowables.append(table)
    flowables.append(Spacer(1, 0.4 * cm))
    return flowables


def _summary_flowables(
    data: Dict[str, Any], styles: Dict[str, ParagraphStyle]
) -> List[Any]:
    """Build the release-summary section from the notes."""
    notes = str(data.get("notes") or "").strip()
    if not notes:
        return []
    return [
        Paragraph("Summary", styles["h2"]),
        Paragraph(_multiline(notes, MAX_NOTES_CHARS), styles["body"]),
        Spacer(1, 0.3 * cm),
    ]


def _pr_flowables(
    pull_requests: Sequence[Dict[str, Any]],
    styles: Dict[str, ParagraphStyle],
) -> List[Any]:
    """Build the per-pull-request breakdown section."""
    count = len(pull_requests)
    heading = f"Changes in this release ({count} pull requests)"
    flowables: List[Any] = [Paragraph(heading, styles["h2"])]
    if not pull_requests:
        flowables.append(
            Paragraph(
                "No pull requests were associated with this release.",
                styles["body"],
            )
        )
        return flowables

    for pr in pull_requests:
        number = pr.get("number")
        title = _escape(str(pr.get("title") or "Untitled"))
        flowables.append(Paragraph(f"#{number} {title}", styles["pr_title"]))

        meta_parts: List[str] = []
        author = pr.get("author")
        if author:
            meta_parts.append(f"by {_escape(str(author))}")
        closes = pr.get("closes_issues") or []
        if closes:
            joined = ", ".join(f"#{num}" for num in closes)
            meta_parts.append(f"closes {joined}")
        labels = pr.get("labels") or []
        if labels:
            meta_parts.append(_escape(", ".join(str(x) for x in labels)))
        if meta_parts:
            flowables.append(Paragraph(" · ".join(meta_parts), styles["pr_meta"]))

        flowables.append(
            Paragraph(
                _multiline(str(pr.get("body") or ""), MAX_PR_BODY_CHARS),
                styles["body"],
            )
        )
    flowables.append(Spacer(1, 0.3 * cm))
    return flowables


def _media_flowables(
    media: Sequence[Dict[str, Any]],
    styles: Dict[str, ParagraphStyle],
    base_dir: str,
) -> List[Any]:
    """Build the screenshots section, embedding any existing image files."""
    resolved: List[Dict[str, Any]] = []
    for item in media:
        path = str(item.get("path") or "")
        full = path if os.path.isabs(path) else os.path.join(base_dir, path)
        if path and os.path.isfile(full):
            resolved.append({"caption": item.get("caption"), "path": full})

    if not resolved:
        return []

    flowables: List[Any] = [Paragraph("Screenshots", styles["h2"])]
    for item in resolved:
        flowables.append(_scaled_image(item["path"], 16 * cm, 18 * cm))
        caption = item.get("caption")
        if caption:
            flowables.append(Paragraph(_escape(str(caption)), styles["caption"]))
        else:
            flowables.append(Spacer(1, 0.3 * cm))
    return flowables


def build_release_report(
    data: Dict[str, Any], output_path: str, base_dir: str = "."
) -> str:
    """Render the release report PDF and return ``output_path``.

    ``base_dir`` is the root that relative media paths are resolved
    against (the repository root when run in CI).
    """
    styles = _build_styles()
    story: List[Any] = []
    story.extend(_header_flowables(data, styles))
    story.extend(_summary_flowables(data, styles))
    story.extend(_pr_flowables(data.get("pull_requests") or [], styles))
    story.extend(_media_flowables(data.get("media") or [], styles, base_dir))

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        title=str(data.get("title") or "mockCMMS release report"),
        author="mockCMMS release pipeline",
    )
    doc.build(story)
    return output_path


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point: read the data JSON and write the PDF."""
    parser = argparse.ArgumentParser(
        description="Generate a mockCMMS PDF release report."
    )
    parser.add_argument(
        "--data", required=True, help="Path to the report data JSON file."
    )
    parser.add_argument(
        "--output", required=True, help="Path to write the PDF report to."
    )
    parser.add_argument(
        "--base-dir",
        default=".",
        help="Root for resolving relative media paths (default: cwd).",
    )
    args = parser.parse_args(argv)

    with open(args.data, encoding="utf-8") as handle:
        data = json.load(handle)

    build_release_report(data, args.output, base_dir=args.base_dir)
    print(f"Release report written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
