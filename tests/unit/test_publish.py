"""Publishers keep hostile metadata in escaped/data-only form."""
import json
import os
import tempfile

from awt.publish import render_html, render_issue_body, render_summary_md, write_json_feed

_HOSTILE = "<script>alert(1)</script> | \n[click](javascript:alert(1))"


def _feed():
    return {"schema": "awt-monitor-feed/1", "data_untrusted": True,
            "generated_utc": "2026-01-01T00:00:00Z", "harness_fingerprint": "a" * 64,
            "health": "yellow", "entries": [{"subject": _HOSTILE, "subject_version": "1",
            "environment": "wine-x64", "level": "unknown", "changed": "regression", "health": "yellow"}],
            "notes": [{"code": "source_unavailable", "source": "https://example.invalid", "detail": "URLError"}]}


def test_html_escapes_untrusted_subject():
    page = render_html(_feed())
    assert "<script>alert(1)</script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page
    assert "<td>[click]" not in page


def test_markdown_cells_are_single_line_and_pipe_safe():
    body = render_issue_body(_feed())
    rows = [line for line in body.splitlines() if line.startswith("|")]
    assert len(rows) == 3  # header, separator, and one hostile data row
    data_row = rows[-1]
    assert "\\<script\\>" in data_row
    assert "\\|" in data_row and "\\[click\\]\\(javascript:alert\\(1\\)\\)" in data_row
    assert data_row.count("|") == 8  # seven structural delimiters plus escaped data pipe
    assert "\n" not in data_row


def test_summary_and_json_feed_roundtrip():
    feed = _feed()
    assert "awt monitor" in render_summary_md(feed)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "sub", "feed.json")
        write_json_feed(feed, path)
        with open(path, "r", encoding="utf-8") as fh:
            reloaded = json.load(fh)
        assert reloaded["entries"][0]["subject"] == _HOSTILE
