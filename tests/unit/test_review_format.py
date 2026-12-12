"""The composed review must look like the real one, and admit what it is not.

The frame is compared against the published /ai-review comments: the wording was
verified byte-identical across all 17 comments (2026-12-12), so equality here is
a fact about the reviews, not an opinion about formatting. The provenance line is
checked in the other direction: the output must never pass itself off as an
upstream review.
"""
from pathlib import Path

from awt import reviewprompt

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/review-vibecoded.wh.cpp"
LEAKS = REPO / "tests/fixtures/review-leaks.wh.cpp"

REAL_FRAME = (
    "### Submission review",
    "_Note: This review was done by Claude. Due to the amount of submissions, "
    "doing a fully manual review for each pull request is no longer feasible. "
    "Thank you for understanding._",
    "Remember: The AI reviewer can be wrong - it may misread code, flag correct "
    "code as broken, or suggest changes that make things worse. Treat its "
    "findings as suggestions to verify, not instructions to follow blindly. "
    "You're responsible for the code you submit, so if a finding doesn't hold "
    "up, say so instead of changing working code to satisfy it.",
    "Please address the following issues. The items in the collapsed sections "
    "are optional, so it's your call whether to address them.",
)


def _review(path=FIXTURE):
    return reviewprompt.compose_review(path.read_text(encoding="utf-8"), str(path))


def test_frame_is_verbatim_from_the_published_reviews():
    text = _review()
    for line in REAL_FRAME:
        assert line in text, line[:60]


def test_sections_and_shape_match_the_upstream_format():
    text = _review()
    for needle in (
        "<details><summary>Optional improvements</summary>",
        "<details><summary>Code overview</summary>",
        "**Code regions**",
        "**Side effects of interest**",
        "Minor polish",
        "**Next steps:**",
        "/ai-review",
        "/ready-for-reviewer",
    ):
        assert needle in text, needle
    assert "**1. " in text
    assert "(line " in text or "(lines " in text
    assert "Fix: " in text


def test_review_declares_its_own_provenance():
    text = _review()
    assert text.splitlines()[0].startswith("<!-- composed by awt.reviewprompt")
    assert "not an upstream review" in text
    assert "Nothing here was compiled or executed." in text
    assert "A candidate is not a defect" in text


def test_maintainer_items_are_labelled_and_not_bucketed_as_defects():
    text = _review()
    assert "**Maintainer's call.**" in text
    assert "decisions, not defects" in text


def test_clean_mod_gets_the_merge_sentence():
    clean = ("// ==WindhawkMod==\n// @id clean\n// ==/WindhawkMod==\n"
             "BOOL WINAPI Wh_ModInit() { return TRUE; }\n")
    text = reviewprompt.compose_review(clean, "clean.wh.cpp")
    assert "No blocking issues. This looks good to merge." in text
    assert "cannot see what it has no pattern for" in text


def test_no_double_punctuation_in_the_notes():
    text = _review()
    section = text.split("<details><summary>Optional improvements</summary>")[1]
    section = section.split("</details>")[0]
    for line in section.splitlines():
        if line.startswith("- "):
            assert not line.endswith(".."), line
            assert not line.endswith("?."), line


# --- leaks -----------------------------------------------------------------

def test_leak_category_and_rules_exist():
    categories = {c[0] for c in reviewprompt.CATEGORIES}
    assert "leaks" in categories
    assert "leaks" in reviewprompt.LENSES
    leak_rules = [r for r in reviewprompt.RULES if r["category"] == "leaks"]
    ids = {r["id"] for r in leak_rules}
    assert {"leaks.gdi_object", "leaks.handle_per_call", "leaks.thread_handle",
            "leaks.com_interface"} <= ids


def test_leak_specimen_is_caught():
    findings = reviewprompt.scan(LEAKS.read_text(encoding="utf-8"))
    ids = {f["id"] for f in findings}
    assert "leaks.gdi_object" in ids
    assert "leaks.com_interface" in ids
    assert "leaks.handle_per_call" in ids
    assert len([f for f in findings if f["severity"] == "blocking"]) >= 3
    gdi = next(f for f in findings if f["id"] == "leaks.gdi_object")
    source = LEAKS.read_text(encoding="utf-8").splitlines()
    assert any("CreatePen" in source[n - 1] or "GetDC" in source[n - 1]
               for n in gdi["lines"])


def test_leaks_do_not_fire_when_the_release_is_present():
    source = LEAKS.read_text(encoding="utf-8")
    fixed = source.replace(
        "    // nothing deletes the pen, the font, the brush or releases the DC",
        "    DeleteObject(pen); DeleteObject(font); DeleteObject(brush);\n"
        "    ReleaseDC(hWnd, hdc);")
    assert "nothing deletes" in source
    ids = {f["id"] for f in reviewprompt.scan(fixed)}
    assert "leaks.gdi_object" not in ids
    # the other leaks are still reported: fixing one must not silence the rest
    assert "leaks.com_interface" in ids


def test_review_of_the_leak_specimen_mentions_resources():
    text = _review(LEAKS)
    assert "GDI or User object acquired per call" in text
    assert "COM interface acquired and never released" in text
    assert "Code regions" in text


def test_cli_review_flag():
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        out = Path(td) / "review.md"
        js = Path(td) / "scan.json"
        assert reviewprompt.main([str(FIXTURE), "--review", "--out", str(out),
                                  "--json", str(js), "--quiet"]) == 0
        assert "### Submission review" in out.read_text(encoding="utf-8")
        import json
        data = json.loads(js.read_text(encoding="utf-8"))
        assert data["findings"]
