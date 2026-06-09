"""Tests for scripts/generate_release_report.py.

Covers the pure text helpers, markdown rendering, image scaling, each report section
builder, GitHub fetch helpers, the full PDF build, and the CLI.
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
    """_clip returns empty, the text, or a truncated string."""
    assert grr._clip("   ", 10) == ""
    assert grr._clip("hello", 10) == "hello"
    clipped = grr._clip("abcdefghij", 5)
    assert clipped.startswith("abcde")
    assert clipped.endswith("[…]")


def test_strip_version_header_removes_leading_version_line():
    """Release-please version headings are stripped from notes."""
    notes = "## [2.10.0](https://x/compare) (2026-06-09)\n\n### Features"
    assert grr._strip_version_header(notes).startswith("### Features")


def test_inline_html_renders_links_and_bold():
    """Inline markdown becomes reportlab mini-HTML."""
    tokens = grr._MD.parseInline("**bold** and [link](https://x.test/a)")
    html = grr._inline_html(tokens[0].children)
    assert "<b>bold</b>" in html
    assert 'href="https://x.test/a"' in html
    assert "link" in html


def test_link_href_maps_release_prs_to_in_document_anchors():
    """Changelog PR links become internal anchors when the PR is in the doc."""
    href = "https://github.tesla.com/mntc-biw/mockCMMS/issues/152"
    assert grr._link_href(href, {152, 153}) == "#pr_152"
    assert "github" in grr._link_href(href, {153})


def test_order_pull_requests_follows_changelog():
    """PR detail order mirrors first appearance in the Summary changelog."""
    notes = "### Features\n* ([#153](u)) then ([#152](u))"
    prs = [
        {"number": 152, "title": "b"},
        {"number": 153, "title": "a"},
        {"number": 160, "title": "c"},
    ]
    ordered = grr._order_pull_requests(notes, prs)
    assert [p["number"] for p in ordered] == [153, 152, 160]


def test_summary_supplement_is_separated_by_spacer():
    """The augmented supplement block is offset from the curated notes."""
    styles = grr._build_styles()
    data = {"notes": "### Features\n\n* feat ([#5](u))"}
    supplement = "### Continuous Integration\n\n* **ci:** thing ([#9](u))"
    flowables = grr._summary_flowables(
        data, styles, pr_count=2, supplement_notes=supplement
    )
    spacers = [f for f in flowables if isinstance(f, grr.Spacer)]
    assert len(spacers) >= 3


def test_pr_numbers_referenced_in_notes():
    """Every #N token in markdown is treated as a cited reference."""
    notes = "closes [#151](u) and ([#152](u))"
    assert grr._pr_numbers_referenced_in_notes(notes) == {151, 152}


def test_overview_bullet_plain_title():
    """Non-conventional PR titles still render as overview bullets."""
    bullet = grr._overview_bullet(
        {
            "number": 9,
            "title": "Plain title without conventional prefix",
            "url": "https://example.test/pull/9",
        }
    )
    assert bullet.startswith("* Plain title")
    assert "[#9](https://example.test/pull/9)" in bullet


def test_overview_bullet_cites_number_without_url():
    """A PR lacking a URL is still cited as a plain ``#N`` reference."""
    bullet = grr._overview_bullet({"number": 9, "title": "ci: thing", "url": ""})
    assert bullet == "* **ci:** thing (#9)"
    assert grr._pr_numbers_referenced_in_notes(bullet) == {9}


def test_overview_bullet_uses_conventional_commit_scope():
    """Synthetic overview bullets mirror release-please formatting."""
    bullet = grr._overview_bullet(
        {
            "number": 141,
            "title": "ci(release): add scheduled auto-merge of the release PR",
            "url": "https://example.test/pull/141",
        }
    )
    assert "**release:**" in bullet
    assert "[#141](https://example.test/pull/141)" in bullet


def test_conventional_type_extraction():
    """The conventional-commit type is parsed (lower-cased) or None."""
    assert grr._conventional_type("ci(release): x") == "ci"
    assert grr._conventional_type("Chore: y") == "chore"
    assert grr._conventional_type("no prefix here") is None


def test_augment_overview_notes_groups_by_conventional_type():
    """Missing PRs are grouped into labeled subsections by commit type."""
    notes = "### Features\n\n* item ([#152](https://x.test/152))"
    prs = [
        {"number": 152, "title": "feat: a", "url": "https://x.test/152"},
        {
            "number": 141,
            "title": "ci(release): auto-merge",
            "url": "https://x.test/141",
        },
        {
            "number": 144,
            "title": "build(setup): harden gh install",
            "url": "https://x.test/144",
        },
        {
            "number": 146,
            "title": "chore(deps): bump collab-runtime",
            "url": "https://x.test/146",
        },
    ]
    augmented = grr._augment_overview_notes(notes, prs)
    assert "### Continuous Integration" in augmented
    assert "### Build System" in augmented
    assert "### Miscellaneous Chores" in augmented
    assert "### Other Changes" not in augmented
    assert "[#141](https://x.test/141)" in augmented
    assert augmented.count("[#152]") == 1
    # Build System (#144) sorts before Continuous Integration (#141).
    assert augmented.index("Build System") < augmented.index("Continuous Integration")


def test_overview_supplement_falls_back_to_other_changes():
    """PRs without a recognized type land in the Other Changes group."""
    prs = [
        {
            "number": 70,
            "title": "Update something manually",
            "url": "https://x.test/70",
        }
    ]
    block = grr._overview_supplement_block("", prs)
    assert block.startswith("### Other Changes")
    assert "[#70](https://x.test/70)" in block


def test_augment_overview_notes_is_noop_when_complete():
    """No extra section is added when every PR is already in the changelog."""
    notes = "* one ([#152](u)) * two ([#141](u))"
    prs = [
        {"number": 152, "title": "a", "url": "u"},
        {"number": 141, "title": "b", "url": "u"},
    ]
    assert grr._augment_overview_notes(notes, prs) == notes
    assert grr._overview_supplement_block(notes, prs) == ""


def test_augment_overview_notes_builds_section_when_notes_empty():
    """Merged PRs still appear when release-please supplies no changelog body."""
    prs = [
        {
            "number": 141,
            "title": "ci(release): auto-merge",
            "url": "https://x.test/141",
        }
    ]
    augmented = grr._augment_overview_notes("", prs)
    assert augmented.startswith("### Continuous Integration")
    assert "[#141](https://x.test/141)" in augmented


def test_markdown_to_flowables_headings_and_bullets():
    """Block markdown becomes headings and bullet paragraphs."""
    md = "### Features\n\n* **ci:** item ([#1](https://x.test/1))"
    styles = grr._build_styles()
    flowables = grr._markdown_to_flowables(md, styles, 5000)
    assert len(flowables) >= 2
    texts = [f.text for f in flowables if hasattr(f, "text")]
    assert any("Features" in t for t in texts)
    assert any("•" in t and "ci:" in t for t in texts)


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
    """Header shows the fixed report title and metadata table."""
    flowables = grr._header_flowables({}, grr._build_styles())
    assert flowables
    assert flowables[0].text == "Release Report"
    assert not any(getattr(f, "text", "") == "Release report" for f in flowables)


def test_summary_flowables_empty_and_present():
    """Summary is omitted without notes and present with markdown notes."""
    styles = grr._build_styles()
    assert grr._summary_flowables({"notes": "  "}, styles) == []
    flows = grr._summary_flowables(
        {"notes": "### Bug Fixes\n\n* **ci:** fix thing"},
        styles,
        pr_count=3,
    )
    assert flows
    assert flows[0].text == "Overview (3 pull requests)"


def test_pr_count_label_singular_and_plural():
    """Pull-request count labels read naturally."""
    assert grr._pr_count_label(1) == "1 pull request"
    assert grr._pr_count_label(13) == "13 pull requests"


def test_pr_flowables_empty_list():
    """An empty PR list yields a heading plus an explanatory line."""
    from reportlab.platypus import PageBreak

    flowables = grr._pr_flowables([], grr._build_styles())
    assert len(flowables) == 2
    assert isinstance(flowables[0], PageBreak)


def test_pr_flowables_full_and_minimal():
    """PRs render with and without optional author/labels/issues."""
    from reportlab.platypus import PageBreak

    styles = grr._build_styles()
    prs = [
        {
            "number": 1,
            "title": "Full PR",
            "author": "octocat",
            "url": "https://example.test/pull/1",
            "closes_issues": [10, 11],
            "labels": ["bug", "ci"],
            "body": "## Summary\n\nShipped.",
        },
        {"number": 2, "title": "Minimal PR"},
    ]
    flowables = grr._pr_flowables(prs, styles)
    assert flowables
    assert any(isinstance(f, PageBreak) for f in flowables)
    title_texts = [f.text for f in flowables if hasattr(f, "text")]
    assert any("Full PR" in t and "example.test" in t for t in title_texts)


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
        "notes": (
            "### Summary\n\n"
            "* **ci:** shipped feature ([#5](https://example.test/pull/5))"
        ),
        "pull_requests": [
            {
                "number": 5,
                "title": "Do thing",
                "author": "dev",
                "url": "https://example.test/pull/5",
                "body": "Details here.",
            },
            {
                "number": 99,
                "title": "chore(deps): bump tooling",
                "author": "dev",
                "url": "https://example.test/pull/99",
                "body": "Also merged.",
            },
        ],
        "media": [{"caption": "Shot", "path": png}],
    }
    out = tmp_path / "report.pdf"
    result = grr.build_release_report(data, str(out), base_dir=str(tmp_path))
    assert result == str(out)
    assert out.exists()
    assert out.read_bytes()[:4] == b"%PDF"


def test_build_release_report_guards_uncovered_prs(tmp_path, monkeypatch):
    """The build fails loudly if a merged PR is left out of the Overview."""
    monkeypatch.setattr(grr, "_augment_overview_notes", lambda notes, prs: "")
    data = {
        "title": "t",
        "notes": "",
        "pull_requests": [{"number": 7, "title": "feat: x", "url": "u"}],
    }
    with pytest.raises(ValueError, match="#7"):
        grr.build_release_report(data, str(tmp_path / "o.pdf"), base_dir=str(tmp_path))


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


def test_main_reports_locked_output_gracefully(tmp_path, capsys, monkeypatch):
    """A locked/unwritable output yields a friendly error, not a traceback."""
    data_file = tmp_path / "data.json"
    data_file.write_text(
        json.dumps({"title": "t", "notes": "n", "pull_requests": []}),
        encoding="utf-8",
    )

    def boom(*_args, **_kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(grr, "build_release_report", boom)
    rc = grr.main(["--data", str(data_file), "--output", str(tmp_path / "o.pdf")])
    assert rc == 1
    captured = capsys.readouterr()
    assert "open or locked" in captured.err
    assert "Traceback" not in captured.err


def test_fetch_release_data_from_github_mocked(tmp_path):
    """Preview fetch assembles JSON from mocked gh API responses."""
    pr_payload = {
        "title": "chore(main): release 2.10.0",
        "head": {"ref": "release-please--branches--main"},
        "body": "---\n\n### Features\n\n* item",
    }
    compare_payload = {"commits": [{"sha": "abc123"}]}
    commit_pr = [{"number": 9, "merged_at": "2026-01-01", "title": "feat"}]
    full_pr = {
        "title": "feat: x",
        "user": {"login": "dev"},
        "html_url": "https://x.test/9",
        "labels": [],
        "body": "Body",
    }

    def fake_gh(args):
        path = args[0]
        if path.endswith("/releases?per_page=100"):
            return [{"tag_name": "v2.9.1", "draft": False, "created_at": "x"}]
        if "/compare/" in path:
            return compare_payload
        if path.endswith("/pulls/143"):
            return pr_payload
        if path.endswith("/pulls/9"):
            return full_pr
        if path.endswith("/commits/abc123/pulls"):
            return commit_pr
        raise AssertionError(f"unexpected gh call: {path}")

    with mock.patch.object(grr, "_gh_json", side_effect=fake_gh):
        data = grr.fetch_release_data_from_github(
            release_pr=143,
            repo="o/r",
            base_dir=str(tmp_path),
        )
    assert data["tag"] == "v2.10.0"
    assert data["notes"].startswith("### Features")
    assert len(data["pull_requests"]) == 1


def test_overview_bullet_without_number_has_no_reference():
    """A PR with no number renders as a bare bullet with no citation."""
    bullet = grr._overview_bullet({"title": "feat: x", "url": "u"})
    assert bullet == "* **feat:** x"


def test_markdown_renders_rich_constructs():
    """Nested lists, code, emphasis, links, fences, and rules all render."""
    styles = grr._build_styles()
    md = (
        "# Heading\n\n"
        "Text with `code`, *italic*, **bold**, and a "
        "[link](https://h.test/pull/5).\n\n"
        "- top item\n"
        "  - nested item\n\n"
        "```\nprint('hi')\n```\n\n"
        "---\n\n"
        "#### Deep heading\n"
    )
    flowables = grr._markdown_to_flowables(md, styles, 5000, internal_prs={5})
    texts = [f.text for f in flowables if hasattr(f, "text")]
    assert any("#pr_5" in t for t in texts)
    assert any("<i>italic</i>" in t for t in texts)
    assert any("print(" in t for t in texts)
    assert any(isinstance(f, grr.Spacer) for f in flowables)
    assert any("nested item" in t for t in texts)


def test_inline_html_and_empty_markdown_edges():
    """Empty inputs and soft line breaks are handled by the renderers."""
    styles = grr._build_styles()
    assert grr._inline_html(None) == ""
    assert grr._markdown_to_flowables("   ", styles, 100) == []
    flowables = grr._markdown_to_flowables("line one\nline two", styles, 100)
    texts = [f.text for f in flowables if hasattr(f, "text")]
    assert any("<br/>" in t for t in texts)


def test_pr_flowables_handles_body_that_strips_to_empty():
    """A PR whose body collapses to nothing still notes no description."""
    styles = grr._build_styles()
    prs = [{"number": 3, "title": "x", "url": "u", "body": "<!-- nothing -->"}]
    flowables = grr._pr_flowables(prs, styles)
    texts = [f.text for f in flowables if hasattr(f, "text")]
    assert any("No description provided." in t for t in texts)


def test_gh_json_parses_success_and_raises_on_failure(monkeypatch):
    """_gh_json returns parsed JSON, and raises on error or empty output."""
    ok = mock.Mock(returncode=0, stdout='{"a": 1}', stderr="")
    monkeypatch.setattr(grr.subprocess, "run", lambda *a, **k: ok)
    assert grr._gh_json(["x"]) == {"a": 1}

    fail = mock.Mock(returncode=1, stdout="", stderr="boom")
    monkeypatch.setattr(grr.subprocess, "run", lambda *a, **k: fail)
    with pytest.raises(RuntimeError, match="gh api failed"):
        grr._gh_json(["x"])

    empty = mock.Mock(returncode=0, stdout="   ", stderr="")
    monkeypatch.setattr(grr.subprocess, "run", lambda *a, **k: empty)
    with pytest.raises(RuntimeError, match="empty output"):
        grr._gh_json(["x"])


def test_closes_from_extracts_issue_numbers():
    """Closes/Fixes/Resolves lines yield the referenced issue numbers."""
    assert grr._closes_from("Closes #12 and fixes #34") == [12, 34]
    assert grr._closes_from("") == []


def test_latest_release_tag_handles_empty_and_sorted(monkeypatch):
    """The newest non-draft tag wins; no releases yields an empty string."""
    monkeypatch.setattr(grr, "_gh_json", lambda args: [])
    assert grr._latest_release_tag("o", "r") == ""

    releases = [
        {"tag_name": "v1.0.0", "draft": False, "created_at": "2026-01-01"},
        {"tag_name": "v2.0.0", "draft": False, "created_at": "2026-02-01"},
        {"tag_name": "v9.0.0", "draft": True, "created_at": "2026-09-01"},
    ]
    monkeypatch.setattr(grr, "_gh_json", lambda args: releases)
    assert grr._latest_release_tag("o", "r") == "v2.0.0"


def test_collect_merged_prs_skips_commits_without_sha(monkeypatch):
    """Commits lacking a sha are skipped; only merged PRs are collected."""
    calls = {"compare": {"commits": [{"sha": None}, {"sha": "abc"}]}}

    def fake_gh(args):
        path = args[0]
        if "/compare/" in path:
            return calls["compare"]
        if path.endswith("/commits/abc/pulls"):
            return [
                {"number": 5, "merged_at": "2026-01-01"},
                {"number": 6, "merged_at": None},
            ]
        raise AssertionError(path)

    monkeypatch.setattr(grr, "_gh_json", fake_gh)
    pr_map = grr._collect_merged_prs("o", "r", "a...b")
    assert set(pr_map) == {5}


def test_scan_media_lists_supported_images(tmp_path):
    """Media scan returns sorted image entries under the tag directory."""
    media_dir = tmp_path / "docs" / "release-media" / "v1.2.3"
    media_dir.mkdir(parents=True)
    _make_png(media_dir / "b.png")
    (media_dir / "notes.txt").write_text("ignore me", encoding="utf-8")
    out = grr._scan_media(tmp_path, "v1.2.3")
    assert len(out) == 1
    assert out[0]["caption"] == "b"
    assert out[0]["path"].endswith("v1.2.3/b.png")
    assert grr._scan_media(tmp_path, "v9.9.9") == []


def test_fetch_raises_without_previous_tag(monkeypatch):
    """Fetch fails clearly when no previous release tag can be resolved."""
    monkeypatch.setattr(
        grr,
        "_gh_json",
        lambda args: {"head": {"ref": "r"}, "title": "release 1.0.0"},
    )
    monkeypatch.setattr(grr, "_latest_release_tag", lambda o, r: "")
    with pytest.raises(RuntimeError, match="No previous release tag"):
        grr.fetch_release_data_from_github(1, repo="o/r")


def test_fetch_raises_without_head_ref(monkeypatch):
    """Fetch fails clearly when the release PR head ref is missing."""
    monkeypatch.setattr(
        grr,
        "_gh_json",
        lambda args: {"head": {}, "title": "release 1.0.0"},
    )
    with pytest.raises(RuntimeError, match="head ref"):
        grr.fetch_release_data_from_github(1, repo="o/r", prev_tag="v0.9.0")


def test_main_release_pr_branch_fetches_and_writes_data(tmp_path, capsys, monkeypatch):
    """The --release-pr path fetches data, writes JSON, and builds the PDF."""
    fetched = {
        "title": "t",
        "notes": "n",
        "pull_requests": [],
        "_meta": {"compare": "v1...v2", "previous_tag": "v1", "release_pr": 9},
    }
    monkeypatch.setattr(
        grr, "fetch_release_data_from_github", lambda **kwargs: dict(fetched)
    )
    out_pdf = tmp_path / "o.pdf"
    out_json = tmp_path / "sub" / "data.json"
    rc = grr.main(
        [
            "--release-pr",
            "9",
            "--output",
            str(out_pdf),
            "--write-data",
            str(out_json),
        ]
    )
    assert rc == 0
    assert out_pdf.exists()
    assert out_json.exists()
    stdout = capsys.readouterr().out
    assert "Fetched from GitHub (v1...v2): 0 PRs." in stdout
    assert "Wrote JSON to" in stdout
