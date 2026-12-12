"""Reconstructed Windhawk AI-review prompt, plus a local defect scan.

Windhawk's `/ai-review` bot (`ramensoftware/windhawk-mods`) does not publish its
prompt. This module does not pretend to have it. It reconstructs the *behaviour*
from 17 published review comments (see docs/mod-review-prompt.md), turns that
behaviour into an explicit prompt skeleton, and fills the skeleton with the
evidence a reviewer would have had (metadata, source line numbers, static
checks, API inventory, shell surfaces, detected risk patterns).

    python3 -m awt.reviewprompt mod.wh.cpp                    # prompt to stdout
    python3 -m awt.reviewprompt mod.wh.cpp --out review.md     # write a packet
    python3 -m awt.reviewprompt mod.wh.cpp --json scan.json    # findings only
    python3 -m awt.reviewprompt mod.wh.cpp --profile update    # update PR
    python3 -m awt.cli review mod.wh.cpp                       # same entry point

Exit codes: 0 = prompt produced, 2 = usage/IO error. Findings are advisory
heuristics over source text; they never prove a defect and never prove absence.

The heuristic catalog mirrors the mistakes that recur in the published reviews.
Each entry carries `confidence`: `observed` (the reviewers raised it, with the
phrasing quoted in docs/mod-review-prompt.md), `documented` (stated in the
Windhawk wiki) or `inferred` (a plausible consequence, not seen verbatim).
"""
import argparse
import json
import os
import re
import sys

from . import analyzer, fidelity, metadata, shellsurfaces, staticchecks

# --- the checklist the reviews actually follow -----------------------------

CATEGORIES = (
    ("lifetime", "Lifetime and unload safety",
     "Wh_ModInit/Wh_ModAfterInit/Wh_ModUninit, threads, hooks, code that can "
     "run after the DLL is unmapped, globals and process shutdown."),
    ("init", "Init-time side effects",
     "What runs inside Wh_ModInit: COM apartments, shell namespace objects, "
     "registry, file and network I/O, dialogs, before the host has started."),
    ("threads", "Threads, blocking and deadlocks",
     "Joins, INFINITE waits, SendMessage, AttachThreadInput, input queues, "
     "what happens when the host or a target app hangs."),
    ("hooks", "Hook correctness",
     "Calling convention, original-function fallback, hook granularity, "
     "symbol hooks per module, subclassing, cross-thread subclassing."),
    ("hotpath", "Cost on hot paths",
     "Hooks on functions the host calls constantly, per-call syscalls, locks, "
     "allocations, timers that poll when the feature is off."),
    ("sideeffects", "Side effects outside the process",
     "Registry writes, persistent system settings, process creation, network, "
     "clipboard, input injection, elevation."),
    ("settings", "Settings and features",
     "Every setting actually gates its work, reload vs. re-read, defaults, "
     "dead code when a feature is off, unused settings, wrong types."),
    ("ui", "UI, DPI and localisation",
     "Per-monitor DPI, scaling, theme, fonts, hardcoded text, matching on "
     "localised strings, resize and multi-monitor geometry."),
    ("docs", "Metadata, README and submission",
     "Metadata validity, @include/@architecture, tool-mod rules, README "
     "disclosure of side effects, screenshots for visible changes, changelog."),
    ("scope", "Scope and overlap",
     "Does the mod belong in the catalog, does it duplicate an existing mod, "
     "does the PR do one thing."),
)

SEVERITIES = (
    ("blocking", "A defect a human reviewer would send back: crash, hang, "
                 "corruption, or a claim the code does not support."),
    ("maintainer", "A policy question the author cannot decide alone "
                   "(persistent changes, network access, overlap, elevation)."),
    ("optional", "Polish that does not affect users."),
    ("note", "Descriptive observation, no action requested."),
)

# --- heuristic catalog ------------------------------------------------------
# Every rule is a regex over comment-stripped source unless `raw` is set.
# `where` limits a rule to a named region of the file.

RULES = (
    {
        "id": "init.shell_work",
        "category": "init",
        "severity": "blocking",
        "confidence": "observed",
        "title": "COM / shell work inside Wh_ModInit",
        "pattern": r"\b(CoInitializeEx|CoCreateInstance|CoCreateInstanceFromApp|"
                   r"SHParseDisplayName|SHBindToParent|GetUIObjectOf|"
                   r"IShellFolder|ShellExecute(?:Ex)?[AW]?)\s*\(",
        "in": "modinit",
        "why": "Wh_ModInit runs on the host's main thread before the host itself "
               "has started executing. Instantiating shell objects or a COM "
               "apartment there races the host's own initialisation.",
        "fix": "Move the probe to a thread of your own that runs after the host "
               "is up (or to Wh_ModAfterInit / a lazy first use), then call "
               "Wh_ApplyHookOperations().",
    },
    {
        "id": "init.registry_or_fs",
        "category": "init",
        "severity": "optional",
        "confidence": "documented",
        "title": "Registry/file/network access from Wh_ModInit",
        "pattern": r"\b(CreateFile[AW]?|"
                   r"GetDiskFreeSpaceEx[AW]|CreateProcess[AW]?|"
                   r"InternetOpen[AW]?|WinHttpOpen|socket)\s*\(",
        "in": "modinit",
        "why": "Slow or failing I/O at init delays the host's start, and some "
               "APIs (e.g. removable-media probes) can raise a modal dialog "
               "before the host sets SEM_FAILCRITICALERRORS.",
        "fix": "Do the I/O after init, guard it with SetThreadErrorMode, and "
               "never touch removable media at startup.",
    },
    {
        "id": "lifecycle.no_uninit_with_threads",
        "category": "lifetime",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Threads created but no Wh_ModUninit to join them",
        "pattern": r"\bstd::(?:j?thread|async)\b|\bCreateThread\s*\(|"
                   r"\b_beginthreadex\s*\(|\bstd::thread\s*\(", 
        "requires_absent": r"\bWh_ModUninit\s*\(",
        "why": "Without Wh_ModUninit the thread keeps running in unmapped code "
               "after disable or update, which crashes the host.",
        "fix": "Keep the thread handle, set a stop event, and join it in "
               "Wh_ModUninit (before the DLL is unloaded).",
    },
    {
        "id": "lifecycle.infinite_join",
        "category": "lifetime",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Unbounded wait in Wh_ModUninit",
        "pattern": r"\bWaitForSingleObject(?:Ex)?\s*\([^)]*\bINFINITE\b",
        "in": "uninit",
        "why": "If the joined work is itself blocked (a UAC prompt, a hung app, "
               "a modal dialog the mod opened), disable/update hangs forever.",
        "fix": "Keep the blocking operation from blocking (drop the wait, hand "
               "it off, add a timeout and a documented fallback).",
    },
    {
        "id": "lifecycle.detached_thread",
        "category": "lifetime",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Fire-and-forget thread",
        "pattern": r"\.detach\s*\(\s*\)|\bCloseHandle\s*\(\s*(?:g_|[A-Za-z_]+)?"
                   r"[hH](?:Thread|andle)\w*\s*\)",
        "in": "any",
        "why": "A detached thread outlives Wh_ModUninit: it executes unmapped "
               "code if the mod is disabled while it runs.",
        "fix": "Join every thread you start; if it can outlive the mod, it must "
               "be able to observe a stop flag first.",
    },
    {
        "id": "lifecycle.global_container",
        "category": "lifetime",
        "severity": "blocking",
        "confidence": "documented",
        "title": "Non-trivial global whose destructor runs at process exit",
        "pattern": r"^\s*(?:static\s+)?std::(?:unordered_)?(?:map|set|vector|"
                   r"wstring|string)\b[^;{]*;",
        "raw": True,
        "why": "At host process exit Wh_ModUninit is NOT called, but global "
               "destructors are, under the loader lock. A hook that reaches such "
               "a container during detach touches a destroyed object.",
        "fix": "Wrap it in std::optional<T> with [[clang::no_destroy]] and "
               "reset() it explicitly in Wh_ModUninit.",
    },
    {
        "id": "threads.attach_thread_input",
        "category": "threads",
        "severity": "blocking",
        "confidence": "observed",
        "title": "AttachThreadInput to a foreign thread",
        "pattern": r"\bAttachThreadInput\s*\(",
        "why": "Attaching to another process's input thread shares one queue: a "
               "hung app freezes the host's UI.",
        "fix": "Use SetForegroundWindow from a context that already has the "
               "rights, or an empty SendInput before it.",
    },
    {
        "id": "threads.sendmessage_blocking",
        "category": "threads",
        "severity": "optional",
        "confidence": "observed",
        "title": "Blocking SendMessage to another thread",
        "pattern": r"\bSendMessage[AW]?\s*\(",
        "why": "SendMessage waits for the target thread; combine it with a "
               "timeout-based design or you inherit its hangs.",
        "fix": "Prefer SendMessageTimeout with a deadline, or post and "
               "synchronise with an event you can time out.",
    },
    {
        "id": "threads.timer_null_window",
        "category": "threads",
        "severity": "blocking",
        "confidence": "observed",
        "title": "SetTimer(nullptr, ...) returns a new id",
        "pattern": r"SetTimer\s*\(\s*(?:nullptr|NULL|0)\s*,",
        "why": "A thread timer ignores the id you pass (unless it already "
               "exists) and returns a generated one; comparing WM_TIMER wParam "
               "against your constant makes the branch dead code.",
        "fix": "Store the returned id and compare against that.",
    },
    {
        "id": "threads.race_shared_globals",
        "category": "threads",
        "severity": "optional",
        "confidence": "observed",
        "title": "Plain global written from one thread, read from another",
        "pattern": r"\bstd::thread\b",
        "requires_absent": r"\bstd::atomic\b|\bstd::mutex\b|\bSRWLOCK\b|CriticalSection",
        "why": "Torn reads and reordering are undefined behaviour; the reviews "
               "routinely ask for std::atomic on cross-thread flags.",
        "fix": "Make shared flags std::atomic and shared containers mutex-guarded.",
    },
    {
        "id": "hooks.cross_thread_subclass",
        "category": "hooks",
        "severity": "optional",
        "confidence": "observed",
        "title": "GWL_WNDPROC / SetWindowSubclass instead of the Windhawk helper",
        "pattern": r"\bSetWindowLong(?:Ptr)?[AW]?\s*\([^;]*GWLP?_WNDPROC|"
                   r"\bSetWindowSubclass\s*\(",
        "why": "SetWindowSubclass cannot subclass across threads; the Windhawk "
               "wrapper exists for that case and the upstream validator flags "
               "GWL_WNDPROC as a review item.",
        "fix": "Use WindhawkUtils::SetWindowSubclassFromAnyThread.",
    },
    {
        "id": "hooks.legacy_symbol_api",
        "category": "hooks",
        "severity": "optional",
        "confidence": "documented",
        "title": "Legacy symbol APIs",
        "pattern": r"\bWh_FindFirstSymbol\b|\bWh_FindNextSymbol\b|"
                   r"\bWh_SetFunctionHookT\b|\bInternalWh\w*\b|\bWH_MOD\b",
        "why": "Upstream's validator lists these as manual-review items; "
               "WindhawkUtils::HookSymbols / SetFunctionHook are the supported "
               "shapes.",
        "fix": "Use WindhawkUtils::HookSymbols with one SYMBOL_HOOK array per "
               "module, and WindhawkUtils::SetFunctionHook.",
    },
    {
        "id": "hooks.hooksymbols_per_module",
        "category": "hooks",
        "severity": "optional",
        "confidence": "observed",
        "title": "HookSymbols called repeatedly for the same module",
        "pattern": r"\bWindhawkUtils::HookSymbols\s*\(",
        "count_over": 1,
        "why": "Each extra call for a module invalidates that module's symbol "
               "cache, so symbols are re-resolved on every host start.",
        "fix": "One SYMBOL_HOOK array and one HookSymbols call per target module.",
    },
    {
        "id": "hotpath.registry_enum",
        "category": "hotpath",
        "severity": "maintainer",
        "confidence": "observed",
        "title": "Hooks on registry enumeration / very hot APIs",
        "pattern": r"\b(RegEnum(?:Key|Value)\w*|RegQueryInfoKey\w*|RegQueryValueEx\w*|"
                   r"RegCloseKey|CreateProcess[AW]?|GetProcAddress|LoadLibrary[AW]?)\b",
        "why": "The host calls these constantly. Any bookkeeping (a lock, a path "
               "build, a syscall) is paid by every user, even with the feature "
               "off.",
        "fix": "Install such hooks only when the feature is enabled "
               "(Wh_ModSettingsChanged with *bReload = TRUE), and keep the hook "
               "body to a set lookup.",
    },
    {
        "id": "sideeffects.registry_write",
        "category": "sideeffects",
        "severity": "maintainer",
        "confidence": "observed",
        "title": "Persistent registry write",
        "pattern": r"\bReg(?:Set|Create)Key\w*\s*\(|\bRegSetValue\w*\s*\(",
        "why": "A write that outlives the mod has to be disclosed and reverted; "
               "the reviews escalate these to the maintainer.",
        "fix": "Prefer a virtual view (hook the readers) or delete the keys in "
               "Wh_ModUninit and state the residue in the README.",
    },
    {
        "id": "sideeffects.system_setting",
        "category": "sideeffects",
        "severity": "maintainer",
        "confidence": "observed",
        "title": "Change to a persistent system setting",
        "pattern": r"\bSystemParametersInfo\w*\s*\(|\bPowerSetActive\w*|"
                   r"\bSetDefaultEndpoint\b|\bSetDisplayConfig\b",
        "why": "These survive the mod unless something restores them; the "
               "reviewer asks what restores them, and when.",
        "fix": "Record the previous value, restore it on unload and on next "
               "start, and document the window where it can be left behind.",
    },
    {
        "id": "sideeffects.process_creation",
        "category": "sideeffects",
        "severity": "maintainer",
        "confidence": "observed",
        "title": "Starts processes (and how often)",
        "pattern": r"\b(?:CreateProcess[AW]?|ShellExecute(?:Ex)?[AW]?|WinExec)\s*\(",
        "why": "Spawning is a side effect users notice: the reviews call out a "
               "tool started every few seconds, and elevation via runas.",
        "fix": "Batch or cache the call, avoid a timer that spawns, and disclose "
               "it in the README.",
    },
    {
        "id": "sideeffects.network",
        "category": "sideeffects",
        "severity": "maintainer",
        "confidence": "observed",
        "title": "Network access",
        "pattern": r"\b(WinHttpOpen|WinHttpConnect|InternetOpen[AW]?|"
                   r"HttpSendRequest\w*|URLDownloadToFile\w*|socket|connect|"
                   r"sendto|recvfrom)\s*\(",
        "why": "Every review that touched the network asked: which host, what "
               "is sent, how often, is it on by default, how is it disclosed. "
               "Network access needs the maintainer's approval.",
        "fix": "Substitute a table here: host, payload, interval, default, "
               "opt-out, README paragraph.",
    },
    {
        "id": "sideeffects.input_injection",
        "category": "sideeffects",
        "severity": "optional",
        "confidence": "observed",
        "title": "Synthetic input",
        "pattern": r"\b(SendInput|keybd_event|mouse_event|SetCursorPos)\s*\(",
        "why": "Injected input reaches other applications and can fight with "
               "the user's own input.",
        "fix": "Scope it, make it opt-in, and log when it fires.",
    },
    {
        "id": "sideeffects.module_pin",
        "category": "sideeffects",
        "severity": "optional",
        "confidence": "observed",
        "title": "Pinned module reference never released",
        "pattern": r"GET_MODULE_HANDLE_EX_FLAG_PIN|GetModuleHandleEx\w*",
        "requires_absent": r"\bFreeLibrary\s*\(",
        "why": "GetModuleHandleExW increments a reference count; forgetting the "
               "FreeLibrary leaks one per enable/disable cycle.",
        "fix": "Release the handle in Wh_ModUninit (hooks are already removed).",
    },
    {
        "id": "sideeffects.string_leak",
        "category": "sideeffects",
        "severity": "optional",
        "confidence": "observed",
        "title": "Wh_GetStringSetting without Wh_FreeStringSetting",
        "pattern": r"\bWh_GetStringSetting\s*\(",
        "requires_absent": r"\bWh_FreeStringSetting\s*\(|\bWindhawkUtils::StringSetting\b",
        "why": "Every Wh_GetStringSetting allocates; the reviews ask for the "
               "RAII wrapper or a matching free.",
        "fix": "Use WindhawkUtils::StringSetting, or free every value.",
    },
    {
        "id": "ui.hardcoded_localised_text",
        "category": "ui",
        "severity": "optional",
        "confidence": "observed",
        "title": "Hardcoded text and matching on localised strings",
        "pattern": r'L"([^"\\]|\\.)*[^\x00-\x7F]([^"\\]|\\.)*"',
        "raw": True,
        "why": "The reviews flag literal fallback strings in one language and "
               "any logic that compares against a localised caption.",
        "fix": "Use English defaults or the system's own strings; find a "
               "non-textual signal for detection.",
    },
    {
        "id": "ui.dpi",
        "category": "ui",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Drawing/window geometry without DPI handling",
        "pattern": r"\b(CreateWindowEx[AW]?|SetWindowPos|GetSystemMetrics|"
                   r"MoveWindow|GetWindowRect)\s*\(",
        "requires_absent": r"\bGetDpiForWindow\b|\bGetDpiForMonitor\b|"
                           r"\bGetDpiForSystem\b|\bDPI_AWARENESS\b|"
                           r"\bSetProcessDpiAwareness",
        "why": "At 125 % and above, pixel constants drift: the reviews found "
               "popups painted in the wrong place and unscaled panels.",
        "fix": "Derive every size from GetDpiForWindow(hwnd) and re-layout on "
               "WM_DPICHANGED and WM_SETTINGCHANGE.",
    },
    {
        "id": "ui.msg_only_window",
        "category": "ui",
        "severity": "optional",
        "confidence": "observed",
        "title": "FindWindowW used for a child or own-process window",
        "pattern": r"\bFindWindow[AW]?\s*\(",
        "why": "FindWindow only searches top-level windows; a window owned by "
               "another host process or a child will not be found.",
        "fix": "Use FindWindowExW(HWND_MESSAGE, ...) for a message-only window, "
               "or EnumWindows with a PID filter.",
    },
    {
        "id": "hooks.unchecked_install",
        "category": "hooks",
        "severity": "optional",
        "confidence": "inferred",
        "title": "Hook install result ignored",
        "pattern": r"^\s*(?:WindhawkUtils::)?Set(?:Function)?Hook\s*\([^;]*\)\s*;",
        "raw": True,
        "why": "A hook that failed to install looks exactly like a hook whose "
               "API is never called; the reviews ask for a log and a retry path.",
        "fix": "Check the result, log it with Wh_Log, and keep a retry path "
               "(a one-shot flag set unconditionally hides a first failure).",
    },
    {
        "id": "docs.readme_no_screenshot",
        "category": "docs",
        "severity": "optional",
        "confidence": "observed",
        "title": "Visible change without a screenshot",
        "pattern": r"^\s*//\s*@name\b",
        "raw": True,
        "requires_absent": r"(?i)!\s*\[[^\]]*\]\((https?://[^)]+\.(?:png|gif|jpg|jpeg|webp))",
        "requires_present": r"\b(CreateWindowEx[AW]?|DrawText\w*|TextOut[AW]?|"
                            r"FillRect|BitBlt|WM_PAINT|Direct2D|ID2D1|DwmSetWindow\w+)\s*\(",
        "why": "For a mod that changes what users see, the reviews ask for a "
               "GIF or before/after image from an allowed host.",
        "fix": "Add an image from i.imgur.com or raw.githubusercontent.com.",
    },
    {
        "id": "docs.tool_mod_boilerplate",
        "category": "docs",
        "severity": "optional",
        "confidence": "observed",
        "title": "Tool mod: boilerplate or metadata deviation",
        "pattern": r"\bWH_TOOL_MOD\b|\bWhTool_ModInit\b",
        "why": "The reviews compare the launcher against the wiki snippet "
               "verbatim, and reject @architecture on tool mods.",
        "fix": "Copy the wiki snippet verbatim; explain any deviation in the PR.",
    },
)


# --- helpers ---------------------------------------------------------------

_TOKENS = re.compile(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'', re.S)


def _strip_comments(source):
    """Blank out comments while preserving every offset and newline.

    Offsets must map 1:1 onto the original file, otherwise a finding cannot
    cite a line number of the reviewed file.
    """
    def blank(match):
        text = match.group()
        if not text.startswith(("//", "/*")):
            return text
        return "".join("\n" if ch == "\n" else " " for ch in text)

    return _TOKENS.sub(blank, source)


def _region(source, name):
    """Return the text of one lifecycle function, by brace matching."""
    pattern = {
        "modinit": r"\bBOOL\s+(?:WINAPI\s+)?Wh_ModInit\s*\(",
        "afterinit": r"\bvoid\s+(?:WINAPI\s+)?Wh_ModAfterInit\s*\(",
        "uninit": r"\bvoid\s+(?:WINAPI\s+)?Wh_ModUninit\s*\(",
        "settings": r"\b(?:void|BOOL)\s+(?:WINAPI\s+)?Wh_ModSettingsChanged\s*\(",
    }.get(name)
    if not pattern:
        return ""
    m = re.search(pattern, source)
    if not m:
        return ""
    start = source.find("{", m.end())
    if start < 0:
        return ""
    depth = 0
    for i in range(start, len(source)):
        c = source[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return source[m.start():i + 1]
    return source[m.start():]


def _line_of(source, offset):
    return source.count("\n", 0, offset) + 1


def _line_text(source, line):
    lines = source.splitlines()
    return lines[line - 1].strip()[:160] if 0 < line <= len(lines) else ""


def scan(source):
    """Run the heuristic catalog. Findings are candidates, not proof."""
    code = _strip_comments(source)
    regions = {name: _region(code, name) for name in
               ("modinit", "afterinit", "uninit", "settings")}
    findings = []
    for rule in RULES:
        haystack = source if rule.get("raw") else code
        if rule.get("in") and rule["in"] != "any":
            region = regions.get(rule["in"])
            if not region:
                continue
            haystack = region
        if rule.get("requires_absent") and re.search(rule["requires_absent"],
                                                     code, re.I | re.M):
            continue
        if rule.get("requires_present") and not re.search(rule["requires_present"],
                                                          source, re.M):
            continue
        matches = list(re.finditer(rule["pattern"], haystack, re.M))
        if not matches:
            continue
        if rule.get("count_over") and len(matches) <= rule["count_over"]:
            continue
        lines = []
        for m in matches:
            off = m.start()
            line = _line_of(haystack, off)
            if rule.get("in") and rule["in"] != "any":
                # map back into the whole file for a real line number
                base = code.find(regions[rule["in"]])
                line = _line_of(source, base) + line - 1 if base >= 0 else line
            if line not in lines:
                lines.append(line)
        findings.append({
            "id": rule["id"],
            "category": rule["category"],
            "severity": rule["severity"],
            "confidence": rule["confidence"],
            "title": rule["title"],
            "lines": lines[:8],
            "occurrences": len(matches),
            "why": rule["why"],
            "fix": rule["fix"],
            "sample": _line_text(source, lines[0]) if lines else "",
        })
    order = {"blocking": 0, "maintainer": 1, "optional": 2, "note": 3}
    findings.sort(key=lambda f: (order[f["severity"]], f["lines"] or [10 ** 9]))
    return findings


def _describe(source, path=None):
    meta = metadata.parse_metadata(source)
    raw = meta.get("raw") or {}
    checks = staticchecks.run_checks(source, path)["checks"]
    apis = fidelity.api_inventory(source)["apis"]
    surfaces = shellsurfaces.analyze(source, meta)["surfaces"]
    analysis = analyzer.analyze(_strip_comments(source))
    return {
        "metadata": {
            "id": raw.get("id"), "name": raw.get("name"),
            "version": raw.get("version"), "author": raw.get("author"),
            "description": raw.get("description"),
            "include": meta.get("include"), "exclude": meta.get("exclude"),
            "architecture": raw.get("architecture"),
            "compilerOptions": meta.get("compilerOptions"),
            "lines": source.count("\n") + 1,
        },
        "static_checks": checks,
        "apis": apis,
        "surfaces": surfaces,
        "analysis": analysis,
        "has_readme": bool(re.search(r"^\s*//\s*-{3,}|^\s*//\s*#", source, re.M)),
        "tool_mod": bool(re.search(r"\bWH_TOOL_MOD\b|\bWhTool_ModInit\b", source)),
        "lifecycle": {name: bool(_region(_strip_comments(source), name))
                      for name in ("modinit", "afterinit", "uninit", "settings")},
    }


def _finding_block(findings):
    if not findings:
        return ("_No heuristic risk pattern matched. This is not a clean bill of "
                "health: the catalog is a list of recurring mistakes, not a "
                "proof of correctness._")
    out = []
    for f in findings:
        where = ", ".join(str(n) for n in f["lines"]) or "?"
        out.append("**%s** — %s (lines %s, %s, %s)\n\n"
                   "- why: %s\n- fix: %s"
                   % (f["title"], f["id"], where, f["severity"], f["confidence"],
                      f["why"], f["fix"]))
    return "\n\n".join(out)


PROMPT_TEMPLATE = """\
# Reconstructed Windhawk AI-review prompt — `{mod_id}`

> Reconstruction, not the upstream prompt. It was derived from 17 published
> `/ai-review` comments in `ramensoftware/windhawk-mods` (2026-12-12), the wiki
> pages the comments cite, and upstream's `pr_validation.py`. See
> `docs/mod-review-prompt.md` for which sentence of the output each rule comes
> from, and for what cannot be reconstructed.

## Role

You are the Windhawk submission reviewer for `ramensoftware/windhawk-mods`. You
review a single pull request that adds or updates exactly one
`mods/<mod-id>.wh.cpp`. You read the whole file at the review commit, not just
the diff, and you cite line numbers of that commit. You are advisory: a human
maintainer decides. You never approve, never say "will be merged", and never
claim that you ran the mod.

## Inputs you are given

- the mod source at commit `{commit_placeholder}`, with line numbers;
- the PR description (changelog for updates, authorship section for new mods);
- the mod id and the merged version it would replace, if any;
- the earlier reviews on this pull request, if any;
- the wiki: Mod lifetime, Global objects and process shutdown, Mods as tools,
  Injection targets, Overlap with existing mods, Creating a new mod.

Static evidence gathered here, before your review (this bench, not upstream):

```json
{evidence}
```

Heuristic risk patterns found in this file (`scan`; candidates, not verdicts):

{finding_block}

## Method

1. Map the file first: metadata, README, settings, helpers, hooks, threads,
   entry points. You will reproduce this as *Code regions*.
2. List every side effect that reaches outside the mod's own process: file,
   registry (read/write), network, IPC, process creation, injected input,
   system settings, other processes' windows. You will reproduce this as *Side
   effects of interest*, one bullet per region, with line numbers.
3. Walk the checklist below in this order and only report what the code
   actually shows.
4. Separate what the author must fix from what the maintainer must decide from
   what is optional. Never mix the three.
5. Re-check the claims the PR makes against the code. If a fix does not address
   the reported symptom, or a stated rationale does not apply to the function it
   is written next to, say so plainly and explain why.
6. For every earlier review item, state whether it is resolved, partially
   resolved, or still open — quoting the item.

## Checklist

{checklist}

## Output format

Reproduce this structure exactly (it is what the bot posts):

```
### Submission review

_Note: This review was done by Claude. Due to the amount of submissions, doing a
fully manual review for each pull request is no longer feasible. Thank you for
understanding._

Remember: The AI reviewer can be wrong - it may misread code, flag correct code
as broken, or suggest changes that make things worse. Treat its findings as
suggestions to verify, not as instructions to follow blindly. You're responsible
for the code you submit, so if a finding doesn't hold up, say so instead of
changing working code to satisfy it.

Please address the following issues. The items in the collapsed sections are
optional, so it's your call whether to address them.

---

<one paragraph: the direction of the change, and what the rest of the round
looks like>

**1. <finding as a sentence, with (lines A–B)>**

<what the code does, with the quoted snippet, why it is wrong, and what the
consequence is for the user or for the host process>

<concrete fix, as a code block when it is short>

**2. ...**

<details><summary>Optional improvements</summary>
<p>

Minor polish — none of this affects users, so it's your call.

- **<title>** (<lines>): <observation and fix>

</p>
</details>

<details><summary>Functionality notes</summary>
<p>

Non-critical observations and ideas about the feature behavior itself.

- **<title>**: <observation>

</p>
</details>

<details><summary>Code overview</summary>
<p>

For the maintainer: a map of the mod and what it touches outside its own
process. Descriptive only — anything that needs a change is listed above. Line
numbers refer to the mod source at commit `<sha>`. 🟢 added / 🟡 updated /
⚪ unchanged, compared to the currently merged version.

**Code regions**

- Line A–B: <what this region is>

**Side effects of interest**

- Line A–B: <kind>: <what it touches, when, and under which setting>

</p>
</details>

---

**Next steps:**

* `/ai-review` - after pushing fixes, to get a review of the updated code. You
  can repeat this as many times as you need, but each review is thorough and
  usually there's no need for more than 2-3 iterations.
* `/ready-for-reviewer` - once you're satisfied with the state of the pull
  request, to hand it over to a human reviewer. If some findings above are left
  unaddressed, add a short note explaining why.

See the [review process](https://github.com/ramensoftware/windhawk/wiki/Mod-submission-review-process) for details.

Important: Each reply that was generated by AI must be disclosed by including
the following text in the reply: "Generated by AI. Model: (ai-model-name)".
```

## Hard rules

- Cite line numbers of the reviewed commit. Never invent a line number; if you
  are unsure, name the function instead.
- No finding without a quoted or paraphrased snippet that shows it. "This might
  be a problem" is not a finding.
- If nothing blocks, say "No blocking issues. This looks good to merge." and
  keep the rest to notes.
- Do not propose a change that only silences the reviewer. Say when the reviewer
  may be wrong.
- Never write "verified", "tested" or "works" for anything you did not execute.
  Say what would have to be executed, and by whom.
- Escalate, do not decide: persistent changes, network access, elevation,
  overlap with an existing mod, and anything that changes another application's
  behaviour are the maintainer's call. Lay out the facts and the options.
- If the change is a programmatic refactor of an existing mod, compare against
  the merged version and mark regions 🟢 added / 🟡 updated / ⚪ unchanged.
- Respect licensing: never copy code from the catalog into the mod, and flag
  third-party code whose licence the author did not state.

## What this packet cannot tell you

{limits}
"""

CHECKLIST_RENDER = "\n".join(
    "### %s — %s\n\n%s\n" % (cid.capitalize(), title, why)
    for cid, title, why in CATEGORIES
)


def build_prompt(source, path=None, profile="new", commit="(the reviewed commit)"):
    described = _describe(source, path)
    findings = scan(source)
    limits = [
        "- It is not the upstream prompt and cannot reproduce its model, its "
        "context window or its willingness to be wrong.",
        "- It cannot run the mod: compilation on Windhawk 1.6.1/1.7.x/2.0, "
        "injection into the real host, DPI and theme behaviour on a real "
        "desktop are outside any local tool.",
        "- Upstream also runs `pr_validation.py` (deterministic) and a human "
        "reviewer; the prompt here only approximates the free-text part.",
        "- The risk scan is regex over comment-stripped text: macros, `#if`, "
        "templates and code built by concatenation can hide or invent matches. "
        "A match is a candidate, never a proof of correctness, and no match is "
        "not a clean bill of health either.",
        "- A model given this prompt can still be confidently wrong, as the "
        "wiki warns. Verify every finding against the code before acting.",        "- Nothing in this packet upgrades a verdict: compilation, injection and "
        "runtime behaviour stay `not_executed` until something really runs "
        "them.",
    ]
    if profile == "update":
        limits.append("- For an update, compare against the merged version of the "
                      "same mod id: this packet only sees the file you passed.")
    return PROMPT_TEMPLATE.format(
        mod_id=described["metadata"]["id"] or os.path.basename(path or "mod"),
        commit_placeholder=commit,
        evidence=json.dumps(described, indent=2, ensure_ascii=False),
        finding_block=_finding_block(findings),
        checklist=CHECKLIST_RENDER,
        limits="\n".join(limits),
    ), findings, described


REPORT_SCHEMA = {
    "schema": 1,
    "tool": "awt.reviewprompt",
    "produces": {
        "--out": "markdown prompt packet: role, inputs, evidence, scan, method, "
                 "checklist, output format, hard rules, limits",
        "--json": "the object described here",
        "exit": "0 = packet produced, 2 = usage/IO error",
    },
    "top_level": {
        "mod": "metadata parsed from the // ==WindhawkMod== block: id, name, "
               "version, author, description, include, exclude, architecture, "
               "compilerOptions, lines",
        "findings": "candidate defects, ordered by severity",
        "evidence": "raw evidence sections (static_checks, apis, surfaces, "
                    "analysis, lifecycle, tool_mod, has_readme)",
        "limits": "the sentences an agent must repeat with any claim",
    },
    "finding": {
        "id": "stable rule id, e.g. init.shell_work",
        "category": "one of the checklist categories (lifetime, init, threads, "
                    "hooks, hotpath, sideeffects, settings, ui, docs, scope)",
        "severity": "blocking | maintainer | optional | note",
        "confidence": "observed (in the 17 published reviews) | documented "
                      "(a wiki rule) | inferred (plausible, not observed)",
        "title": "one sentence",
        "lines": "1-based line numbers in the reviewed file, at most 8",
        "occurrences": "number of regex matches, not a defect count",
        "why": "why it matters for the host process or the user",
        "fix": "concrete correction",
        "sample": "the first matching source line, truncated",
    },
    "invariants": [
        "a finding is a candidate, never a verdict",
        "no finding is not a clean bill of health",
        "nothing here changes verdict.level or proves runtime behaviour",
        "line numbers refer to the file passed in, not to a region offset",
    ],
}

LIMITS = (
    "This packet is a reconstruction of the reviewer's behaviour, not its "
    "prompt. A scan match is a candidate, never a proof of correctness, and no "
    "match is not a clean bill of health. Nothing here compiles, runs or "
    "injects the mod, and nothing upgrades a verdict."
)


def report(prompt_path=None, described=None, findings=None):
    return {
        "schema": 1,
        "mod": (described or {}).get("metadata", {}),
        "findings": findings or [],
        "evidence": described or {},
        "limits": LIMITS,
        "prompt_path": prompt_path,
    }


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="awt.reviewprompt",
        description="Build a reconstructed Windhawk reviewer prompt for one mod.")
    ap.add_argument("mod", nargs="?",
                    help="the .wh.cpp to review (omitted with --schema)")
    ap.add_argument("--out", default=None,
                    help="write the prompt packet here (default: stdout)")
    ap.add_argument("--json", default=None,
                    help="write the risk-scan findings (and the evidence) as JSON")
    ap.add_argument("--profile", default="new", choices=["new", "update"])
    ap.add_argument("--schema", action="store_true",
                    help="print the machine-readable description of the JSON "
                         "report (field meanings and invariants) and exit")
    ap.add_argument("--quiet", action="store_true", help="no human summary")
    args = ap.parse_args(argv)
    if args.schema:
        json.dump(REPORT_SCHEMA, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    if not args.mod:
        ap.error("a mod file is required (or use --schema)")
    try:
        with open(args.mod, encoding="utf-8", errors="replace") as f:
            source = f.read()
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    prompt, findings, described = build_prompt(source, args.mod, args.profile)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as f:
                f.write(prompt)
        except OSError as exc:
            print("error: %s" % exc, file=sys.stderr)
            return 2
    else:
        sys.stdout.write(prompt)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as f:
            json.dump(report(args.out, described, findings), f, indent=2,
                      ensure_ascii=False)
    if not args.quiet:
        blocking = [f for f in findings if f["severity"] == "blocking"]
        maint = [f for f in findings if f["severity"] == "maintainer"]
        opt = [f for f in findings if f["severity"] == "optional"]
        print("\n---- %s: %d blocking candidate(s), %d maintainer question(s), "
              "%d optional" % (args.mod, len(blocking), len(maint), len(opt)),
              file=sys.stderr)
        for f in findings:
            print("     [%s] line %s: %s" % (f["severity"],
                                            ",".join(map(str, f["lines"])) or "?",
                                            f["title"]), file=sys.stderr)
        if not findings:
            print("     no heuristic pattern matched; that is not a clean bill "
                  "of health", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
