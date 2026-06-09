"""Generate a PDF release report for mockCMMS.

Build a management-friendly PDF from either:

1. A JSON data file (produced by the release workflow), or
2. Live GitHub data for an **unreleased** release-please PR (preview).

The report contains release metadata, a rendered changelog summary,
a per-pull-request breakdown, and optional screenshots under
``docs/release-media/<tag>/``.

JSON shape::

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
          "body": "<pr description markdown>"
        }
      ],
      "media": [
        {"caption": "Dashboard", "path": "docs/release-media/v2.9.1/a.png"}
      ]
    }

Examples::

    # Offline / CI JSON input
    python scripts/generate_release_report.py \\
        --data dist/release_report_data.json \\
        --output dist/report.pdf

    # Live preview from open release PR #143 (needs ``gh`` + auth)
    python scripts/generate_release_report.py \\
        --release-pr 143 \\
        --output dist/mockCMMS-release-notes-v2.10.0-preview.pdf
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from markdown_it import MarkdownIt
from markdown_it.token import Token
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.lib.utils import ImageReader
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

MAX_PR_BODY_CHARS = 8000
MAX_NOTES_CHARS = 12000
_REPORT_TITLE = "Release Report"
_OVERVIEW_TITLE = "Overview"
_OTHER_CHANGES_HEADING = "Other Changes"
# Conventional-commit type -> human-readable Overview subsection title, in the
# order the subsections should appear. Mirrors release-please's section names so
# augmented entries read consistently with the curated changelog above them.
_AUGMENTED_SECTIONS: Tuple[Tuple[str, str], ...] = (
    ("feat", "Features"),
    ("fix", "Bug Fixes"),
    ("perf", "Performance Improvements"),
    ("docs", "Documentation"),
    ("refactor", "Code Refactoring"),
    ("deps", "Dependencies"),
    ("build", "Build System"),
    ("ci", "Continuous Integration"),
    ("test", "Tests"),
    ("style", "Styles"),
    ("revert", "Reverts"),
    ("chore", "Miscellaneous Chores"),
)
_TYPE_TO_SECTION: Dict[str, str] = {t: title for t, title in _AUGMENTED_SECTIONS}
_AUGMENTED_SECTION_ORDER: Tuple[str, ...] = tuple(
    title for _, title in _AUGMENTED_SECTIONS
) + (_OTHER_CHANGES_HEADING,)
_LINK_COLOR = "#1a73e8"
_ISSUE_PR_URL = re.compile(r"/(?:pull|issues)/(\d+)(?:\D|$)")
_CONV_TITLE = re.compile(r"^(?P<type>\w+)(?:\((?P<scope>[^)]+)\))?!?:\s*(?P<desc>.+)$")
_MD = MarkdownIt("commonmark", {"linkify": True})


def _escape(text: str) -> str:
    """Escape characters that confuse reportlab's mini-HTML paragraphs."""
    return (text or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_attr(text: str) -> str:
    """Escape a URL for use inside an HTML attribute."""
    return (text or "").replace("&", "&amp;").replace('"', "%22")


def _clip(text: str, limit: int) -> str:
    """Trim ``text`` to ``limit`` characters, adding an ellipsis if cut."""
    cleaned = (text or "").strip()
    if not cleaned:
        return ""
    if len(cleaned) > limit:
        return cleaned[:limit].rstrip() + " […]"
    return cleaned


def _strip_version_header(notes: str) -> str:
    """Remove release-please's redundant leading version heading line."""
    return re.sub(
        r"^#{1,6}\s+\[?v?\d+\.\d+\.\d+[^\n]*\n+",
        "",
        notes or "",
        count=1,
    ).strip()


def _pr_numbers_referenced_in_notes(notes: str) -> Set[int]:
    """Return every ``#N`` cited in the changelog markdown."""
    return {int(m.group(1)) for m in re.finditer(r"#(\d+)", notes or "")}


def _conventional_type(title: str) -> Optional[str]:
    """Return the lower-cased conventional-commit type from a PR title."""
    match = _CONV_TITLE.match(title or "")
    if not match:
        return None
    return match.group("type").lower()


def _overview_bullet(pr: Dict[str, Any]) -> str:
    """Format one PR as a release-please-style changelog bullet.

    The ``#N`` reference is always emitted when a number is present (linked when
    a URL exists, plain otherwise) so the Overview coverage guard can rely on
    every supplemented PR being cited.
    """
    number = pr.get("number")
    title = str(pr.get("title") or "Untitled")
    url = str(pr.get("url") or "")
    if number is None:
        link = ""
    elif url:
        link = f" ([#{number}]({url}))"
    else:
        link = f" (#{number})"
    match = _CONV_TITLE.match(title)
    if match:
        label = match.group("scope") or match.group("type")
        desc = match.group("desc")
        return f"* **{label}:** {desc}{link}"
    return f"* {title}{link}"


def _missing_pull_requests(
    notes: str,
    pull_requests: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Return merged PRs not referenced by ``#N`` in the curated changelog."""
    pr_by_num: Dict[int, Dict[str, Any]] = {}
    for pr in pull_requests:
        number = pr.get("number")
        if isinstance(number, int):
            pr_by_num[number] = pr
    referenced = _pr_numbers_referenced_in_notes(notes)
    return [pr_by_num[num] for num in sorted(pr_by_num) if num not in referenced]


def _overview_supplement_block(
    notes: str,
    pull_requests: Sequence[Dict[str, Any]],
) -> str:
    """Build grouped Markdown subsections for PRs omitted from the changelog.

    Missing PRs are grouped by conventional-commit type into labeled subsections
    (Build System, Continuous Integration, Miscellaneous Chores, ...) so the
    Overview stays readable instead of lumping everything under one bucket.
    Anything without a recognized type falls back to an "Other Changes" group.
    Returns an empty string when nothing is missing.
    """
    missing = _missing_pull_requests(notes, pull_requests)
    if not missing:
        return ""

    grouped: Dict[str, List[Dict[str, Any]]] = {}
    for pr in missing:
        ctype = _conventional_type(str(pr.get("title") or ""))
        section = _TYPE_TO_SECTION.get(ctype or "", _OTHER_CHANGES_HEADING)
        grouped.setdefault(section, []).append(pr)

    blocks: List[str] = []
    for title in _AUGMENTED_SECTION_ORDER:
        prs = grouped.get(title)
        if not prs:
            continue
        body = "\n".join(_overview_bullet(pr) for pr in prs)
        blocks.append(f"### {title}\n\n{body}")
    return "\n\n".join(blocks)


def _augment_overview_notes(
    notes: str,
    pull_requests: Sequence[Dict[str, Any]],
) -> str:
    """Append grouped bullets for merged PRs omitted from the changelog.

    The Overview is sourced from release-please's curated changelog, while the detail
    section lists every PR merged between tags. CI/build/chore PRs are often absent from
    the changelog; this keeps the Overview complete.
    """
    block = _overview_supplement_block(notes, pull_requests)
    if not block:
        return notes or ""
    text = (notes or "").strip()
    return f"{text}\n\n{block}" if text else block


def _order_pull_requests(
    notes: str,
    pull_requests: Sequence[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Sort PRs by first appearance in the changelog (Summary) section."""
    by_num: Dict[int, Dict[str, Any]] = {}
    for pr in pull_requests:
        number = pr.get("number")
        if isinstance(number, int):
            by_num[number] = pr
    order: List[int] = []
    seen: Set[int] = set()
    for match in re.finditer(r"#(\d+)", notes or ""):
        num = int(match.group(1))
        if num in by_num and num not in seen:
            order.append(num)
            seen.add(num)
    for num in sorted(set(by_num) - seen):
        order.append(num)
    return [by_num[num] for num in order]


def _pr_count_label(count: int) -> str:
    """Human-readable pull-request count for section headings."""
    if count == 1:
        return "1 pull request"
    return f"{count} pull requests"


def _internal_pr_numbers(pull_requests: Sequence[Dict[str, Any]]) -> Set[int]:
    """Return PR numbers that can be targeted by in-document links."""
    out: Set[int] = set()
    for pr in pull_requests:
        number = pr.get("number")
        if isinstance(number, int):
            out.add(number)
    return out


def _link_href(href: str, internal_prs: Optional[Set[int]]) -> str:
    """Map changelog PR/issue links to in-document anchors when possible."""
    if not internal_prs:
        return _escape_attr(href)
    match = _ISSUE_PR_URL.search(href)
    if match:
        num = int(match.group(1))
        if num in internal_prs:
            return f"#pr_{num}"
    return _escape_attr(href)


def _inline_html(
    children: Optional[Sequence[Token]],
    internal_prs: Optional[Set[int]] = None,
) -> str:
    """Render markdown-it inline tokens as reportlab mini-HTML."""
    if not children:
        return ""

    def walk(start: int, end_type: Optional[str]) -> Tuple[str, int]:
        parts: List[str] = []
        idx = start
        while idx < len(children):
            tok = children[idx]
            if end_type and tok.type == end_type:
                return "".join(parts), idx
            if tok.type == "text":
                parts.append(_escape(tok.content))
            elif tok.type == "code_inline":
                parts.append(
                    f'<font name="Courier" size="9">{_escape(tok.content)}</font>'
                )
            elif tok.type in ("softbreak", "hardbreak"):
                parts.append("<br/>")
            elif tok.type == "strong_open":
                inner, idx = walk(idx + 1, "strong_close")
                parts.append(f"<b>{inner}</b>")
                continue
            elif tok.type == "em_open":
                inner, idx = walk(idx + 1, "em_close")
                parts.append(f"<i>{inner}</i>")
                continue
            elif tok.type == "link_open":
                raw_href = str(tok.attrGet("href") or "")
                href = _link_href(raw_href, internal_prs)
                inner, idx = walk(idx + 1, "link_close")
                parts.append(f'<a href="{href}" color="{_LINK_COLOR}">{inner}</a>')
                continue
            idx += 1
        return "".join(parts), idx

    return walk(0, None)[0]


def _markdown_to_flowables(
    markdown: str,
    styles: Dict[str, ParagraphStyle],
    max_chars: int,
    internal_prs: Optional[Set[int]] = None,
) -> List[Any]:
    """Convert Markdown into styled reportlab flowables."""
    text = _strip_version_header(_clip(markdown, max_chars))
    if not text:
        return []

    tokens = _MD.parse(text)
    flowables: List[Any] = []
    idx = 0
    while idx < len(tokens):
        tok = tokens[idx]
        if tok.type == "heading_open":
            inline = tokens[idx + 1]
            level = int(tok.tag[1])
            style = styles["h2"] if level <= 2 else styles["h3"]
            flowables.append(
                Paragraph(_inline_html(inline.children, internal_prs), style)
            )
            idx += 3
        elif tok.type in ("bullet_list_open", "ordered_list_open"):
            idx += 1
            while idx < len(tokens) and not tokens[idx].type.endswith("_close"):
                if tokens[idx].type == "list_item_open":
                    item_flows, idx = _list_item_flowables(
                        tokens, idx + 1, styles, internal_prs
                    )
                    flowables.extend(item_flows)
                else:
                    idx += 1
            idx += 1
        elif tok.type == "paragraph_open":
            inline = tokens[idx + 1]
            flowables.append(
                Paragraph(
                    _inline_html(inline.children, internal_prs),
                    styles["body"],
                )
            )
            idx += 3
        elif tok.type == "hr":
            flowables.append(Spacer(1, 0.2 * cm))
            idx += 1
        elif tok.type == "fence":
            flowables.append(
                Paragraph(
                    f'<font name="Courier" size="8">{_escape(tok.content)}</font>',
                    styles["body"],
                )
            )
            idx += 1
        else:
            idx += 1
    return flowables


def _list_item_flowables(
    tokens: Sequence[Token],
    start: int,
    styles: Dict[str, ParagraphStyle],
    internal_prs: Optional[Set[int]] = None,
) -> Tuple[List[Any], int]:
    """Parse one list item (and any nested lists) into flowables."""
    flowables: List[Any] = []
    idx = start
    while idx < len(tokens) and tokens[idx].type != "list_item_close":
        tok = tokens[idx]
        if tok.type == "paragraph_open":
            inline = tokens[idx + 1]
            line = _inline_html(inline.children, internal_prs)
            flowables.append(Paragraph(f"• {line}", styles["bullet"]))
            idx += 3
        elif tok.type in ("bullet_list_open", "ordered_list_open"):
            idx += 1
            while idx < len(tokens) and not tokens[idx].type.endswith("_close"):
                if tokens[idx].type == "list_item_open":
                    nested, idx = _list_item_flowables(
                        tokens, idx + 1, styles, internal_prs
                    )
                    for item in nested:
                        if isinstance(item, Paragraph):
                            item.style = styles["bullet_nested"]
                            item.text = f"  {item.text}"
                        flowables.append(item)
                else:
                    idx += 1
            idx += 1
        else:
            idx += 1
    return flowables, idx + 1


def _scaled_image(path: str, max_width: float, max_height: float) -> Image:
    """Return a reportlab ``Image`` scaled to fit within the given bounds."""
    width_px, height_px = ImageReader(path).getSize()
    if width_px <= 0 or height_px <= 0:
        raise ValueError(f"Image has no dimensions: {path}")
    scale = min(max_width / width_px, max_height / height_px)
    return Image(path, width=width_px * scale, height=height_px * scale)


def _build_styles() -> Dict[str, ParagraphStyle]:
    """Create the paragraph styles used throughout the report."""
    base = getSampleStyleSheet()
    body = base["Normal"]
    return {
        "title": base["Title"],
        "h2": base["Heading2"],
        "h3": ParagraphStyle(
            "h3",
            parent=base["Heading3"],
            spaceBefore=10,
            spaceAfter=4,
        ),
        "body": body,
        "bullet": ParagraphStyle(
            "bullet",
            parent=body,
            leftIndent=12,
            spaceAfter=3,
        ),
        "bullet_nested": ParagraphStyle(
            "bullet_nested",
            parent=body,
            leftIndent=24,
            spaceAfter=2,
        ),
        "pr_title": ParagraphStyle(
            "pr_title",
            parent=base["Heading4"],
            spaceBefore=4,
            spaceAfter=4,
            textColor=colors.HexColor("#1a1a1a"),
        ),
        "pr_meta": ParagraphStyle(
            "pr_meta",
            parent=body,
            textColor=colors.HexColor("#666666"),
            fontSize=8,
            spaceAfter=2,
        ),
        "caption": ParagraphStyle(
            "caption",
            parent=body,
            textColor=colors.HexColor("#666666"),
            fontSize=8,
            spaceBefore=2,
            spaceAfter=10,
        ),
    }


def _header_flowables(
    data: Dict[str, Any], styles: Dict[str, ParagraphStyle]
) -> List[Any]:
    """Build the document title + metadata table at the top of the report."""
    flowables: List[Any] = [
        Paragraph(_REPORT_TITLE, styles["title"]),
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
    data: Dict[str, Any],
    styles: Dict[str, ParagraphStyle],
    internal_prs: Optional[Set[int]] = None,
    pr_count: int = 0,
    supplement_notes: str = "",
) -> List[Any]:
    """Build the release-summary section from rendered changelog markdown.

    ``supplement_notes`` holds the grouped subsections for PRs missing from the
    curated changelog; it is rendered after an extra spacer so the augmented
    groups read as a distinct block below the release-please content.
    """
    notes = str(data.get("notes") or "").strip()
    if not notes and not supplement_notes:
        return []
    overview_title = (
        f"{_OVERVIEW_TITLE} ({_pr_count_label(pr_count)})"
        if pr_count
        else _OVERVIEW_TITLE
    )
    flowables: List[Any] = [
        Paragraph(overview_title, styles["h2"]),
        Spacer(1, 0.1 * cm),
    ]
    if notes:
        flowables.extend(
            _markdown_to_flowables(
                notes, styles, MAX_NOTES_CHARS, internal_prs=internal_prs
            )
        )
    if supplement_notes:
        flowables.append(Spacer(1, 0.4 * cm))
        flowables.extend(
            _markdown_to_flowables(
                supplement_notes,
                styles,
                MAX_NOTES_CHARS,
                internal_prs=internal_prs,
            )
        )
    flowables.append(Spacer(1, 0.3 * cm))
    return flowables


def _pr_flowables(
    pull_requests: Sequence[Dict[str, Any]],
    styles: Dict[str, ParagraphStyle],
    internal_prs: Optional[Set[int]] = None,
) -> List[Any]:
    """Build the per-pull-request detail pages (one PR per page)."""
    flowables: List[Any] = [PageBreak()]
    if not pull_requests:
        flowables.append(
            Paragraph(
                "No pull requests were associated with this release.",
                styles["body"],
            )
        )
        return flowables

    for index, pr in enumerate(pull_requests):
        if index > 0:
            flowables.append(PageBreak())

        number = pr.get("number")
        title = _escape(str(pr.get("title") or "Untitled"))
        url = _escape_attr(str(pr.get("url") or ""))
        if url:
            title_line = f'#{number} <a href="{url}" color="{_LINK_COLOR}">{title}</a>'
        else:
            title_line = f"#{number} {title}"
        if isinstance(number, int):
            title_line = f'<a name="pr_{number}"/>{title_line}'
        flowables.append(Paragraph(title_line, styles["pr_title"]))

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

        body = str(pr.get("body") or "").strip()
        if body:
            body_flows = _markdown_to_flowables(
                body, styles, MAX_PR_BODY_CHARS, internal_prs=internal_prs
            )
            if body_flows:
                flowables.extend(body_flows)
            else:
                flowables.append(Paragraph("No description provided.", styles["body"]))
        else:
            flowables.append(Paragraph("No description provided.", styles["body"]))
        flowables.append(Spacer(1, 0.25 * cm))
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
    """Render the release report PDF and return ``output_path``."""
    styles = _build_styles()
    raw_prs = data.get("pull_requests") or []
    notes = str(data.get("notes") or "")
    ordered_prs = _order_pull_requests(notes, raw_prs)
    supplement = _overview_supplement_block(notes, ordered_prs)
    overview_notes = _augment_overview_notes(notes, ordered_prs)
    ordered_prs = _order_pull_requests(overview_notes, raw_prs)
    uncovered = _internal_pr_numbers(ordered_prs) - _pr_numbers_referenced_in_notes(
        overview_notes
    )
    if uncovered:
        missing = ", ".join(f"#{n}" for n in sorted(uncovered))
        raise ValueError(
            f"Overview changelog does not cover merged pull requests: {missing}"
        )
    internal_prs = _internal_pr_numbers(ordered_prs)
    story: List[Any] = []
    story.extend(_header_flowables(data, styles))
    story.extend(
        _summary_flowables(
            data,
            styles,
            internal_prs,
            pr_count=len(ordered_prs),
            supplement_notes=supplement,
        )
    )
    story.extend(_pr_flowables(ordered_prs, styles, internal_prs))
    story.extend(_media_flowables(data.get("media") or [], styles, base_dir))

    doc = SimpleDocTemplate(
        output_path,
        pagesize=A4,
        title=_REPORT_TITLE,
        author="mockCMMS release pipeline",
    )
    doc.build(story)
    return output_path


# ---- GitHub preview fetch (unreleased release-please PR) ----------------


def _gh_json(args: List[str]) -> Any:
    """Run ``gh api`` and parse JSON stdout."""
    proc = subprocess.run(
        ["gh", "api", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"gh api failed ({proc.returncode}): {proc.stderr.strip()}")
    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError(f"gh api returned empty output: {' '.join(args)}")
    return json.loads(raw)


def _closes_from(body: str) -> List[int]:
    """Extract issue numbers from Closes/Fixes/Resolves lines."""
    out: List[int] = []
    for match in re.finditer(
        r"\b(?:closes|fixes|resolves)\s+(?:\[)?#(\d+)", body or "", re.I
    ):
        out.append(int(match.group(1)))
    return out


def _strip_release_pr_body(body: str) -> str:
    """Drop release-please preamble/footer; keep changelog section."""
    text = body or ""
    text = re.sub(r"^[\s\S]*?\n-{3,}\s*\n", "", text)
    text = re.sub(r"^-{3,}\s*\n+", "", text)
    text = re.sub(r"\n-{3,}\s*\nThis PR was generated[\s\S]*$", "", text)
    return text.strip()


def _latest_release_tag(owner: str, repo: str) -> str:
    """Return the most recent non-draft release tag name."""
    releases = _gh_json([f"repos/{owner}/{repo}/releases?per_page=100"])
    published = [r for r in releases if not r.get("draft") and r.get("tag_name")]
    published.sort(key=lambda r: r.get("created_at") or "", reverse=True)
    if not published:
        return ""
    return str(published[0]["tag_name"])


def _collect_merged_prs(
    owner: str, repo: str, basehead: str
) -> Dict[int, Dict[str, Any]]:
    """Map merged PR numbers to API payloads via compare + commit pulls."""
    cmp_data = _gh_json([f"repos/{owner}/{repo}/compare/{basehead}"])
    pr_map: Dict[int, Dict[str, Any]] = {}
    for commit in cmp_data.get("commits") or []:
        sha = commit.get("sha")
        if not sha:
            continue
        pulls = _gh_json([f"repos/{owner}/{repo}/commits/{sha}/pulls"])
        for pr in pulls:
            if pr.get("merged_at"):
                pr_map[int(pr["number"])] = pr
    return pr_map


def _enrich_pr(owner: str, repo: str, number: int) -> Dict[str, Any]:
    """Load full PR fields the PDF renderer expects."""
    pr = _gh_json([f"repos/{owner}/{repo}/pulls/{number}"])
    labels = [lbl["name"] for lbl in pr.get("labels") or []]
    return {
        "number": number,
        "title": pr.get("title") or "",
        "author": (pr.get("user") or {}).get("login") or "",
        "url": pr.get("html_url") or "",
        "labels": labels,
        "closes_issues": _closes_from(pr.get("body") or ""),
        "body": pr.get("body") or "",
    }


def _scan_media(repo_root: Path, tag: str) -> List[Dict[str, str]]:
    """List optional screenshots under docs/release-media/<tag>/."""
    media_dir = repo_root / "docs" / "release-media" / tag
    if not media_dir.is_dir():
        return []
    exts = {".png", ".jpg", ".jpeg", ".gif"}
    out: List[Dict[str, str]] = []
    for path in sorted(media_dir.iterdir()):
        if path.suffix.lower() in exts:
            rel = path.relative_to(repo_root).as_posix()
            out.append({"caption": path.stem, "path": rel})
    return out


def fetch_release_data_from_github(
    release_pr: int,
    repo: str = "mntc-biw/mockCMMS",
    prev_tag: str = "",
    base_dir: str = ".",
) -> Dict[str, Any]:
    """Build report JSON from an open release-please PR (preview).

    Requires the ``gh`` CLI authenticated against the target host.
    """
    owner, repo_name = repo.split("/", 1)
    repo_root = Path(base_dir).resolve()

    pr_meta = _gh_json([f"repos/{owner}/{repo_name}/pulls/{release_pr}"])
    head_ref = pr_meta.get("head", {}).get("ref") or ""
    title = pr_meta.get("title") or ""
    ver_match = re.search(r"(\d+\.\d+\.\d+)", title)
    version = ver_match.group(1) if ver_match else "0.0.0"
    tag = f"v{version}"

    resolved_prev = prev_tag or _latest_release_tag(owner, repo_name)
    if not resolved_prev:
        raise RuntimeError("No previous release tag found.")
    if not head_ref:
        raise RuntimeError("Could not resolve release PR head ref.")

    basehead = f"{resolved_prev}...{head_ref}"
    pr_map = _collect_merged_prs(owner, repo_name, basehead)
    pull_requests = [_enrich_pr(owner, repo_name, num) for num in sorted(pr_map.keys())]

    return {
        "title": f"mockCMMS {tag}",
        "version": version,
        "tag": tag,
        "published_at": date.today().isoformat(),
        "repository": repo,
        "notes": _strip_release_pr_body(pr_meta.get("body") or ""),
        "pull_requests": pull_requests,
        "media": _scan_media(repo_root, tag),
        "_meta": {
            "compare": basehead,
            "previous_tag": resolved_prev,
            "release_pr": release_pr,
        },
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    """CLI entry point: read JSON or fetch from GitHub, then write the PDF."""
    parser = argparse.ArgumentParser(
        description="Generate a mockCMMS PDF release report."
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--data",
        help="Path to the report data JSON file (CI / offline).",
    )
    source.add_argument(
        "--release-pr",
        type=int,
        help="Open release-please PR number; fetch live data via gh.",
    )
    parser.add_argument(
        "--output", required=True, help="Path to write the PDF report to."
    )
    parser.add_argument(
        "--base-dir",
        default=".",
        help="Root for resolving relative media paths (default: cwd).",
    )
    parser.add_argument(
        "--repo",
        default="mntc-biw/mockCMMS",
        help="owner/repo when using --release-pr.",
    )
    parser.add_argument(
        "--prev-tag",
        default="",
        help="Previous release tag for --release-pr (default: latest).",
    )
    parser.add_argument(
        "--write-data",
        default="",
        help="When using --release-pr, also save the fetched JSON here.",
    )
    args = parser.parse_args(argv)

    if args.release_pr:
        data = fetch_release_data_from_github(
            release_pr=args.release_pr,
            repo=args.repo,
            prev_tag=args.prev_tag,
            base_dir=args.base_dir,
        )
        meta = data.pop("_meta", {})
        compare = meta.get("compare", "")
        pr_count = len(data.get("pull_requests") or [])
        if compare:
            print(f"Fetched from GitHub ({compare}): {pr_count} PRs.")
        if args.write_data:
            out_json = Path(args.write_data)
            out_json.parent.mkdir(parents=True, exist_ok=True)
            out_json.write_text(json.dumps(data, indent=2), encoding="utf-8")
            print(f"Wrote JSON to {out_json}.")
    else:
        with open(args.data, encoding="utf-8") as handle:
            data = json.load(handle)

    try:
        build_release_report(data, args.output, base_dir=args.base_dir)
    except PermissionError:
        print(
            f"ERROR: Cannot write {args.output} — the file is open or locked.\n"
            "Close it in any PDF viewer (or choose a different --output) "
            "and run the command again.",
            file=sys.stderr,
        )
        return 1
    print(f"Release report written to {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
