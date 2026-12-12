# Review checklist — the categories, in priority order

Derived from 17 published `/ai-review` comments in `ramensoftware/windhawk-mods`
(2026-12-12). Frequencies are "how many of the 17 reviews touch this category".
Full evidence: `docs/mod-review-prompt.md`.

## 1. Lifetime and unload — 9/17

* Is every thread joined in `Wh_ModUninit`? A `detach()` or a `CloseHandle` on
  the thread handle leaves code running after the DLL is unmapped.
* `Wh_ModUninit` is **not** called when the host process exits, but global
  destructors are, under the loader lock. Non-trivial globals (`std::unordered_map`,
  `std::wstring`, `std::optional<T>` holding a container) need
  `[[clang::no_destroy]]` plus an explicit `reset()` in `Wh_ModUninit`.
* Waits with `INFINITE` in `Wh_ModUninit`: what is the joined work waiting on?
  A UAC prompt or a modal dialog the mod opened makes unload hang forever.
* Hooks removed after the code they call is gone: subclass procs, window classes
  registered once and reused after unload, `lpfnWndProc` pointing into the
  unloaded image.
* Handles and module references taken (`GetModuleHandleExW` without
  `FreeLibrary`) are leaked once per enable/disable cycle.

## 2. Work inside Wh_ModInit — 4/17

`Wh_ModInit` runs on the host's main thread *before the host itself starts
executing*.

* `CoInitializeEx`/`CoUninitialize` on that thread tears down apartments the
  host is about to use.
* Shell namespace work (`SHParseDisplayName`, `SHBindToParent`,
  `IShellFolder::GetUIObjectOf`, `CDrivesFolder`) instantiates shell objects
  before the shell is ready; forcing a full context menu loads every registered
  shell extension at login.
* Removable-media probes can raise the modal "There is no disk in drive X:"
  box, because the error mode the host sets is not in effect yet. Guard with
  `SetThreadErrorMode` or restrict to `DRIVE_FIXED`.
* Fix shape: move the work to the mod's own thread after the host is up, finish
  with `Wh_ApplyHookOperations()`.

## 3. Threads, blocking, deadlocks — 17/17 as a theme

* `AttachThreadInput` to another process's thread shares one input queue: a hung
  app freezes the host UI.
* Blocking `SendMessage` to another thread inherits its hangs; prefer
  `SendMessageTimeout`.
* `SetTimer(nullptr, id, …)` ignores `id` (unless it already exists) and returns
  a generated one — comparing `WM_TIMER`'s `wParam` to your constant makes the
  branch dead code.
* Plain globals written on one thread and read on another: `std::atomic`.

## 4. Hook correctness — ~10/17

* Calling convention (`WINAPI`) on every WinAPI hook.
* The original function: always called, with the right arguments, exactly once.
* `WindhawkUtils::HookSymbols` once per target module — each extra call
  invalidates that module's symbol cache.
* Cross-thread subclassing: `WindhawkUtils::SetWindowSubclassFromAnyThread`,
  not `SetWindowSubclass` / `GWL_WNDPROC`.
* Install result checked and logged, with a retry path (a flag set
  unconditionally after a failed install hides the failure forever).

## 5. Cost on hot paths — 16/17

* Hooks on `Reg*`, `CreateProcessW`, `GetProcAddress`, `LoadLibrary*` run for
  every caller. Any lock, allocation or syscall in the hook body is a tax on
  every user.
* Install such hooks only when the feature is on; use
  `Wh_ModSettingsChanged` with `*bReload = TRUE`.
* Timers and polling that keep running with the feature off.

## 6. Persistent side effects — 6/17

Registry writes, `SystemParametersInfo`, power plans, default audio endpoints,
`SetDisplayConfig`. For each: what writes it, when, and what restores it on
unload, on next start, and after a crash. Otherwise it is the maintainer's call.

## 7. Network — 8/17

Answer the same table every time: which host, what is sent, what is received,
how often, on by default?, how is it turned off, what does the README say.
Network access needs the maintainer's approval.

## 8. UI, DPI, localisation — 10/17

* Pixel constants without `GetDpiForWindow`, re-layout on `WM_DPICHANGED`.
* Hardcoded strings in one language; logic that matches on localised captions.
* `FindWindowW` will not find a message-only or child window.

## 9. Settings — ~7/17

* Every setting gates its work (or is documented as always-on).
* String settings freed, or `WindhawkUtils::StringSetting`.
* Values clamped; defaults sane and opt-in for side effects.
* Dead code left behind by a feature that moved.

## 10. Metadata, README, submission — 17/17

README discloses every external side effect and the untested cases; a visible
change has a screenshot from `i.imgur.com` or `raw.githubusercontent.com`; tool
mods copy the wiki launcher verbatim and declare no `@architecture`; the
changelog has no version number (it is added automatically).

## 11. Scope and overlap — 4/17

One mod per PR, one purpose per mod. Duplicating a published mod is only
acceptable with a contribution the catalog lacks; the wiki has the two options
(explain why separate, or offer the change to the existing author).

## 12. Claims vs. code — 4/17

Does the fix address the cause or the symptom? Does the rationale apply to *this*
function? Do the comments describe what the code does? Leftovers from
concatenating files (region markers, duplicated includes, dead helpers, unit-test
guards) are a signature of AI-written code.
