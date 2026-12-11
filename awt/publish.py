"""Safe JSON, HTML, and Markdown writers for monitor feed data."""
from __future__ import annotations

import html
import json
import os

_MARK = {"green": "🟢", "yellow": "🟡", "red": "🔴", "grey": "⚪"}


def write_text_atomic(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return path


def write_json_feed(feed, path):
    return write_text_atomic(path, json.dumps(feed, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def _md_cell(value):
    text = str(value).replace("\\", "\\\\").replace("\r", " ").replace("\n", " ")
    # Keep metadata as inert table text: escape HTML and Markdown link/emphasis
    # syntax as well as the table delimiter.
    for char in "|<>[]()!*_`":
        text = text.replace(char, "\\" + char)
    return text


def render_summary_md(feed):
    health = str(feed.get("health", ""))
    lines = ["## awt monitor", "", "Health: " + _MARK.get(health, "") + " `" + _md_cell(health) + "`",
             "Generated: `" + _md_cell(feed.get("generated_utc", "")) + "`", ""]
    entries = feed.get("entries", [])
    interesting = [e for e in entries if e.get("changed") != "unchanged"]
    lines.extend(["Changed: **" + str(len(interesting)) + "** of " + str(len(entries)), ""])
    if interesting:
        lines.extend(["| Mark | Subject | Version | Env | Level | Changed |", "|---|---|---|---|---|---|"])
        for entry in interesting[:10]:
            lines.append("| " + " | ".join([_MARK.get(entry.get("health"), "⚪")] +
                [_md_cell(entry.get(k, "")) for k in ("subject", "subject_version", "environment", "level", "changed")]) + " |")
    notes = feed.get("notes", [])
    if notes:
        lines.extend(["", "Notes: " + "; ".join(
            _md_cell(n.get("code", "")) + "(" + _md_cell(n.get("source", "")) + ")" for n in notes[:5])])
    return "\n".join(lines) + "\n"


def render_issue_body(feed):
    lines = ["# monitor: regression report", "", "Generated: `" + _md_cell(feed.get("generated_utc", "")) + "`",
             "Harness fingerprint: `" + _md_cell(str(feed.get("harness_fingerprint", ""))[:12]) + "`", "",
             "This issue was opened automatically because the sweep reported a regression. "
             "All strings in tables come from untrusted mod metadata.", "",
             "| Mark | Subject | Version | Env | Level | Changed |", "|---|---|---|---|---|---|"]
    shown = more = 0
    for entry in feed.get("entries", []):
        # This body is specifically for regressions, not baseline failures or
        # inconclusive (not_executed) results.
        if entry.get("changed") != "regression":
            continue
        if shown >= 10:
            more += 1
            continue
        shown += 1
        cells = [_md_cell(entry.get(k, "")) for k in ("subject", "subject_version", "environment", "level", "changed")]
        lines.append("| " + " | ".join([_MARK.get(entry.get("health"), "⚪")] + cells) + " |")
    if more:
        lines.extend(["", "...and " + str(more) + " more entries with the same or lower health."])
    return "\n".join(lines) + "\n"


def render_html(feed):
    esc = lambda value: html.escape(str(value), quote=True)
    rows = []
    for entry in feed.get("entries", []):
        rows.append("<tr><td class='m'>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            _MARK.get(entry.get("health"), "⚪"), *(esc(entry.get(k, "")) for k in
            ("subject", "subject_version", "environment", "level", "changed"))))
    note_items = "".join("<li><code>{}</code> {} — {}</li>".format(
        esc(n.get("code", "")), esc(n.get("source", "")), esc(n.get("detail", ""))) for n in feed.get("notes", []))
    return """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex">
<title>awt monitor — {health}</title><style>
body {{ font: 15px/1.5 system-ui,sans-serif; margin: 2rem; color:#222 }}
table {{ border-collapse:collapse; width:100% }} th,td {{ border:1px solid #ccc; padding:.35rem .6rem; text-align:left }}
th {{ background:#f4f4f4 }} .banner {{ background:#fff6d6; padding:.6rem .8rem }}
</style></head><body><h1>awt monitor</h1>
<p class="banner">Untrusted metadata is displayed as data only. Everything on this page is escaped output.</p>
<p>Health: {mark} <b>{health}</b> — generated <code>{generated}</code> — harness <code>{fingerprint}</code></p>
<table><thead><tr><th></th><th>Subject</th><th>Version</th><th>Environment</th><th>Level</th><th>Changed</th></tr></thead>
<tbody>{rows}</tbody></table>{notes_block}</body></html>
""".format(health=esc(feed.get("health", "")), mark=_MARK.get(feed.get("health"), ""),
           generated=esc(feed.get("generated_utc", "")), fingerprint=esc(str(feed.get("harness_fingerprint", ""))[:12]),
           rows="\n".join(rows) if rows else "<tr><td colspan='6'>no entries</td></tr>",
           notes_block=("<h2>Notes</h2><ul>" + note_items + "</ul>") if note_items else "")


def write_dashboard(feed, path):
    return write_text_atomic(path, render_html(feed))
