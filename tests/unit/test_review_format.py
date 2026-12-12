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


# --- crashes and hangs ------------------------------------------------------

CRASH_HANG = REPO / "tests/fixtures/review-crash-hang.wh.cpp"


def _crash_findings():
    return reviewprompt.scan(CRASH_HANG.read_text(encoding="utf-8"))


def test_crash_and_shell_categories_exist_with_lenses():
    categories = {c[0] for c in reviewprompt.CATEGORIES}
    assert {"crash", "shell"} <= categories
    assert {"crash", "shell"} <= set(reviewprompt.LENSES)
    for category in ("crash", "shell"):
        assert [r for r in reviewprompt.RULES if r["category"] == category], category


def test_a_hook_that_calls_its_own_target_is_blocking():
    """Recursion inside explorer.exe is the fastest way to kill the shell."""
    findings = {f["id"]: f for f in _crash_findings()}
    assert "crash.synchronous_hook_body" in findings
    assert findings["crash.synchronous_hook_body"]["severity"] == "blocking"
    line = findings["crash.synchronous_hook_body"]["lines"][0]
    source = CRASH_HANG.read_text(encoding="utf-8").splitlines()
    assert "CreateProcessW(" in source[line - 1]
    assert "_Original" not in source[line - 1]


def test_calling_the_saved_original_is_not_flagged():
    source = CRASH_HANG.read_text(encoding="utf-8").replace(
        "    CreateProcessW((LPWSTR)app, cmd, pa, ta, inherit, flags, env, dir, si, pi);",
        "    CreateProcessW_Original((LPWSTR)app, cmd, pa, ta, inherit, flags, env,\n"
        "                            dir, si, pi);")
    ids = {f["id"] for f in reviewprompt.scan(source)}
    assert "crash.synchronous_hook_body" not in ids


def test_an_infinite_wait_is_blocking_and_cites_the_wait():
    findings = {f["id"]: f for f in _crash_findings()}
    wait = findings["shell.infinite_wait_ui"]
    assert wait["severity"] == "blocking"
    source = CRASH_HANG.read_text(encoding="utf-8").splitlines()
    cited = " ".join(source[n - 1] for n in wait["lines"])
    assert "INFINITE" in cited or "SendMessage" in cited


def test_a_bounded_wait_is_not_flagged_but_a_blocking_send_still_is():
    """Two failures are folded into one rule, so they are separated here: giving
    the wait a deadline fixes the wait, and says nothing about `SendMessageW`,
    which still blocks the thread that calls it."""
    source = CRASH_HANG.read_text(encoding="utf-8").replace(
        "::WaitForSingleObject(ready, INFINITE);",
        "::WaitForSingleObject(ready, 2000);")
    hit = next(f for f in reviewprompt.scan(source)
               if f["id"] == "shell.infinite_wait_ui")
    lines = CRASH_HANG.read_text(encoding="utf-8").splitlines()
    cited = [lines[n - 1] for n in hit["lines"]]
    assert not any("WaitForSingleObject" in line for line in cited), cited
    assert any("SendMessageW" in line for line in cited), cited


def test_terminating_the_host_is_a_maintainers_call_not_a_defect():
    findings = {f["id"]: f for f in _crash_findings()}
    restart = findings["shell.shell_restart_risk"]
    assert restart["severity"] == "maintainer"
    text = reviewprompt.compose_review(CRASH_HANG.read_text(encoding="utf-8"),
                                       str(CRASH_HANG))
    assert "Operation that can terminate or restart the shell" in text


def test_unchecked_return_and_fixed_buffer_are_blocking():
    severities = {f["id"]: f["severity"] for f in _crash_findings()}
    assert severities["crash.unchecked_return"] == "blocking"
    assert severities["crash.string_size"] == "blocking"


def test_a_size_taking_api_is_not_an_unbounded_copy():
    """`WCHAR buf[64]; GetWindowTextW(h, buf, 64)` was flagged by the first
    version of the rule; the size is right there. Only the copies that cannot
    know the destination size are findings."""
    bounded = ("// ==WindhawkMod==\n// @id bounded\n// ==/WindhawkMod==\n"
               "void A(HWND h) {\n"
               "    WCHAR text[64] = {};\n"
               "    GetWindowTextW(h, text, 64);\n"
               "    GetClassNameW(h, text, ARRAYSIZE(text));\n"
               "}\n")
    ids = {f["id"] for f in reviewprompt.scan(bounded)}
    assert "crash.string_size" not in ids
    # the repository's own shim fixture must stay clean: real code, not a toy
    shim = (REPO / "tests/shim_conformance/t3_storage.wh.cpp").read_text(encoding="utf-8")
    assert "crash.string_size" not in {f["id"] for f in reviewprompt.scan(shim)}


def test_the_crash_review_keeps_the_upstream_frame():
    text = reviewprompt.compose_review(CRASH_HANG.read_text(encoding="utf-8"),
                                       str(CRASH_HANG))
    for line in REAL_FRAME:
        assert line in text, line[:60]
    assert "**1. " in text
    assert "Nothing here was compiled or executed." in text


def test_a_hook_target_is_reported_but_a_mention_inside_a_hook_is_not():
    """`CreateProcessW` appears as the hook target and inside the hook body; the
    hot-path rule must look at the target, not at every mention."""
    registry = reviewprompt.scan(CRASH_HANG.read_text(encoding="utf-8"))
    hit = next(f for f in registry if f["id"] == "hotpath.registry_enum")
    source = CRASH_HANG.read_text(encoding="utf-8").splitlines()
    for line in hit["lines"]:
        assert "SetFunctionHook" in source[line - 1] or "decltype(&" in source[line - 1]


def test_lab_cli_is_reachable_through_awt_cli():
    from awt import cli
    import contextlib
    import io
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(["lab", "review",
                         str(REPO / "tests/fixtures/lab/report-pass.md")])
    assert code == 0
    assert "Windows lab result" in out.getvalue()
