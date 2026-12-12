"""The lab bridge must stay honest in both directions.

`plan` prepares a scenario for a real Windows runner; `review` reads what that
runner published. The failure mode this module could have is the flattering one:
printing "PASS" next to a mod that never ran, or listing a caveat that does not
apply to the report in hand. The first test file below is a real `report.md`
published by `babamohammed2022/windhawk-ai-lab` on its `ci-results` branch,
verbatim apart from a provenance comment, so the parsing is checked against the
producer and not against our idea of it.
"""
import contextlib
import io
import json
import os
import tempfile
from pathlib import Path

from awt import labprep

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/review-crash-hang.wh.cpp"
REPORT = REPO / "tests/fixtures/lab/report-pass.md"

SOURCE = FIXTURE.read_text(encoding="utf-8")
REAL = REPORT.read_text(encoding="utf-8")


def _info(report=REAL, source=None):
    return labprep.classify(report, source=source)


# --- plan -------------------------------------------------------------------

def _plan(source=SOURCE, mod=str(FIXTURE)):
    """`plan` writes to disk; the tests never leave a scenario behind.

    Existence is checked here because the directory is gone once this returns.
    """
    with tempfile.TemporaryDirectory() as td:
        paths = labprep.plan(source, mod, td)
        texts = {}
        for path in paths:
            assert os.path.isfile(path), path
            assert os.path.dirname(path) == td, path
            texts[os.path.basename(path)] = Path(path).read_text(encoding="utf-8")
        return paths, texts


def test_plan_writes_the_three_files_the_lab_expects():
    paths, texts = _plan()
    assert [os.path.basename(p) for p in paths] == [
        "scenario.json", "active_mod.wh.cpp", "README-lab.txt"]
    data = json.loads(texts["scenario.json"])
    assert data["modFile"] == "mods/active_mod.wh.cpp"
    assert data["_comment"] == labprep.MODULE_MARK
    assert data["warmupSeconds"] == 20
    assert data["restartExplorerOnLoad"] is False
    names = [a["name"] for a in data["actions"] if a["type"] == "screenshot"]
    assert names[0].endswith("before-mod.png")
    assert names[-1].endswith("after-unload.png")


def test_plan_copies_the_mod_unchanged():
    assert _plan()[1]["active_mod.wh.cpp"] == SOURCE


def test_plan_notes_say_what_a_pass_does_not_prove():
    text = " ".join(_plan()[1]["README-lab.txt"].split())
    assert "It is not a behavioural test" in text
    assert "awt.labprep review" in text
    assert "awt.reviewprompt" in text


def test_plan_never_invents_settings():
    plain = ("// ==WindhawkMod==\n// @id no-settings\n// ==/WindhawkMod==\n"
             "BOOL WINAPI Wh_ModInit() { return TRUE; }\n")
    data = json.loads(_plan(plain, "no-settings.wh.cpp")[1]["scenario.json"])
    assert data["settings"] == {}


# --- reading the real report ------------------------------------------------

def test_real_report_is_read_as_a_pass():
    info = _info()
    assert info["passed"] is True
    assert info["failed"] is False
    assert info["status"] == "PASS (3 assertions, 0 crashes)"
    assert info["assertions_passed"] == 3
    assert info["assertions_failed"] == 0
    assert info["no_event_log_crash"] is True
    assert info["windows_server"] is True
    assert info["mod_dll_loaded"] is True


def test_assertions_with_custom_expectations_do_not_get_the_existence_caveat():
    """The published run asserts on processes too, so the "window class only"
    warning would be false. Claiming it anyway would be the easy way out."""
    info = _info()
    assert any("only checks whether a window class exists" in w
               for w in info["warnings"]) is False


def test_shell_restart_is_noticed_but_not_blamed_on_the_mod():
    info = _info()
    assert info["shell_restarted"] is True
    assert info["tray_pids"]["Before mod"] and info["tray_pids"]["While mod active"]
    caveat = [w for w in info["warnings"] if "explorer pid changed" in w]
    assert caveat, info["warnings"]
    text = " ".join(caveat).lower()
    assert "on purpose" in text
    assert "cannot show that your mod left the shell alone" in text


def test_engine_log_false_is_reported_as_a_known_gap_not_a_mod_fault():
    info = _info()
    assert info["engine"]["mod_loaded"] is False
    gap = [w for w in info["warnings"] if "hooks_applied" in w]
    assert gap
    assert "log capture failed" in gap[0]


# --- a run that failed ------------------------------------------------------

HANG = """\
# Windhawk AI Testbench Report — `shell-staller` (`v1.0.0`)

- **Status:** ❌ `1 ASSERTION(S) FAILED`
- **Timestamp (UTC):** `2026-12-12T10:00:00Z`
- **OS & Screen:** `Microsoft Windows [Version 10.0.26100.33828]` (`1024x768`)
- **Screenshots Captured:** `01-before-mod.png`, `02-mod-active.png`

## Assertions
```json
[
  {"name": "taskbar-present", "expect": "present", "family": "taskbar", "ok": false, "skipped": false, "found": []},
  {"name": "start-menu", "expect": "present", "classes": ["WhStart"], "ok": false, "skipped": true, "found": []}
]
```

## Windows Application Crash Check (Event IDs 1000/1001/1002)
```text
Id          : 1002
ProviderName: Application Hang
Message     : The program explorer.exe stopped interacting with Windows.
```
"""


def test_a_hang_is_a_failure_even_though_nothing_crashed():
    info = _info(HANG)
    assert info["failed"] is True
    assert info["passed"] is False
    assert info["hang_reported"] is True
    assert info["no_event_log_crash"] is False
    assert info["assertions_failed"] == 1
    assert info["assertions_skipped"] == 1


# --- the composed block -----------------------------------------------------

def test_composed_block_states_the_verdict_and_the_environment():
    text, info = labprep.compose(REAL)
    assert text.startswith("### Windows lab result (executed, not static)")
    assert "PASS (assertions and event log)" in text
    assert "Windows Server" in text
    assert "1024x768" in text
    assert "**What this run does not prove**" in text


def test_composed_block_never_claims_the_mod_is_approved():
    for report in (REAL, HANG):
        text, _ = labprep.compose(report)
        lowered = text.lower()
        assert "good to merge" not in lowered
        assert "no blocking issues" not in lowered
        assert "correct" not in lowered.replace("static review", "")


def test_composed_block_quotes_the_static_candidates_it_still_has():
    text, info = labprep.compose(REAL, source=SOURCE)
    assert "Static crash/hang candidates still open:" in text
    assert "Unbounded wait" in text
    # A PASS next to candidate code is explained, not hidden.
    assert any("may never reach the code path" in w for w in info["warnings"])


def test_no_static_findings_means_no_static_line():
    clean = ("// ==WindhawkMod==\n// @id clean\n// ==/WindhawkMod==\n"
             "BOOL WINAPI Wh_ModInit() { return TRUE; }\n")
    text, _ = labprep.compose(REAL, source=clean)
    assert "Static crash/hang candidates" not in text


def test_hang_is_quoted_in_the_composed_block():
    text, _ = labprep.compose(HANG)
    assert "**hang**" in text
    assert "event 1002" in text


# --- publishing -------------------------------------------------------------

def test_manifest_points_at_public_raw_urls():
    with tempfile.TemporaryDirectory() as td:
        Path(td, "report.md").write_text("x", encoding="utf-8")
        Path(td, "verdict.txt").write_text("PASS\n", encoding="utf-8")
        manifest = labprep.publish_manifest(td, "owner/lab",
                                            run_url="https://example.invalid/run/1")
    assert set(manifest["files"]) == {"report.md", "verdict.txt"}
    url = manifest["files"]["report.md"]
    assert url.startswith("https://raw.githubusercontent.com/owner/lab/ci-results/latest/")
    assert manifest["run_url"].endswith("/1")
    assert "without a token" in manifest["note"]


# --- CLI --------------------------------------------------------------------

def test_cli_plan_then_review():
    with tempfile.TemporaryDirectory() as td:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert labprep.main(["plan", str(FIXTURE), "--out", td]) == 0
        assert os.path.isfile(os.path.join(td, "scenario.json"))
        assert "Nothing here runs the mod" in out.getvalue()

        info_path = os.path.join(td, "info.json")
        with contextlib.redirect_stdout(io.StringIO()):
            assert labprep.main(["review", str(REPORT), "--mod", str(FIXTURE),
                                 "--json", info_path]) == 0
        info = json.loads(Path(info_path).read_text(encoding="utf-8"))
        assert info["passed"] is True
        assert info["assertions_passed"] == 3


def test_cli_reports_a_missing_file_without_a_traceback():
    err = io.StringIO()
    with tempfile.TemporaryDirectory() as td, contextlib.redirect_stderr(err):
        assert labprep.main(["review", os.path.join(td, "absent.md")]) == 2
    assert "error:" in err.getvalue()


def test_the_planned_scenario_asserts_the_shell_is_still_there():
    """Without it a scenario proves nothing about the host: the request was
    specifically about mods that block or crash explorer.exe."""
    data = json.loads(_plan()[1]["scenario.json"])
    asserts = [a for a in data["actions"] if a["type"] == "assert"]
    assert asserts, data["actions"]
    assert any(a.get("family") == "taskbar" and a["expect"] == "present"
               for a in asserts)
    # the weak assertion must be described as weak, not sold as a health check
    notes = " ".join(_plan()[1]["README-lab.txt"].split())
    assert "not a behavioural test" in notes
