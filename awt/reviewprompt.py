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
    python3 -m awt.reviewprompt mod.wh.cpp --self-review DIR    # full protocol
    python3 -m awt.reviewprompt mod.wh.cpp --lens lifetime      # one probe
    python3 -m awt.reviewprompt mod.wh.cpp --review             # the review itself
    python3 -m awt.reviewprompt mod.wh.cpp --verify             # adversarial pass
    python3 -m awt.reviewprompt mod.wh.cpp --check-answers a.md  # check an answer

`--check-answers` exits 0 when every quoted snippet exists and every cited line
number lands on it, and 1 otherwise. It judges nothing else.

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
    ("crash", "Crash and memory safety",
     "Null and unchecked returns, buffer and string sizes, calling "
     "conventions, hook bodies that can fault, use after free."),
    ("shell", "Blocking, hanging or killing the host",
     "Deadlocks, blocking calls on the host's UI thread, injected hooks that "
     "hang Explorer, Watcom/KiUser waits, code that can take the shell down "
     "with it."),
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
    ("leaks", "Leaks and resource lifetimes",
     "Handles, GDI/User objects, memory, COM references and modules that are "
     "acquired and never released, especially once per call or per "
     "enable/disable cycle."),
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
        "id": "crash.unchecked_return",
        "category": "crash",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Return value dereferenced without a check",
        "pattern": r"\b(?:HWND|HANDLE|HKEY|HDC|HICON|HBITMAP|HBRUSH|HFONT|"
                   r"HMODULE|LPVOID|void\s*\*)\s+\w+\s*=\s*"
                   r"(?:FindWindow\w*|GetWindowLong\w*|GetModuleHandle\w*|"
                   r"CreateFile\w*|OpenProcess|GetDC|CreateWindowEx\w*|"
                   r"LoadLibrary\w*|GetProcAddress|SHGetFileInfo\w*)\s*\(",
        "requires_absent": r"(?:if\s*\(\s*!?\s*\w+\s*\)|"
                           r"if\s*\(\s*\w+\s*(?:==|!=)|assert\s*\(|"
                           r"\w+\s*\?\s*)",
        "why": "These APIs fail routinely: the class is not there yet, the "
               "process is gone, the call was denied. Passing a null HWND to "
               "SendMessage, SetWindowPos or SetWindowLongPtr faults inside "
               "the host, and a fault in explorer.exe restarts the shell and "
               "kills everything the user had open.",
        "fix": "Check every handle and pointer before use, log the failure "
               "with Wh_Log, and return early. Never assume the window or "
               "process you looked for is there.",
    },
    {
        "id": "crash.string_size",
        "category": "crash",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Unbounded string copy into a fixed buffer",
        # Only the copies that cannot know the destination size. A buffer plus a
        # size-taking API (`WCHAR buf[64]; GetWindowTextW(h, buf, 64)`) is not a
        # finding: the size is right there, and flagging it was a false positive
        # on this repository's own shim fixture.
        "pattern": r"\b(?:lstrcpyn?[AW]?|lstrcatn?[AW]?|wcscpy_s?|wcscat_s?|"
                   r"strcpy_s?|strcat_s?|wsprintf[AW]?|sprintf_s?|"
                   r"_snprintf|strncpy|wcsncpy)\s*\(",
        "requires_present": r"\b(?:WCHAR|char|TCHAR|wchar_t)\s+\w+\s*\[\s*\d+\s*\]",
        "requires_absent": r"\b(?:ARRAYSIZE|_countof|std::size|std::array|"
                           r"std::wstring|std::string|StringCchCopy\w*)\b",
        "why": "A fixed buffer with an unbounded copy overflows on a long "
               "class name, path or registry value. Inside the host that is a "
               "crash, and often a corrupt one that shows up later somewhere "
               "else.",
        "fix": "Size the buffer with ARRAYSIZE, pass the size to the API, and "
               "use a std::wstring when the length is unknown.",
    },
    {
        "id": "crash.synchronous_hook_body",
        "category": "crash",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Hook body has no early-out and calls back into the hooked API",
        "pattern": r"\b(?:CreateProcess[AW]?|LoadLibrary[AW]?|GetProcAddress|"
                   r"Reg(?:Open|Query|Enum)Key\w*|SendMessage[AW]?)\s*\(",
        "in": "hookbody",
        "why": "A hook that calls the same API it hooks recurses until the "
               "stack is gone: the host dies with no usable stack to debug, "
               "and Windows restarts the shell.",
        "fix": "Call the saved original, never the hooked symbol; guard with a "
               "thread-local 'in hook' flag before any API that can re-enter.",
    },
    {
        "id": "shell.infinite_wait_ui",
        "category": "shell",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Unbounded wait, or a blocking send, on the host's UI thread",
        # `SendMessageTimeout` is the advised fix, so it is only flagged when its
        # own deadline is INFINITE; a plain `SendMessage` waits as long as the
        # target thread takes, which on the shell's UI thread is the freeze.
        "pattern": r"\bWaitFor(?:SingleObject|MultipleObjects)(?:Ex)?\s*\([^;]*?"
                   r"\bINFINITE\b|\bSendMessage[AW]?\s*\(|"
                   r"\bSendMessageTimeout[AW]?\s*\([^;]*?\bINFINITE\b|"
                   r"\bWaitForInputIdle\s*\(|"
                   r"\bMsgWaitForMultipleObjects\w*\s*\([^;]*?\bINFINITE\b",
        "why": "The shell's UI thread runs the message loop that draws the "
               "desktop and every window. A wait that never returns there "
               "freezes Explorer: the taskbar stops responding and Windows "
               "offers to restart the shell.",
        "fix": "Never block the UI thread: post a message, use "
               "SendMessageTimeout with a deadline, or move the wait to a "
               "thread of your own with a stop event.",
    },
    {
        "id": "shell.deadlock_lock",
        "category": "shell",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Waiting on a win32u/user lock from a hook",
        "pattern": r"\b(?:NtUser\w+|NtGdi\w+|GetWindowLongPtr?[AW]?|"
                   r"SetWindowLongPtr?[AW]?|\w*LockWindow\w*)\s*\(",
        "in": "hookbody",
        "why": "Inside a hook, the user32/win32u locks may already be held by "
               "the thread that called the hooked function. Re-entering them "
               "waits forever on the same thread: a hard hang of the shell "
               "with no crash entry, only a frozen taskbar.",
        "fix": "Never call user32 functions that take the global lock from "
               "inside a hook; defer the work to your own thread with "
               "PostMessage or a queued job.",
    },
    {
        "id": "shell.shell_restart_risk",
        "category": "shell",
        "severity": "maintainer",
        "confidence": "observed",
        "title": "Operation that can terminate or restart the shell",
        "pattern": r"\b(?:TerminateProcess|ExitProcess|ExitWindowsEx|"
                   r"InitiateSystemShutdown\w*|SHExitWindowsEx|"
                   r"PostQuitMessage)\s*\(",
        "why": "Killing or restarting the process that hosts the mod takes "
               "the whole desktop with it, including unsaved work of every "
               "application. The reviews treat this as a decision, not a "
               "detail.",
        "fix": "Do not terminate the host. If a restart is genuinely needed, "
               "document it and make the user ask for it explicitly.",
    },
    {
        "id": "shell.recursion",
        "category": "shell",
        "severity": "blocking",
        "confidence": "inferred",
        "title": "Function that walks into itself",
        "pattern": r"^[A-Za-z_][\w:<>\s\*&]*\s+(\w+)\s*\([^;{]*\)\s*\{[^}]*(?<!\w)\1\s*\(",
        "raw": True,
        "why": "A recursive helper with no depth limit on a window tree or a "
               "shell namespace walk is a stack overflow inside the host: it "
               "kills explorer.exe with no recoverable stack.",
        "fix": "Bound the depth, keep a visited set, and stop at the first "
               "cycle.",
    },

    {
        "id": "hotpath.registry_enum",
        "category": "hotpath",
        "severity": "maintainer",
        "confidence": "observed",
        "title": "Hooks on registry enumeration / very hot APIs",
        # The target of a hook, not every mention: a hook body that calls
        # CreateProcessW is a different (crash) rule, not a hot-path one. The
        # target may be written `RegQueryValueExW`, `&RegQueryValueExW` or
        # `(void*)RegQueryValueExW`, and as the 1st or the 2nd argument.
        "pattern": r"Set(?:Function)?Hook\s*\(\s*(?:\([^()]*\)\s*)*&?\s*"
                   r"(?:\w+\s*,\s*)?(?:\([^()]*\)\s*)*&?\s*"
                   r"(RegEnum(?:Key|Value)\w*|RegQueryInfoKey\w*|RegQueryValueEx\w*|"
                   r"RegCloseKey|RegOpenKey\w*|CreateProcess[AW]?|GetProcAddress|"
                   r"LoadLibrary[AW]?)\b|"
                   r"decltype\s*\(\s*&\s*(RegEnum(?:Key|Value)\w*|RegQueryInfoKey\w*|"
                   r"RegQueryValueEx\w*|RegCloseKey|RegOpenKey\w*|CreateProcess[AW]?|"
                   r"GetProcAddress|LoadLibrary[AW]?)\s*\)",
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
        "id": "leaks.gdi_object",
        "category": "leaks",
        "severity": "blocking",
        "confidence": "observed",
        "title": "GDI or User object acquired per call",
        "pattern": r"\b(CreatePen|CreateSolidBrush|CreateCompatibleDC|"
                   r"CreateCompatibleBitmap|CreateFont\w*|CreateIcon\w*|"
                   r"CreateBitmap|GetDC|GetWindowDC|GetDCEx|BeginPaint|"
                   r"CreateMenu|CreatePopupMenu|CreateWindowEx[AW]?|"
                   r"LoadBitmap[AW]?|LoadImage[AW]?)\s*\(",
        "requires_absent": r"\b(DeleteObject|DeleteDC|ReleaseDC|EndPaint|"
                           r"DestroyMenu|DestroyWindow|DestroyIcon|"
                           r"DeleteMenu)\s*\(",
        "why": "GDI objects are per-process limited (10 000 by default) and "
               "User handles are pooled. A pen, brush, font, DC or bitmap "
               "created in a paint handler and never deleted exhausts the "
               "process after minutes of use, and the failure looks like "
               "'the host stopped drawing', not like a bug in this mod.",
        "fix": "Create the object once and cache it, or delete it on every "
               "path (including early returns). Prefer a RAII holder so an "
               "exception or a return cannot skip the delete.",
    },
    {
        "id": "leaks.handle_per_call",
        "category": "leaks",
        "severity": "blocking",
        "confidence": "observed",
        "title": "Kernel handle acquired in a function that returns early",
        "pattern": r"\b(OpenProcess|OpenThread|CreateFile[AW]?|CreateEvent[AW]?|"
                   r"CreateMutex[AW]?|CreateSemaphore[AW]?|CreateToolhelp32Snapshot|"
                   r"RegOpenKeyEx?[AW]?|FindFirstFile[AW]?|CreateActCtx[AW]?)\s*\(",
        "requires_absent": r"\b(CloseHandle|RegCloseKey|FindClose|"
                           r"ReleaseActCtx)\s*\(",
        "why": "Every successful call owns a handle. Without a close on every "
               "path the host leaks one per invocation, and Explorer can hold "
               "the leaked handle indefinitely because the mod runs inside it.",
        "fix": "Close on every path, or hold the handle in a small RAII type; "
               "check the call result before using the handle.",
    },
    {
        "id": "leaks.thread_handle",
        "category": "leaks",
        "severity": "optional",
        "confidence": "observed",
        "title": "Thread started, nothing ever joins or closes it",
        "pattern": r"\bCreateThread\s*\(|\b_beginthreadex\s*\(|"
                   r"\bstd::thread\b",
        "requires_absent": r"\b(join|Join|WaitForSingleObject)\s*\(|"
                           r"\bCloseHandle\s*\(\s*\w*[hH]\w*[Tt]hread",
        "why": "The reviews ask for the handle to be kept and joined; a "
               "thread that is neither joined nor closed leaks the handle and, "
               "worse, keeps running after the mod is unloaded.",
        "fix": "Keep the handle or std::thread, join it in Wh_ModUninit, then "
               "close it.",
    },
    {
        "id": "leaks.com_interface",
        "category": "leaks",
        "severity": "blocking",
        "confidence": "observed",
        "title": "COM interface acquired and never released",
        "pattern": r"\b(CoCreateInstance|SHCreateItemFromParsingName|"
                   r"SHGetDesktopFolder|SHGetKnownFolderItem|"
                   r"CoCreateInstanceFromApp|RoGetActivationFactory|"
                   r"CreateDXGIFactory\w*|ID2D1Factory)\s*\(",
        "requires_absent": r"->\s*Release\s*\(|\bComPtr\b|\bwil::com_ptr\b|"
                           r"\bMicrosoft::WRL::ComPtr\b|\bCComPtr\b",
        "why": "Each successful call adds a reference. In a long-lived host "
               "process the leak accumulates on every enable/disable or on "
               "every call, and the object can keep a module loaded or a "
               "thread alive.",
        "fix": "Use a ComPtr, or call Release() on every path. For shell "
               "items also release the child item, not only the parent.",
    },
    {
        "id": "leaks.allocation_without_free",
        "category": "leaks",
        "severity": "optional",
        "confidence": "inferred",
        "title": "Allocation whose matching free is not visible",
        "pattern": r"\b(malloc|calloc|realloc|new\s+[A-Za-z_]|"
                   r"LocalAlloc|GlobalAlloc|HeapAlloc|StrDup[AW]?|"
                   r"SHGetPathFromIDList\w*)\s*\(|\bnew\s+[A-Za-z_]",
        "requires_absent": r"\b(free|delete|delete\[\]|LocalFree|GlobalFree|"
                           r"HeapFree|CoTaskMemFree)\s*[\[(]",
        "why": "A buffer allocated per call and never freed is the classic "
               "long-run growth in a host process that never restarts.",
        "fix": "Pair every allocation with its free, on every path, or use a "
               "container or a smart pointer.",
    },
    {
        "id": "leaks.module_reference",
        "category": "leaks",
        "severity": "optional",
        "confidence": "observed",
        "title": "Module reference taken and never released",
        "pattern": r"GET_MODULE_HANDLE_EX_FLAG_PIN|GetModuleHandleEx\w*|"
                   r"\bLoadLibrary(?:Ex)?[AW]?\s*\(",
        "requires_absent": r"\bFreeLibrary\s*\(",
        "why": "GetModuleHandleExW and LoadLibrary add a reference; the reviews "
               "found up to nine leaked references on shell32.dll per "
               "enable/disable cycle.",
        "fix": "Release the handle in Wh_ModUninit, after the hooks are gone.",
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


HOOK_ASSIGN = re.compile(
    r"(?:\b(?:decltype\s*\(\s*&)?\w+_t\b|\w+_(?:Original|orig)\b)\s+\w+\s*="
    r"|\b(?:WindhawkUtils::)?Set(?:Function)?Hook\s*\(\s*&?\s*(\w+)")


def _hook_bodies(source):
    """Functions that look like hooks: they hold a *_[Oo]riginal, call it, or
    are registered as a hook. Used to look for re-entrancy and lock waits that
    only matter inside a hook."""
    code = _strip_comments(source)
    hooked = {m.group(1) for m in HOOK_ASSIGN.finditer(code) if m.group(1)}
    names = set(hooked)
    names.update(re.findall(r"\b(\w+)_(?:Original|orig)\b", code))
    # functions whose body calls one of the saved originals
    bodies = []
    for name in re.findall(r"^[A-Za-z_][\w\s\*&:<>,]*?\b(\w+)\s*\([^;{]*\)\s*\{",
                           code, re.M):
        body = _region(code, name)
        if not body:
            continue
        calls_original = any(
            re.search(r"\b%s_(?:Original|orig)\s*\(" % re.escape(alias), body)
            for alias in names)
        # the conventional name of a hook body is <target>_Hook; the fixture that
        # recurses is caught only by this, because it never calls the original
        named_as_hook = bool(re.search(r"_Hook\b", name))
        if calls_original or named_as_hook:
            bodies.append(body)
    return "\n".join(bodies)


def _region(source, name):
    """Return the text of one lifecycle function, by brace matching.

    `name` is either one of the lifecycle keys below or the name of an arbitrary
    function (`_hook_bodies` passes the name of a hook body).
    """
    pattern = {
        "modinit": r"\bBOOL\s+(?:WINAPI\s+)?Wh_ModInit\s*\(",
        "afterinit": r"\bvoid\s+(?:WINAPI\s+)?Wh_ModAfterInit\s*\(",
        "uninit": r"\bvoid\s+(?:WINAPI\s+)?Wh_ModUninit\s*\(",
        "settings": r"\b(?:void|BOOL)\s+(?:WINAPI\s+)?Wh_ModSettingsChanged\s*\(",
    }.get(name)
    if not pattern:
        if not re.fullmatch(r"\w+", name):
            return ""
        m = re.search(r"^[A-Za-z_][\w\s\*&:<>,]*?\b%s\s*\([^;{]*\)\s*\{"
                      % re.escape(name), source, re.M)
        if not m:
            return ""
        start = m.end() - 1
        depth = 0
        for i in range(start, len(source)):
            if source[i] == "{":
                depth += 1
            elif source[i] == "}":
                depth -= 1
                if depth == 0:
                    return source[m.start():i + 1]
        return source[m.start():]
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
    regions["hookbody"] = _hook_bodies(source)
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

# --- self-review protocol ---------------------------------------------------
# An agent reviewing code it has just written sees its own reasoning, not the
# artefact: it fills the gaps from memory and re-derives its own intent. That is
# why "be critical about your own code" does not work as a prompt, and why the
# same agent *does* catch the defect when a third party asks a question it can
# answer from the source alone.
#
# These pieces implement the one shape that measurably helps: separate the
# answer from the artefact, refuse the intent, and ask one lens at a time so a
# single "looks good" cannot cover the rest.

LENSES = {
    "lifetime": (
        "Assume nothing in this file is cleaned up unless you can point at the "
        "cleanup. For every thread, handle, hook, window, class and module "
        "reference created in the file: where is it released, on which thread, "
        "and what happens if the mod is disabled while it is still busy? "
        "Quote the release site or say there is none. If Wh_ModUninit is "
        "missing and a thread exists, say so in one sentence.",
    ),
    "init": (
        "Assume Wh_ModInit runs on the host's main thread before the host "
        "itself starts executing. List every side effect it performs: COM "
        "calls, shell namespace objects, registry, file, network, windows, "
        "processes, dialogs. For each, say what the host would do differently "
        "if the mod were not there, and what breaks if that work fails. Quote "
        "the lines.",
    ),
    "threads": (
        "Assume every wait can block forever and every shared variable is "
        "written by another thread. For each wait: what wakes it? For each "
        "send/post/attach: which thread receives it, and what if that thread "
        "is hung? For each plain global touched from more than one place, "
        "say which orderings are possible.",
    ),
    "crash": (
        "Assume every function in this file receives the worst possible input "
        "and every API it calls fails. For each handle, pointer and buffer: "
        "what happens if it is null, zero-length, or shorter than what is "
        "written? For each copy: which size bound applies? For each hook "
        "body: can it fault, and can it recurse into itself? A fault here "
        "runs inside the host process.",
    ),
    "shell": (
        "Assume the process you are in is the one drawing the user's desktop. "
        "For every wait, every send, every call that takes a user32/win32u "
        "lock, and every operation on a window: can it block the UI thread, "
        "hang Explorer, deadlock with the thread that called the hook, or end "
        "the process? Say which of those, on which thread, and with what the "
        "user would see (frozen taskbar, shell restart, black desktop).",
    ),
    "hooks": (
        "Assume every hook was installed wrongly. For each hook: exact target, "
        "calling convention, the original function pointer and where it is "
        "called from, the removal path, and whether repeated installs for the "
        "same module are possible. Quote the declaration and the call site.",
    ),
    "hotpath": (
        "Assume the user turns the feature off. Which hooks, timers, polls and "
        "allocations still run, and how often, in the process this mod "
        "injects into? Count the calls the host makes per second to each "
        "hooked function if you can infer it from the name.",
    ),
    "sideeffects": (
        "Assume the maintainer will reject anything not disclosed. List every "
        "change that outlives the mod or leaves the process: registry writes, "
        "system settings, network requests, process launches, injected input, "
        "other processes' windows. For each, what restores or stops it, and "
        "what is the README expected to say?",
    ),
    "settings": (
        "Assume every setting is a promise. For each setting: what does the "
        "code do when it is off, and is that visible? For each value read: is "
        "it clamped, freed, applied immediately, or does it need a reload?",
    ),
    "leaks": (
        "Assume the host process runs for days and the mod is toggled a "
        "hundred times. For every object, handle, buffer, COM interface, "
        "module and thread the file acquires: point at the site that releases "
        "it, on every early-return path. Name the ones with no release, and "
        "say whether the leak is per call, per paint, or per enable/disable "
        "cycle. A comment claiming a release is not a release: quote the call.",
    ),
    "ui": (
        "Assume a 150 % monitor, a dark theme and a non-English UI. Which "
        "sizes, colours and strings in this file break? Quote the constants.",
    ),
    "docs": (
        "Assume the reviewer reads only the metadata block and the README. Is "
        "everything the mod does disclosed, is the target and architecture "
        "correct, does a tool mod follow the launcher rules, is there a "
        "screenshot for a visible change?",
    ),
    "scope": (
        "Assume a maintainer who published a mod with the same purpose reads "
        "this. What would they say is missing, duplicated or better offered as "
        "a change to the existing mod?",
    ),
}

LENSES = {key: (value[0] if isinstance(value, tuple) else value)
          for key, value in LENSES.items()}

LENS_TEMPLATE = """\
# Self-review probe — {mod_id}, lens: {lens}

You are **not** the author of this code. The author's reasoning is gone: no
commit messages, no comments explaining intent, no memory of what was meant.
Your answer must be derivable from the text below and nothing else.

## Lens: {title}

{lens_body}

## Rules for this answer

- Answer with the file's line numbers and quoted snippets. No snippet, no claim.
- If the lens finds nothing, write exactly `nothing found under this lens` and
  say in one sentence what you checked first. An empty answer is acceptable;
  a padded one is not.
- Do not evaluate whether the code is good or bad in general. Answer the lens.
- Do not propose a fix unless the defect is stated first in one sentence.
- Anything you cannot decide from this text is `cannot decide from source`, not
  a guess.

## File under review

```cpp
{source}
```
"""

VERIFICATION_TEMPLATE = """\
# Verification pass — check these findings against the source

The list below was produced by looking only at the mod source (see the excerpt).
Your job is adversarial: for each item, decide whether the source really shows
it. Comments in the excerpt are the author's claims, not evidence: a comment
saying "reverted below" is confirmed only if the code below reverts it. You are rewarded for `rejected` with a reason; a confident `confirmed`
without a quoted snippet is a failed answer.

For each item answer in exactly this shape:

```
- id: <id>
  verdict: confirmed | rejected | cannot decide from source
  lines: <line numbers you actually read>
  quote: "<the snippet that decides it, or ->"
  why: <one sentence>
```

## Findings

{findings}

## Source excerpt (the regions the findings cite)

```cpp
{excerpt}
```
"""

SEVERITY_ORDER = {"blocking": 0, "maintainer": 1, "optional": 2, "note": 3}

SEVERITY_LABELS = {
    "blocking": "blocking — the author must fix this",
    "maintainer": "maintainer's call",
    "optional": "optional",
    "note": "note",
}

FINDING_KINDS = {
    "lifetime": "Unload and lifetime safety",
    "init": "Work done at init",
    "threads": "Threads and blocking",
    "hooks": "Hook correctness",
    "hotpath": "Cost on hot paths",
    "sideeffects": "Changes outside the process",
    "settings": "Settings",
    "leaks": "Leaks and resources",
    "ui": "UI, DPI and localisation",
    "docs": "Metadata, README, submission",
    "scope": "Scope and overlap",
}


def lenses():
    return list(LENSES)


def lens_prompt(source, lens, path=None):
    """A one-lens probe of the code with no author context."""
    if lens not in LENSES:
        raise KeyError("unknown lens %r; choose from %s" % (lens, ", ".join(LENSES)))
    meta = metadata.parse_metadata(source)
    mod_id = (meta.get("raw") or {}).get("id") or os.path.basename(path or "mod")
    title = {c[0]: c[1] for c in CATEGORIES}.get(lens, lens)
    return LENS_TEMPLATE.format(mod_id=mod_id, lens=lens, title=title,
                                lens_body=LENSES[lens], source=source)


def excerpt(source, findings, padding=2):
    """The cited regions only: a reviewer must not be helped by the rest."""
    lines = source.splitlines()
    keep = set()
    for finding in findings:
        for number in finding.get("lines") or []:
            for offset in range(-padding, padding + 1):
                index = number - 1 + offset
                if 0 <= index < len(lines):
                    keep.add(index)
    if not keep:
        return "\n".join(lines[:40])
    out, previous = [], None
    for index in sorted(keep):
        if previous is not None and index != previous + 1:
            out.append("// ...")
        out.append("%6d  %s" % (index + 1, lines[index]))
        previous = index
    return "\n".join(out)


def verification_prompt(source, findings, padding=2):
    """Adversarial pass: can the source actually support each finding?"""
    if not findings:
        return None
    ordered = sorted(findings, key=lambda f: (SEVERITY_ORDER[f["severity"]], f["id"]))
    items = "\n\n".join(
        "%d. id: %s\n   claim: %s\n   why (from the scan): %s\n   lines: %s"
        % (index, f["id"], f["title"], f["why"],
           ", ".join(str(n) for n in f["lines"]) or "?")
        for index, f in enumerate(ordered, start=1))
    return VERIFICATION_TEMPLATE.format(findings=items,
                                        excerpt=excerpt(source, ordered, padding))


def self_review_protocol(path, source, out_dir, commit="(HEAD)"):
    """Write the whole protocol: packet, one probe per lens, verification pass.

    Returns the list of files written and the findings used. Writing files is
    the point: an agent that keeps everything in one context has already lost
    the separation these files create.
    """
    os.makedirs(out_dir, exist_ok=True)
    packet, findings, _described = build_prompt(source, path, commit=commit)
    written = []
    plan = []
    for name, text in [("00-packet.md", packet)]:
        target = os.path.join(out_dir, name)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(text)
        written.append(target)
        plan.append(("packet", name))
    for index, lens in enumerate(lenses(), start=1):
        name = "%02d-%s.md" % (index, lens)
        target = os.path.join(out_dir, name)
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(lens_prompt(source, lens, path))
        written.append(target)
        plan.append(("lens", lens))
    verification = verification_prompt(source, findings)
    if verification:
        target = os.path.join(out_dir, "99-verification.md")
        with open(target, "w", encoding="utf-8") as handle:
            handle.write(verification)
        written.append(target)
        plan.append(("verification", "scan findings"))
    with open(os.path.join(out_dir, "README.txt"), "w", encoding="utf-8") as handle:
        handle.write(PROTOCOL_README.format(mod=os.path.basename(path or "mod"),
                                            count=len(findings)))
    return written, findings, plan



REVIEW_NOTE = (
    "_Note: This review was done by Claude. Due to the amount of submissions, "
    "doing a fully manual review for each pull request is no longer feasible. "
    "Thank you for understanding._")
REVIEW_REMEMBER = (
    "Remember: The AI reviewer can be wrong - it may misread code, flag correct "
    "code as broken, or suggest changes that make things worse. Treat its "
    "findings as suggestions to verify, not instructions to follow blindly. "
    "You're responsible for the code you submit, so if a finding doesn't hold "
    "up, say so instead of changing working code to satisfy it.")
REVIEW_PROVENANCE = (
    "<!-- composed by awt.reviewprompt from {scan} heuristic candidate(s); this "
    "is a reconstruction of the /ai-review format, not an upstream review -->")


def _severity_counts(findings):
    counts = {key: 0 for key in SEVERITY_ORDER}
    for finding in findings:
        counts[finding["severity"]] = counts.get(finding["severity"], 0) + 1
    return counts


def _format_finding(index, finding):
    lines = ", ".join(str(n) for n in finding["lines"]) or "?"
    if len(finding["lines"]) > 1:
        lines = "lines " + lines
    else:
        lines = "line " + lines
    sample = finding["sample"].strip()
    body = ["**%d. %s (%s)**" % (index, finding["title"], lines), ""]
    if sample:
        body += ["```cpp", sample, "```", ""]
    body += ["**%s.** %s" % (SEVERITY_LABELS[finding["severity"]].capitalize(),
                             finding["why"]), "",
             "Fix: %s" % finding["fix"]]
    body += ["", "_Rule `%s`, confidence: %s._" % (finding["id"],
                                                   finding["confidence"])]
    return "\n".join(body)


def _format_notes(findings):
    if not findings:
        return ("_None. That is not a statement that nothing is wrong: the scan "
                "cannot see what it has no pattern for._")
    out = []
    for finding in findings:
        lines = ", ".join(str(n) for n in finding["lines"]) or "?"
        fix = finding["fix"].rstrip()
        if not fix.endswith((".", "?", "!")):
            fix += "."
        out.append("- **%s** (%s): %s" % (finding["title"], lines, fix))
    return "\n".join(out)


def _format_side_effects(source, findings):
    groups = {
        "registry": r"Reg[A-Z]\w*",
        "rete": r"WinHttp\w*|Internet\w*|socket|connect|sendto",
        "processi": r"CreateProcess[AW]?|ShellExecute(?:Ex)?[AW]?|WinExec",
        "input sintetico": r"SendInput|keybd_event|mouse_event",
        "impostazioni di sistema": r"SystemParametersInfo\w*|PowerSetActive\w*|"
                                   r"SetDefaultEndpoint|SetDisplayConfig",
        "file": r"CreateFile[AW]?|ReadFile|WriteFile|SHGetFolderPath\w*",
        "IPC/COM": r"CoCreateInstance|SHCreateItemFromParsingName|"
                   r"SHGetDesktopFolder|WM_COPYDATA|SendMessage",
    }
    code = _strip_comments(source).splitlines()
    entries = []
    for label, pattern in groups.items():
        regex = re.compile(pattern)
        hits = [i + 1 for i, line in enumerate(code) if regex.search(line)]
        if hits:
            entries.append("- Line %s: %s." % (", ".join(str(n) for n in hits[:6]),
                                               label))
    findings_of_kind = [f for f in findings if f["category"] == "sideeffects"]
    if findings_of_kind:
        entries.append("- From the scan: %s."
                       % "; ".join("%s (%s)" % (f["title"],
                                                ", ".join(map(str, f["lines"])))
                                   for f in findings_of_kind))
    if not entries:
        return "_No external side effect pattern detected._"
    return ("_Line numbers only: this is a pattern match, not an execution. "
            "Each item still needs the 'what restores it / what is disclosed' "
            "answer._\n\n" + "\n".join(entries))


def _format_regions(source, findings):
    lines = source.splitlines()
    touched = sorted({n for f in findings for n in f["lines"]})
    if not touched:
        return "_No region was flagged. The file has %d lines._" % len(lines)
    out = []
    for number in touched:
        if 0 < number <= len(lines):
            text = lines[number - 1].strip()[:120]
            if not text:
                out.append("- Line %d: (blank line)" % number)
                continue
            out.append("- Line %d: `%s`" % (number, text.replace("`", "'")))
    if len(touched) < len(lines):
        out.append("- Unflagged: lines %d–%d."
                   % (touched[-1] + 1, len(lines)) if touched[-1] < len(lines)
                   else "")
    return "\n".join([line for line in out if line])


def compose_review(source, path=None, findings=None, described=None,
                   commit="(working tree)", profile="new"):
    """Compose the review itself in the shape the /ai-review bot posts.

    The content is the scan's, phrased in the reviewer's structure. It carries
    its own provenance line so nobody mistakes it for an upstream review.
    """
    findings = scan(source) if findings is None else findings
    described = described or _describe(source, path)
    counts = _severity_counts(findings)
    blocking = [f for f in findings if f["severity"] in ("blocking", "maintainer")]
    optional = [f for f in findings if f["severity"] == "optional"]
    ordered = sorted(blocking, key=lambda f: (SEVERITY_ORDER[f["severity"]],
                                              f["lines"] or [0]))
    mod = described["metadata"]
    out = [REVIEW_PROVENANCE.format(scan=len(findings)), "",
           "### Submission review", "", REVIEW_NOTE, "", REVIEW_REMEMBER, "",
           "Please address the following issues. The items in the collapsed "
           "sections are optional, so it's your call whether to address them.",
           "", "---", ""]
    if counts["blocking"] == 0 and counts["maintainer"] == 0:
        summary = "No blocking issues. This looks good to merge."
    else:
        summary = ("%d blocking candidate(s) and %d maintainer question(s) "
                   "found by a static scan of `%s` (%d lines, commit %s). "
                   "Nothing here was compiled or executed."
                   % (counts["blocking"], counts["maintainer"],
                      mod.get("id") or os.path.basename(path or "mod"),
                      mod.get("lines", source.count("\n") + 1), commit))
    out += [summary, ""]
    if blocking:
        out += ["The numbered items below are the ones that need an answer. "
                "Items marked _maintainer's call_ are decisions, not defects: "
                "the facts are given so the decision can be taken.", ""]
    for index, finding in enumerate(ordered, start=1):
        out += [_format_finding(index, finding), ""]
    out += ["<details><summary>Optional improvements</summary>", "<p>", "",
            "Minor polish — none of this affects users, so it's your call.", "",
            _format_notes(optional), "", "</p>", "</details>", ""]
    out += ["<details><summary>Code overview</summary>", "<p>", "",
            "For the maintainer: a map of what the scan flagged and what it "
            "reaches outside the process. Descriptive only — anything that "
            "needs a change is listed above. Line numbers refer to `%s`."
            % commit, "", "**Code regions**", "",
            _format_regions(source, findings), "", "**Side effects of interest**",
            "", _format_side_effects(source, findings), "", "</p>", "</details>", ""]
    out += ["---", "",
            "**Limits.** A candidate is not a defect: the scan matches text, "
            "cannot see macros or `#if`, compiles nothing, runs nothing and "
            "upgrades no verdict. A confirmed finding still has to be checked "
            "against the source by a reader, and behaviour still has to be "
            "observed on real Windows.", ""]
    if profile == "new":
        out += ["**Next steps:**", "",
                "* `/ai-review` - after pushing fixes, to get a review of the "
                "updated code.", "",
                "* `/ready-for-reviewer` - once you're satisfied, to hand it to "
                "a human reviewer.", ""]
    return "\n".join(out)


ANSWER_CHECK_TEMPLATE = """\
# Answer check — {answers}

Mechanical checks, no judgement: does every snippet an answer quotes exist in
the source, and does every line number it cites land on that snippet? This
catches the failure mode a self-review has when the answers are written from
memory of an older revision of the file.

- quoted snippets checked: {snippets}
- line citations checked: {citations}
- issues: {issues}

{detail}
"""


def _normalise(text):
    return " ".join(text.split())


def _answer_issues(source, answers, tolerance=0):
    """Compare an answer file with the source: snippets and line numbers.

    A snippet must exist in the source, verbatim after whitespace normalisation.
    A `line N` citation must point at the line where that snippet lives. Nothing
    here judges whether the finding is a real defect.
    """
    lines = source.splitlines()
    normalised = [_normalise(line) for line in lines]
    whole = "\n".join(normalised)
    issues = []
    snippets = []
    citations = []

    # code-ish quotes: contain a call or an operator and end like code
    for match in re.finditer(r"`([^`\n]{6,200})`", answers):
        snippet = match.group(1).strip()
        if not re.search(r"[();=]|\bL\"", snippet):
            continue
        snippets.append(snippet)
        probe = _normalise(snippet)
        if probe.endswith("..."):
            probe = probe[:-3]
        if probe not in whole:
            issues.append("snippet not found in source: %r" % snippet[:80])
            continue
        actual = next(i + 1 for i, line in enumerate(normalised) if probe in line)

        # the nearest `line N` / `lines N` / `(N)` before the quote, if any
        before = answers[:match.start()]
        cited = re.findall(r"(?:lines?\s+|\()(\d{1,6})(?:\)|\b)", before)
        if not cited:
            continue
        number = int(cited[-1])
        citations.append((number, actual))
        if abs(number - actual) > tolerance:
            issues.append(
                "cited line %d but the snippet is at line %d: %r"
                % (number, actual, snippet[:70]))
    return {"snippets": len(snippets), "citations": len(citations),
            "issues": issues}


def check_answers(source, answers_path):
    with open(answers_path, encoding="utf-8", errors="replace") as handle:
        answers = handle.read()
    result = _answer_issues(source, answers)
    detail = ("\n".join("- " + issue for issue in result["issues"])
              if result["issues"] else
              "Every quoted snippet was found, and every line number matched.")
    return (result,
            ANSWER_CHECK_TEMPLATE.format(answers=os.path.basename(answers_path),
                                         snippets=result["snippets"],
                                         citations=result["citations"],
                                         issues=len(result["issues"]),
                                         detail=detail))

PROTOCOL_README = """\
Self-review protocol for {mod}

Run each file as a SEPARATE model call. Do not paste the packet into the same
conversation as the lens probes: that reintroduces the author's intent and the
separation stops working.

  1. 00-packet.md        the reviewer perspective and the scan (context)
  2. 01-lifetime.md ...  one lens per call, source only, no scan results
  3. 99-verification.md  adversarial pass over the {count} scan findings
  4. check every answer file mechanically, before believing it:

       python3 -m awt.reviewprompt mod.wh.cpp --check-answers answers.md

     Snippets that do not exist, and line numbers that point at the wrong line,
     are the signature of answers written from memory of an older revision
     instead of the file in front of you. A missing snippet invalidates the
     finding; a stale line number only costs the reader's time, but a report
     full of them is not trustworthy.

Then merge by hand:
  - a defect reported by two independent lenses is a strong candidate;
  - a `confirmed` in the verification pass needs its quoted snippet, otherwise
    it is downgraded to `cannot decide from source`;
  - anything that needs execution is reported as `not verified here`, with the
    Windows build and the step that would prove it.

The lens calls must not see the scan: the scan biases attention towards the
patterns it already knows. The verification pass is the only file that sees it,
and its job is to reject. Run --check-answers on every answer file: a lens can
be wrong in the same way the author was, and only the source settles it.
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
        "--lens": "one probe lens (lifetime … scope): source only, no author "
                  "context, no scan results",
        "--verify": "adversarial pass over the scan findings, with only the "
                    "cited regions of the source",
        "--self-review": "a directory: 00-packet.md, one file per lens, "
                         "99-verification.md and README.txt with the order",
        "--review": "the composed review, in the upstream format, from the "
                    "scan findings; the first line states its provenance",
        "--check-answers": "mechanical check of an answer file: every quoted "
                           "snippet must exist in the source and every cited "
                           "line number must point at it",
        "exit": "0 = produced / answers consistent, 1 = answer check found "
                "issues, 2 = usage or IO error",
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
                    "crash, shell, hooks, hotpath, sideeffects, settings, "
                    "leaks, ui, docs, scope)",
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
    ap.add_argument("--commit", default="(working tree)",
                    help="the commit the review refers to; printed, not "
                         "verified")
    ap.add_argument("--lens", default=None,
                    help="emit only one probe lens (%s) with no author context"
                         % ", ".join(LENSES))
    ap.add_argument("--verify", action="store_true",
                    help="emit the adversarial verification pass over the scan "
                         "findings, with only the cited regions of the source")
    ap.add_argument("--self-review", default=None, metavar="DIR",
                    help="write the whole protocol to DIR: packet, one probe "
                         "per lens, verification pass and a README with the "
                         "order to run them in")
    ap.add_argument("--review", action="store_true",
                    help="compose the review itself, in the upstream "
                         "/ai-review format, from the scan findings")
    ap.add_argument("--check-answers", default=None, metavar="FILE",
                    help="mechanically check a lens answer against the source: "
                         "every quoted snippet must exist and every cited line "
                         "number must point at it")
    ap.add_argument("--schema", action="store_true",
                    help="print the machine-readable description of the JSON "
                         "report (field meanings and invariants) and exit")
    ap.add_argument("--quiet", action="store_true", help="no human summary")
    args = ap.parse_args(argv)
    if args.schema:
        json.dump(REPORT_SCHEMA, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    if args.lens and args.lens not in LENSES:
        ap.error("unknown --lens %r; choose from %s"
                 % (args.lens, ", ".join(LENSES)))
    if (args.lens or args.verify or args.self_review or args.check_answers) \
            and not args.mod:
        ap.error("a mod file is required")
    if not args.mod:
        ap.error("a mod file is required (or use --schema)")
    try:
        with open(args.mod, encoding="utf-8", errors="replace") as f:
            source = f.read()
    except OSError as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2
    if args.check_answers:
        result, text = check_answers(source, args.check_answers)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(text)
        else:
            sys.stdout.write(text)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as handle:
                json.dump(result, handle, indent=2, ensure_ascii=False)
        if not args.quiet:
            print("---- %d snippet(s), %d citation(s), %d issue(s)"
                  % (result["snippets"], result["citations"],
                     len(result["issues"])), file=sys.stderr)
            for issue in result["issues"][:10]:
                print("     " + issue, file=sys.stderr)
        return 0 if not result["issues"] else 1

    if args.self_review:
        written, findings, plan = self_review_protocol(args.mod, source,
                                                       args.self_review)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as handle:
                json.dump(report(args.self_review, _describe(source, args.mod),
                                 findings), handle, indent=2, ensure_ascii=False)
        if not args.quiet:
            print("---- self-review protocol in %s (%d files, %d scan findings)"
                  % (args.self_review, len(written), len(findings)),
                  file=sys.stderr)
            for kind, name in plan:
                print("     %-12s %s" % (kind, name), file=sys.stderr)
            print("     run each file as a separate model call; see README.txt",
                  file=sys.stderr)
        return 0

    if args.review:
        findings = scan(source)
        text = compose_review(source, args.mod, findings=findings,
                              commit=args.commit, profile=args.profile)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(text)
        else:
            sys.stdout.write(text)
        if args.json:
            with open(args.json, "w", encoding="utf-8") as handle:
                json.dump(report(args.out, _describe(source, args.mod), findings),
                          handle, indent=2, ensure_ascii=False)
        if not args.quiet:
            counts = _severity_counts(findings)
            print("---- review composed: %d blocking, %d maintainer, %d optional"
                  % (counts["blocking"], counts["maintainer"],
                     counts["optional"]), file=sys.stderr)
        return 0

    if args.lens or args.verify:
        if args.lens:
            text = lens_prompt(source, args.lens, args.mod)
        else:
            findings = scan(source)
            text = verification_prompt(source, findings)
            if text is None:
                print("error: no scan findings to verify", file=sys.stderr)
                return 2
        if args.out:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(text)
        else:
            sys.stdout.write(text)
        if not args.quiet:
            print("---- %s written%s" % (
                args.lens or "verification pass",
                " to " + args.out if args.out else ""), file=sys.stderr)
        return 0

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
