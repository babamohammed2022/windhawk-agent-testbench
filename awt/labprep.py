"""Bridge to a real Windows runner: prepare and ingest windhawk-ai-lab results.

The reviewer in this repository is static. A lab such as
`babamohammed2022/windhawk-ai-lab` is the opposite: it compiles the mod with
Windhawk's own clang, loads it into a real `explorer.exe` on a Windows runner,
drives input, screenshots the desktop and reads the Windows Event Log for
crashes (1000/1001/1002). The two answer different questions, so this module only
connects them:

    python3 -m awt.labprep plan mod.wh.cpp --out lab/         # write a scenario
    python3 -m awt.labprep run mod.wh.cpp                     # push it, run it, read it
    python3 -m awt.labprep review lab/report.md --mod mod.wh.cpp

`run` is the whole loop: it uploads the mod and the scenario to a `test/...`
branch of the lab repository, dispatches the workflow on a Windows runner,
waits, downloads the published `report.md` and prints the same block `review`
prints. It writes to a repository outside this one and spends CI minutes, so it
refuses to do anything without `--yes` and says what it is about to push.

What it never does: claim that a lab run proves the mod is correct, or smooth
over the facts that make a runner a bad witness (it is Windows **Server**, the
assertions only check that windows exist, and a crash in `explorer.exe` is
detected only through the Application event log).

Report format read by `review`: the `report.md` the lab publishes, plus the
`diagnostics.json`, `mod-log.txt`, `engine-logs.txt`, screenshots and
`input-hooks.json` next to it when present.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

from . import reviewprompt

MODULE_MARK = "<!-- awt.labprep scenario for windhawk-ai-lab -->"

# The one assertion worth writing without knowing the mod: the shell is still
# there at the end of the run. It is weak (existence only, and the lab restarts
# explorer.exe on purpose), so `plan` says so instead of hiding it.
HANG_ASSERTIONS = [
    {"type": "assert", "name": "shell-survived-the-run",
     "expect": "present", "family": "taskbar"},
]


# Window classes the system registers: a mod that creates one of these is only
# using a control, and asserting on it would test Windows, not the mod.
STOCK_CLASSES = {
    "EDIT", "BUTTON", "STATIC", "COMBOBOX", "LISTBOX", "SCROLLBAR", "MDICLIENT",
    "SysListView32", "SysTreeView32", "SysTabControl32", "ToolbarWindow32",
    "msctls_progress32", "msctls_trackbar32", "msctls_statusbar32",
    "msctls_updown32", "RichEdit20W", "RICHEDIT50W", "#32770",
}


def _mod_id(source):
    match = re.search(r"//\s*@id\s+(\S+)", source)
    return match.group(1) if match else "mod"


def _include(source):
    """`@include` targets (lower-case, as the runner compares them with tasklist)."""
    out = []
    for line in source.splitlines():
        m = re.match(r"\s*//\s*@include\s+(.+)", line)
        if m:
            out += [t.strip().lower() for t in m.group(1).split(",") if t.strip()]
    return out


def window_classes(source):
    """`RegisterClass` names the mod creates itself.

    Knowing them is what lets a scenario assert on the mod's own UI; without
    them the plan can only check that the shell survived.
    """
    code = reviewprompt._strip_comments(source)
    names = set()
    for m in re.finditer(r"\.lpszClassName\s*=\s*L?\"([^\"]+)\"", code):
        names.add(m.group(1))
    for m in re.finditer(r"\bCreateWindowEx\w*\s*\([^,]*,\s*L\"([^\"]+)\"", code):
        names.add(m.group(1))
    # the usual shape is a string constant used both in the struct and in the
    # CreateWindowEx call: `static const wchar_t kClass[] = L"X";`. The constant
    # has to be the one handed to the window machinery: a string table full of
    # unrelated values (`kQuietOff = L"Microsoft.QuietHoursProfile"`) is not a
    # class, and asserting on it could only fail.
    for m in re.finditer(r"\b(\w+)\s*\[\s*\]\s*=\s*L\"([^\"]+)\"", code):
        name, value = m.group(1), m.group(2)
        if _used_as_class(code, name):
            names.add(value)
    # `static constexpr const wchar_t* kClass = L"X";` -- only when that exact
    # constant is what the WNDCLASS is given, not any string that happens to be
    # assigned (`kQuietOn = L"Microsoft.QuietHoursProfile..."` is a value, not a
    # class, and asserting on it could only fail).
    for m in re.finditer(r"\b(\w+)\s*=\s*L\"([^\"]+)\"\s*;", code):
        name, value = m.group(1), m.group(2)
        if _used_as_class(code, name):
            names.add(value)
    # A class name is an identifier: no scheme prefixes, no format markers, no
    # escapes, no `#`. `shell:AppsFolder\` and `WHSM2#` were the false positives
    # on a real 14k-line mod, and an assertion on them can only fail.
    return sorted(n for n in names if _plausible_class(n))


def _used_as_class(code, constant):
    """Is this constant what a WNDCLASS or CreateWindowEx call receives?"""
    name = re.escape(constant)
    if re.search(r"\.lpszClassName\s*=\s*%s\b" % name, code):
        return True
    return bool(re.search(r"\bCreateWindowEx\w*\s*\([^;]*?,\s*%s\s*," % name,
                          code))


def _plausible_class(name):
    if name in STOCK_CLASSES:
        return False
    return bool(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]{2,63}", name))


def _settings(source):
    """Flat YAML settings block -> key/value overrides for the lab."""
    from . import metadata
    try:
        return {key: str(value) for key, value in
                metadata.parse_settings(source).items()}
    except Exception:  # heuristic parser: never fail a run over this
        return {}


def build_scenario(source, extra_actions=(), warmup=20):
    """A scenario file the lab understands, aimed at the defects we care about.

    It is deliberately conservative: only assertions the lab can evaluate on a
    Windows Server runner (windows exist or not), plus screenshots before,
    during and after the run. When the mod registers its own window classes
    those are asserted too, because "my UI exists" is the one thing the runner
    can answer about the feature itself.
    """
    actions = [
        {"type": "screenshot", "name": "01-before-mod.png"},
        {"type": "screenshot", "name": "02-mod-active.png"},
    ]
    # The runner ORs the classes in one assertion, so a mod with two windows gets
    # one assertion per class: "the Start menu opened but the flyout did not" has
    # to be visible in the report, not averaged away.
    for index, name in enumerate(window_classes(source), 1):
        actions.append({"type": "assert",
                        "name": "mod-window-%d-%s" % (index, name),
                        "expect": "present", "classes": [name],
                        "visibility": "any"})
    actions += list(extra_actions)
    actions += list(HANG_ASSERTIONS)
    actions += [{"type": "screenshot", "name": "99-after-unload.png"}]
    targets = [t for t in _include(source) if not t.startswith("*")]
    return {
        "_comment": MODULE_MARK,
        "modFile": "mods/active_mod.wh.cpp",
        "restartExplorerOnLoad": False,
        "warmupSeconds": warmup,
        # the runner opens notepad.exe when this is true; only useful when the
        # mod targets something that is not already running on the runner
        "openTestWindows": bool(targets) and "explorer.exe" not in targets,
        "settings": _settings(source),
        "actions": actions,
    }


def plan(source, mod_path, out_dir="lab", warmup=20):
    """Write a scenario and the mod to a directory to upload to the lab."""
    os.makedirs(out_dir, exist_ok=True)
    scenario = build_scenario(source, warmup=warmup)
    scenario_path = os.path.join(out_dir, "scenario.json")
    with open(scenario_path, "w", encoding="utf-8") as handle:
        json.dump(scenario, handle, indent=2, ensure_ascii=False)
    target = os.path.join(out_dir, "active_mod.wh.cpp")
    with open(target, "w", encoding="utf-8") as handle:
        handle.write(source)
    notes = os.path.join(out_dir, "README-lab.txt")
    with open(notes, "w", encoding="utf-8") as handle:
        handle.write(PLAN_NOTES.format(mod=_mod_id(source),
                                       mod_path=os.path.basename(mod_path or "")))
    return scenario_path, target, notes


PLAN_NOTES = """\
Upload for windhawk-ai-lab ({mod})

  mods/active_mod.wh.cpp   <- active_mod.wh.cpp (from {mod_path})
  mods/scenario.json       <- scenario.json

The scenario only asserts what a Windows Server runner can answer: whether a
window class exists (`shell-survived-the-run` checks the taskbar is still
there). It is not a behavioural test: it cannot fail on a wrong position, a
wrong colour, a leak, or a hang that Windows never logs. Add your own assertions
and `Wh_Log` breadcrumbs to `active_mod.wh.cpp` before trusting a PASS.

After the run, bring back `report.md` (plus `diagnostics.json`, `mod-log.txt`,
`engine-logs.txt` and the PNGs if you have them) and run:

    python3 -m awt.labprep review report.md --mod {mod_path}

Read that output next to a static review:
  python3 -m awt.reviewprompt {mod_path} --review
"""


# --- reading a lab report ---------------------------------------------------

STATUS_RE = re.compile(r"\*\*Status:\*\*\s*(.*)")
OS_RE = re.compile(r"\*\*OS & Screen:\*\*\s*`([^`]+)`\s*\(`([^`]+)`\)")
SHOTS_RE = re.compile(r"\*\*Screenshots Captured:\*\*\s*(.*)")
ASSERTIONS_RE = re.compile(r"## Assertions\s*```json\s*(.*?)\s*```", re.S)
CRASH_RE = re.compile(r"## Windows Application Crash Check[^\n]*\n+```text\s*(.*?)\s*```",
                      re.S)
INJECTION_RE = re.compile(r"## Is the Mod Inside Explorer\?[^\n]*\n+```json\s*(.*?)\s*```",
                          re.S)
ENGINE_RE = re.compile(r"## Engine Log Summary\s*```json\s*(.*?)\s*```", re.S)
WARNINGS_RE = re.compile(r"## Compiler Warnings\s*```text\s*(.*?)\s*```", re.S)
TRAY_RE = re.compile(r"- \*\*(Before mod|While mod active|After mod unload):\*\*\s*`(.*?)`")


def _json_block(regex, text):
    match = regex.search(text)
    if not match:
        return None
    try:
        return json.loads(match.group(1))
    except ValueError:
        return None


def _tray_pids(report_text):
    """Shell_TrayWnd pid at each stage: a change means the shell was rebuilt."""
    stages = {}
    for stage, blob in TRAY_RE.findall(report_text):
        try:
            windows = json.loads(blob)
        except ValueError:
            continue
        pids = [w.get("pid") for w in windows if isinstance(w, dict)]
        stages[stage] = [p for p in pids if p]
    return stages


def _assertions(block):
    try:
        parsed = json.loads(block)
    except ValueError:
        return []
    out = []
    for item in parsed:
        if not isinstance(item, dict):
            continue
        out.append({
            "name": item.get("name"),
            "ok": bool(item.get("ok")),
            "skipped": bool(item.get("skipped")),
            "expect": item.get("expect"),
            "found": item.get("found"),
            "scope": item.get("scope"),
        })
    return out


def classify(report_text, artifacts=None, source=None, now=None):
    """Turn a lab report into the categories the review needs, with the caveats
    that make a runner's PASS weaker than it sounds."""
    artifacts = artifacts or {}
    status_match = STATUS_RE.search(report_text)
    status = (status_match.group(1).strip() if status_match else "unknown")
    # "**Status:** ✅ `PASS (3 assertions, 0 crashes)`" -> "PASS (3 assertions, 0 crashes)";
    # the badge emoji sits outside the code span, so read the span before unquoting.
    inner = re.search(r"`([^`]+)`", status)
    status = (inner.group(1) if inner else status).replace("`", "").strip()
    passed = bool(re.search(r"PASS", status, re.I))
    crashed = bool(re.search(r"❌|FAIL", status))
    os_match = OS_RE.search(report_text)
    os_text = os_match.group(1) if os_match else "unknown"
    screen = os_match.group(2) if os_match else "unknown"
    server = bool(re.search(r"\bServer\b", os_text, re.I)) or bool(
        re.search(r"Windows Server|server hosted runner|\bServer\b", report_text, re.I))
    assertions = _assertions(m.group(1)) if (m := ASSERTIONS_RE.search(report_text)) else []
    crash_block = CRASH_RE.search(report_text)
    crash_text = crash_block.group(1).strip() if crash_block else ""
    no_crash = bool(re.search(r"no application crashes", crash_text, re.I))
    hang = bool(re.search(r"\b1002\b|stopped interacting|is not responding",
                          crash_text, re.I))
    if hang:
        no_crash = False
    injection = _json_block(INJECTION_RE, report_text) or {}
    engine = _json_block(ENGINE_RE, report_text) or {}
    compile_match = WARNINGS_RE.search(report_text)
    compile_text = compile_match.group(1).strip() if compile_match else ""
    mod_loaded = injection.get("mod_dll_loaded")
    tray = _tray_pids(report_text)
    before = tray.get("Before mod") or []
    later = tray.get("While mod active") or tray.get("After mod unload") or []
    shell_restarted = bool(before and later and set(before) != set(later))
    shots = []
    if (m := SHOTS_RE.search(report_text)):
        shots = [s.strip() for s in m.group(1).split(",") if s.strip()]

    warnings = []
    if server:
        warnings.append(
            "The runner is Windows Server (%s): the shell is not a client "
            "desktop, so taskbar/Start/DPI behaviour there is indicative, not "
            "verified on Windows 11 client." % os_text)
    if assertions and all(a["expect"] in ("present", "absent") for a in assertions):
        warnings.append(
            "Every assertion in this report only checks whether a window class "
            "exists; none of them can fail on a wrong position, a wrong colour, "
            "a leak or a hang.")
    if no_crash:
        warnings.append(
            "The crash check reads Application events 1000/1001/1002. It sees a "
            "crash (1000/1001) and a hang Windows itself declared (1002, "
            "\"stopped interacting\"), but not a host that is frozen without "
            "ever producing an event, not a shell restart that logs nothing, "
            "and not a crash whose provider is in the ignored list.")
    if mod_loaded is False:
        warnings.append(
            "`mod_dll_loaded` is false: the mod's DLL never reached explorer.exe, "
            "so a PASS says nothing about this mod at all.")
    if engine and engine.get("mod_loaded") is False and engine.get("hooks_applied") is False:
        warnings.append(
            "The engine log reports `mod_loaded: false` and `hooks_applied: false`. "
            "Either the log capture failed on this runner (a known lab issue) or "
            "the mod never ran - in both cases the assertions did not exercise it.")
    if shell_restarted:
        warnings.append(
            "The taskbar's explorer pid changed across the run (%s -> %s). The "
            "lab restarts explorer.exe on purpose so the engine can inject, so "
            "the change is expected here - but it also means \"the taskbar is "
            "still there\" cannot show that your mod left the shell alone."
            % (", ".join(map(str, before)), ", ".join(map(str, later))))
    if source is not None:
        findings = reviewprompt.scan(source)
        risky = [f for f in findings if f["category"] in ("shell", "crash")]
        if risky and passed:
            warnings.append(
                "A PASS with %d static crash/hang candidate(s) in the source is "
                "not a contradiction: the scenario may never reach the code "
                "path. Ask which assertion would have failed if that code ran."
                % len(risky))

    return {
        "status": status,
        "passed": passed,
        "failed": crashed,
        "os": os_text,
        "screen": screen,
        "windows_server": server,
        "assertions": assertions,
        "assertions_passed": sum(1 for a in assertions if a["ok"]),
        "assertions_failed": sum(1 for a in assertions if not a["ok"] and not a["skipped"]),
        "assertions_skipped": sum(1 for a in assertions if a["skipped"]),
        "no_event_log_crash": no_crash,
        "hang_reported": hang,
        "mod_dll_loaded": mod_loaded,
        "engine": engine,
        "shell_restarted": shell_restarted,
        "tray_pids": tray,
        "compiler_warnings": compile_text,
        "screenshots": shots,
        "artifacts": sorted(artifacts),
        "warnings": warnings,
    }


def compose(report_text, artifacts=None, source=None, mod_path=None):
    """A short, quotable block to paste above a static review."""
    info = classify(report_text, artifacts, source)
    lines = ["### Windows lab result (executed, not static)", ""]
    verdict = ("PASS (assertions and event log)" if info["passed"]
               else "FAIL" if info["failed"] else "unknown")
    lines.append("- Lab verdict: **%s** — %s" % (verdict, info["status"]))
    lines.append("- Environment: `%s`, screen `%s`%s"
                 % (info["os"], info["screen"],
                    " — **Windows Server**" if info["windows_server"] else ""))
    lines.append("- Assertions: %d passed, %d failed, %d skipped"
                 % (info["assertions_passed"], info["assertions_failed"],
                    info["assertions_skipped"]))
    lines.append("- Event log crash check: %s"
                 % ("no 1000/1001/1002 event" if info["no_event_log_crash"]
                    else "an event was reported"))
    if info["mod_dll_loaded"] is not None:
        lines.append("- Mod DLL inside explorer.exe: %s"
                     % ("yes" if info["mod_dll_loaded"] else "**no**"))
    if info["engine"]:
        lines.append("- Engine log: mod_loaded=%s, hooks_applied=%s%s"
                     % (info["engine"].get("mod_loaded"),
                        info["engine"].get("hooks_applied"),
                        ", errors: " + "; ".join(info["engine"]["errors"])
                        if info["engine"].get("errors") else ""))
    if info["screenshots"]:
        lines.append("- Screenshots: %s" % ", ".join(info["screenshots"]))
    if info["artifacts"]:
        lines.append("- Other artifacts found: %s" % ", ".join(info["artifacts"]))
    if info["hang_reported"]:
        lines.append("- The event log reports a **hang** (event 1002): the host "
                     "stopped responding. That is the failure mode the static "
                     "`shell` category describes.")
    if source is not None:
        findings = reviewprompt.scan(source)
        risky = [f for f in findings if f["category"] in ("shell", "crash")]
        if risky:
            lines.append("- Static crash/hang candidates still open: %s"
                         % "; ".join("%s (%s)" % (f["title"],
                                                  ", ".join(map(str, f["lines"])))
                                     for f in risky))
    lines += ["", "**What this run does not prove**", ""]
    lines += ["- " + warning for warning in info["warnings"]] or ["- (no caveat detected)"]
    lines += ["", "The lab compiled and ran the mod on a real Windows machine; "
              "the static review in this repository still owns the reasoning "
              "about lifetime, leaks and the shell. Neither replaces the other."]
    return "\n".join(lines), info


def publish_manifest(artifacts_dir, repo, run_url=None, ref="ci-results"):
    """Where to fetch the results: raw URLs, no token."""
    base = "https://raw.githubusercontent.com/%s/%s/latest" % (repo, ref)
    names = []
    for name in sorted(os.listdir(artifacts_dir)) if artifacts_dir else []:
        if os.path.isfile(os.path.join(artifacts_dir, name)):
            names.append(name)
    return {
        "repository": repo,
        "ref": ref,
        "run_url": run_url,
        "files": {name: "%s/%s" % (base, name) for name in names},
        "note": ("Public raw URLs: a reader can fetch these without a token. "
                 "Screenshots are images of a Microsoft desktop: keep them out "
                 "of git, quote the URL instead."),
    }


# --- running the lab from here ----------------------------------------------

DEFAULT_LAB = "babamohammed2022/windhawk-ai-lab"
LAB_WORKFLOW = "test-windhawk-mod.yml"


def _exec(binary, args, cwd=None, dry_run=False):
    """One subprocess call. Every effects boundary of this module is here, so
    the rest can be tested without a repository, a token or a runner."""
    if dry_run:
        line = "[dry-run] %s %s" % (binary, " ".join(args))
        print(line, file=sys.stderr)
        return 0, line
    try:
        done = subprocess.run([binary] + list(args), cwd=cwd, text=True,
                              capture_output=True)
    except FileNotFoundError:
        raise LabError("`%s` is not installed: the lab needs it to push and "
                       "dispatch" % binary)
    if done.returncode != 0:
        raise LabError("%s %s failed (exit %d): %s"
                       % (binary, " ".join(args[:3]), done.returncode,
                          (done.stderr or done.stdout).strip()[:800]))
    return done.returncode, done.stdout


def _gh(args, cwd=None, dry_run=False):
    """GitHub API / workflow operations (`gh`)."""
    return _exec("gh", args, cwd, dry_run)


def _git(args, cwd=None, dry_run=False):
    """Local repository operations (`git`). `gh` has no `checkout`."""
    return _exec("git", args, cwd, dry_run)


def _api_json(args, gh, dry_run=False):
    """`gh api` returning parsed JSON (or {} when the body is empty)."""
    _rc, out = gh(args, dry_run=dry_run)
    if dry_run:
        return {}
    try:
        return json.loads(out or "{}")
    except ValueError:
        return {}


def _git_identity():
    """The identity a commit needs. A fresh clone has none, and failing the whole
    loop on "who are you" is not a useful error."""
    return ["-c", "user.name=windhawk-ai-lab[local]",
            "-c", "user.email=lab@localhost"]


def _push_via_api(repo, branch, source, scenario, gh, dry_run=False):
    """Create the branch through the Contents API instead of `git push`.

    Needed because a GitHub App token can be allowed to write API resources and
    still be refused by plain `git push` (the App needs Contents: read and write
    for git, and a git credential helper that the token can satisfy). This path
    also avoids cloning the lab at all: two files are all the workflow reads.
    """
    base = _api_json(["api", "repos/%s/git/ref/heads/main" % repo], gh, dry_run)
    sha = (base.get("object") or {}).get("sha")
    if not sha and not dry_run:
        raise LabError("cannot read the head of main on %s" % repo)
    # The Contents API writes into an existing branch: create it from main first.
    gh(["api", "-X", "POST", "repos/%s/git/refs" % repo,
        "-f", "ref=refs/heads/%s" % branch, "-f", "sha=%s" % sha],
       dry_run=dry_run)
    for path, text in (("mods/active_mod.wh.cpp", source),
                       ("mods/scenario.json",
                        json.dumps(scenario, indent=2, ensure_ascii=False))):
        payload = {"message": "lab: %s" % path, "content": text,
                   "branch": branch}
        gh(["api", "-X", "PUT", "repos/%s/contents/%s" % (repo, path),
            "--input", "-"], dry_run=dry_run)
    return branch


class LabError(Exception):
    """Something the caller must read and act on, never a traceback."""


def _branch_name(mod_id):
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    safe = re.sub(r"[^\w.-]+", "-", mod_id or "mod").strip("-") or "mod"
    return "test/%s-%s" % (safe, stamp)


def _stage(source, scenario, repo, gh):
    """A throwaway clone with the two files the workflow reads. Returns its path;
    the caller removes it."""
    tmp = tempfile.mkdtemp(prefix="awt-lab-")
    gh(["repo", "clone", repo, tmp, "--", "--depth", "1"])
    os.makedirs(os.path.join(tmp, "mods"), exist_ok=True)
    with open(os.path.join(tmp, "mods", "active_mod.wh.cpp"), "w",
              encoding="utf-8") as handle:
        handle.write(source)
    # keep the template the lab ships, only replace the parts we control
    with open(os.path.join(tmp, "mods", "scenario.json"), "w",
              encoding="utf-8") as handle:
        json.dump(scenario, handle, indent=2, ensure_ascii=False)
    return tmp


def _commit_and_push(work, branch, mod_id, git, dry_run):
    git(["checkout", "-b", branch], cwd=work, dry_run=dry_run)
    git(["add", "mods/active_mod.wh.cpp", "mods/scenario.json"], cwd=work,
        dry_run=dry_run)
    git(_git_identity() + ["commit", "-m", "lab: %s (%s)" % (mod_id, branch)],
        cwd=work, dry_run=dry_run)
    git(["push", "origin", branch], cwd=work, dry_run=dry_run)


def _run_url(repo, run_id):
    return "https://github.com/%s/actions/runs/%s" % (repo, run_id)


def _latest_report(repo, ref="ci-results", gh=_gh):
    _rc, out = gh(["api", "repos/%s/contents/latest/report.md?ref=%s"
                   % (repo, ref), "--jq", ".content"])
    import base64
    return base64.b64decode(out.strip()).decode("utf-8", "replace")


def run_lab(source, mod_path, repo=DEFAULT_LAB, mod_id=None, scenario=None,
            wait=True, timeout=900, poll=20, dry_run=False, yes=False,
            out_dir=None, push="auto", gh=_gh, git=_git, sleep=time.sleep,
            now=time.time):
    """Upload, dispatch, wait, fetch. Returns (report_text or None, info).

    Refuses to push without `yes`: it writes to a repository outside this
    checkout and spends runner minutes. A clone is removed on every path.
    """
    if not yes and not dry_run:
        raise LabError("refusing to push to %s without --yes (it writes a "
                       "`test/...` branch there and spends about 10 CI minutes)"
                       % repo)
    mod_id = mod_id or _mod_id(source)
    scenario = scenario or build_scenario(source)
    branch = _branch_name(mod_id)
    info = {"repo": repo, "branch": branch, "workflow": LAB_WORKFLOW,
            "run_url": None, "report": None, "status": None, "dry_run": dry_run}

    info["push"] = push
    # A 403 on the lab is almost always the token's reach, not the command:
    # say so once, with the two things that actually fix it.
    permission_help = (
        "the token used here is not allowed to write to %s. Two ways forward: "
        "(a) let the Arena GitHub App write to that repository (install it on "
        "the repository, Contents: read and write), or (b) upload "
        "`mods/active_mod.wh.cpp` and `mods/scenario.json` from the `plan` "
        "output yourself and run the workflow from the Actions tab, then read "
        "the published report with `awt.labprep review`." % repo)
    work = None
    try:
        if push == "auto":
            # Try `git push` first (it keeps the lab's own files untouched) and
            # fall back to the Contents API, which some GitHub App tokens can do
            # when they cannot authenticate a plain push. Both are reported.
            try:
                work = _stage(source, scenario, repo, gh)
                _commit_and_push(work, branch, mod_id, git, dry_run)
                info["push"] = "git"
            except LabError as exc:
                # a clone can fail too (no network, no repo access): the API path
                # needs neither, so fall back on any git-side error.
                print("note: git push failed (%s); trying the contents API"
                      % str(exc).splitlines()[0][:200], file=sys.stderr)
                try:
                    _push_via_api(repo, branch, source, scenario, gh, dry_run)
                except LabError as api_exc:
                    raise LabError("%s [%s]"
                                   % (permission_help, api_exc))
                info["push"] = "api"
        elif push == "git":
            try:
                work = _stage(source, scenario, repo, gh)
                _commit_and_push(work, branch, mod_id, git, dry_run)
            except LabError as exc:
                raise LabError("%s [%s]" % (permission_help, exc))
        else:
            try:
                _push_via_api(repo, branch, source, scenario, gh, dry_run)
            except LabError as exc:
                raise LabError("%s [%s]" % (permission_help, exc))
        if dry_run:
            info["branch"] = branch
        gh(["workflow", "run", LAB_WORKFLOW, "--repo", repo, "--ref", branch],
           dry_run=dry_run)
        if dry_run:
            gh(["run", "list", "--repo", repo, "--branch", branch, "--limit",
                "1", "--json", "databaseId,status,conclusion"], dry_run=True)
            return None, info

        if not wait:
            info["status"] = "dispatched"
            return None, info

        deadline = now() + timeout
        run_id = None
        while now() < deadline:
            sleep(poll)
            _rc, out = gh(["run", "list", "--repo", repo, "--branch", branch,
                           "--limit", "1", "--json",
                           "databaseId,status,conclusion"])
            try:
                runs = json.loads(out or "[]")
            except ValueError:
                continue
            if not runs:
                continue
            current = runs[0]
            run_id = current.get("databaseId")
            if current.get("status") == "completed":
                info["status"] = current.get("conclusion") or "completed"
                break
        if run_id:
            info["run_url"] = _run_url(repo, run_id)
        if info["status"] in (None, "queued", "in_progress"):
            raise LabError("the run did not finish within %ds: watch %s"
                           % (timeout, info["run_url"] or "the workflow page"))
        # The report is published even when the run fails (if: always()).
        try:
            report = _latest_report(repo, gh=gh)
        except LabError as exc:
            raise LabError("the run finished with %r but no report.md could be "
                           "fetched: %s" % (info["status"], exc))
        info["report"] = report
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
            path = os.path.join(out_dir, "report.md")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(report)
            info["report_path"] = path
        return report, info
    finally:
        if work and not dry_run:
            shutil.rmtree(work, ignore_errors=True)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="awt.labprep",
        description="Prepare a scenario for a Windows lab and read its results "
                    "next to the static review.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="write scenario.json + the mod to a directory")
    p_plan.add_argument("mod")
    p_plan.add_argument("--out", default="lab")
    p_plan.add_argument("--warmup", type=int, default=20)

    p_run = sub.add_parser(
        "run", help="push the mod to the lab, run the workflow, read the report")
    p_run.add_argument("mod")
    p_run.add_argument("--repo", default=DEFAULT_LAB,
                       help="the lab repository (default: %(default)s)")
    p_run.add_argument("--id", default=None,
                       help="mod id used in the branch name (default: @id)")
    p_run.add_argument("--yes", action="store_true",
                       help="required: this pushes to the lab repository and "
                            "spends about 10 CI minutes")
    p_run.add_argument("--dry-run", action="store_true",
                       help="print the git/gh commands, touch nothing")
    p_run.add_argument("--push", default="auto", choices=["auto", "git", "api"],
                       help="how to create the test branch: `git push` (default "
                            "falls back to the API), or the Contents API only")
    p_run.add_argument("--no-wait", action="store_true",
                       help="dispatch and return; read the report later")
    p_run.add_argument("--timeout", type=int, default=900)
    p_run.add_argument("--poll", type=int, default=20)
    p_run.add_argument("--out-dir", default=None,
                       help="write report.md here (default: print it)")
    p_run.add_argument("--json", default=None)
    p_run.add_argument("--quiet", action="store_true")

    p_review = sub.add_parser("review", help="summarise a lab report.md")
    p_review.add_argument("report")
    p_review.add_argument("--mod", default=None,
                          help="the .wh.cpp that was run, to cross-check the "
                               "static crash/hang candidates")
    p_review.add_argument("--artifacts", default=None,
                          help="directory holding diagnostics.json, mod-log.txt, "
                               "screenshots next to the report")
    p_review.add_argument("--json", default=None)

    args = ap.parse_args(argv)
    if args.cmd == "run":
        try:
            with open(args.mod, encoding="utf-8", errors="replace") as handle:
                source = handle.read()
        except OSError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        try:
            report, info = run_lab(source, args.mod, repo=args.repo,
                                   mod_id=args.id, wait=not args.no_wait,
                                   timeout=args.timeout, poll=args.poll,
                                   dry_run=args.dry_run, yes=args.yes,
                                   out_dir=args.out_dir, push=args.push)
        except LabError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        if args.json:
            with open(args.json, "w", encoding="utf-8") as handle:
                json.dump(info, handle, indent=2, ensure_ascii=False)
        if not args.quiet:
            print("branch:   %s" % info["branch"], file=sys.stderr)
            if info["run_url"]:
                print("run:      %s" % info["run_url"], file=sys.stderr)
            print("status:   %s" % (info["status"] or "dispatched"),
                  file=sys.stderr)
        if report is None:
            if not args.dry_run:
                print("dispatched; read the report later with "
                      "`awt.labprep review` once ci-results is updated",
                      file=sys.stderr)
            return 0
        text, _info = compose(report, source=source)
        sys.stdout.write(text + "\n")
        return 0

    if args.cmd == "plan":
        try:
            with open(args.mod, encoding="utf-8", errors="replace") as handle:
                source = handle.read()
        except OSError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
        scenario, target, notes = plan(source, args.mod, args.out, args.warmup)
        print("scenario: %s" % scenario)
        print("mod:      %s" % target)
        print("notes:    %s" % notes)
        print("Upload them as mods/scenario.json and mods/active_mod.wh.cpp; "
              "see the notes file. Nothing here runs the mod.")
        return 0

    try:
        with open(args.report, encoding="utf-8", errors="replace") as handle:
            report_text = handle.read()
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    source = None
    if args.mod:
        try:
            with open(args.mod, encoding="utf-8", errors="replace") as handle:
                source = handle.read()
        except OSError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
    artifacts = []
    if args.artifacts and os.path.isdir(args.artifacts):
        artifacts = sorted(os.listdir(args.artifacts))
    text, info = compose(report_text, artifacts, source)
    sys.stdout.write(text + "\n")
    if args.json:
        with open(args.json, "w", encoding="utf-8") as handle:
            json.dump(info, handle, indent=2, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
