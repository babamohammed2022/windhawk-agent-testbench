# AGENTS.md — A Modest Testbench for Windhawk Mods (`automatic-windhawk-testing`)

Instructions for AI agents using this repository. Imperative, short, unambiguous.

## 1. Workflow
1. `./setup.sh` once per sandbox (idempotent; installs Wine/MinGW/Xvfb, vendors MinHook,
   caches the official Windhawk headers in `docs/official/`).
2. `./run.sh path/to/mod.wh.cpp [--seconds N] [--mode auto|self|inject] [--target x.exe]`
3. Read `.sandbox/report.json` (human summary is printed). History accumulates in
   `.sandbox/history/`. Screenshots (optional): `--seconds N` plus runner flag in code.

## 2. Reading the verdict — the one rule that matters
Never tell the user a mod "works" based on this tool alone.
Report exactly the two lists `verdict.verified` and `verdict.not_verifiable_here`, plus
`verdict.requires_real_windows`. Levels, weakest to strongest: `build_failed`,
`load_failed`, `crashed`, `loads_no_crash`, `public_hooks_verified`. Even
`public_hooks_verified` means only: compiles, loads, public-API hooks fired, no crash
**in the Wine sandbox**.

## 2b. Reading the fidelity sections (do this before quoting a result)
`verdict.level` is still the ladder you must quote first. In addition, read:

1. `report["capabilities"]["items"]` — quote `status` and `evidence` literally.
   `verified` = something really executed here; `simulated` = this bench's
   emulation; `not_verifiable` = needs real Windhawk/Windows; `not_executed` =
   no evidence; `failed` = attempted and failed. **Never** describe a
   `simulated` or `not_verifiable` capability as passing, and never use these
   sections to change `verdict.level`.
2. `report["api_inventory"]["apis"]` — a `shim_implemented` entry means the
   shim has a function, not that this mod called it. `stub`, `unknown_api`,
   `wine_dependent` and `not_in_shim` must be quoted as warnings, not silently
   omitted. `Wh_ModInit`-style entries are lifecycle exports of the mod.
3. `report["fidelity_warnings"]` — each item says what could not be proved.
   Stop and declare the item not verifiable when the warning concerns internal
   symbols, tool mods, shell COM/DUI/XAML, unload integrity or injection.
4. `report["target_selection"]` versus `report["include_analysis"]` — the first
   is static pattern matching; the second records the target and fallback that
   actually ran. Every target is a **stand-in**, never Explorer.
5. `report["build"]["compiler_options"]` — rejected flags were *not applied*;
   an accepted `-l<lib>` is only resolved if a build really succeeded. On a
   `not_executed` report, quote no library or compiler version as verified.

If a capability is `not_verifiable`, say so and stop: do not re-run the bench
hoping for a different answer, do not edit the mod to please the sandbox, and
do not add a fake shim result to make the section green.

## 2c. Shell-recreation mods (Start menu, taskbar, flyouts, classic dialogs)
Read `report["shell_surfaces"]` before quoting anything about a shell mod:

* `surfaces[].coverage == "not_verifiable"` means there is no honest stand-in
  for that surface (Start/XAML host, WLAN network list, undocumented `dui.dll`
  ordinals, common dialogs, runtime downloads). Say so and stop; quote
  `verification_plan` for the checks that still need real Windows. Never use
  `wh_implemented` or a successful build to promote it.
* `surfaces[].coverage == "simulated"` means a declared stand-in may exercise
  similar *public* APIs. Quote `surfaces[].stand_in` and `reason`; do not say
  "taskbar verified" because a scripted Win32 scene produced pixels.
* `target_selection.suggested_stand_in == null` is expected for a Start-menu
  mod: there is no faithful XAML host here. `include_analysis` still records
  what the runner actually did and why it fell back.
* Multi-include mods (`explorer.exe` + `control.exe`) get one primary stand-in;
  the control.exe include is only probed, not a second execution.
* A string literal such as `L"Shell_TrayWnd"` is evidence that the mod *looks
  for* that class, not that the class belonged to a real shell here.
* Long base64/resource lines are excluded from surface detection; an agent
  must not conclude from them that DUI/XAML code is present.

The same mod can have several surfaces with different coverage. Quote each one
literally, and keep the overall verdict ladder unchanged.

## 3. Troubleshooting table
| Symptom | Likely cause | Action |
|---|---|---|
| build error "undefined reference to Wh_X" / missing declaration | shim lacks the function | add it to `shim/shim.cpp` (match `docs/official/windhawk_api_internal.h`), re-run, add regression test |
| `Wh_ModInit` returns FALSE (report `init_returned: false`, level `load_failed`) | mod refused the environment (e.g. not its target process, defensive checks) | read the mod log lines; do not "fix" the mod to please the sandbox unless the mod is objectively wrong |
| DLL load failure / garbled exports | 32 vs 64-bit mismatch, or missing `.def` alias | check `@architecture`; builder generates exports via `nm`+`c++filt` — inspect `.sandbox/build/<id>/exports.def` |
| "wine: created the configuration directory" then nothing | prefix first-run slow | wait; prefix lives in `.sandbox/prefix` |
| blank screenshots / no windows | Xvfb not running | runner starts Xvfb per run; check `DISPLAY` and `/tmp/.X11-unix` |
| run exceeds `seconds+60` | target hung or winedbg attached | CrashHandler is disabled by setup; `pkill winedbg`; inspect `.sandbox/logs/run-*.log` |
| hooks applied but `hooks_fired` empty | target never calls that API | drive the API yourself (host self-mode does generic activity; add to `host/host.cpp` if needed) |
| crash inside shim vs inside mod | backtrace in run log | shim frames contain `shim.cpp`; mod frames contain the mod's functions; fix the right side |
| `nullptr_t has not been declared` | official utils header vs libstdc++ | builder force-includes `shim/include/awt_compat.h`; keep it |

## 4. Internal-symbol mods (HookSymbols / Wh_FindFirstSymbol / twinui.pcshell.dll ...)
Do not try to force them under Wine. Produce the best code, list the exact symbols and
DLLs in `verdict.not_verifiable_here`, and tell the user what to check on real Windows
(hook installed? original called? no deadlock on loader lock?). The shim fails those
calls on purpose and logs `[SHIM] symbol lookup not available in sandbox`.

Then run the symbol matrix — it works without Windows and answers the first question a
shell mod fails on:

```bash
python3 -m awt.symbols path/to/mod.wh.cpp                     # table on stdout
python3 -m awt.symbols path/to/mod.wh.cpp --list              # extraction only, no network
python3 -m awt.symbols path/to/mod.wh.cpp --json .sandbox/symbol-matrix.json
python3 -m awt.cli run path/to/mod.wh.cpp --symbols-json .sandbox/symbol-matrix.json
```

Read the outcomes literally and quote them literally:
* `found` — that name exists in the public PDB of that exact binary. Say "the symbol
  exists on build X"; never "the hook works". Confidence tells you how the names were
  compared (`exact` = byte-identical like the engine does, `structural` = decoded
  decorated name, `partial` = name only).
* `missing` — the PDB was read and the name is not in it. This is actionable: the mod is
  inert on that build; check whether it marks the symbol `optional`.
* `ambiguous` — several candidates, or a case-only difference (Windhawk would not match).
* `unknown` — the check did not happen (no network, no signature, module absent from that
  build, unreadable PDB, module not resolvable from the source). Report it as unknown.
Exit codes: 0 at least one cell resolved, 3 nothing could be checked, 2 usage error.
Full documentation, evidence and limits: `docs/symbol-matrix.md`.

## 4a. Finding msdl.microsoft.com links (Windows 7 SP1, 8.0, 8.1 x64)
When you need a system binary from those versions, look it up; never build or guess a URL.
```bash
python3 -m awt.msdl uxtheme.dll                 # every archived Windows version
python3 -m awt.msdl explorerframe --os win7     # win7, win8, win81
python3 -m awt.msdl 'theme*' --json
```
Without a checkout, open `msdl-links/by_name/<first two letters>.md` (guide and raw URL:
`msdl-links/README.md`).
* Exit 3 means "not in the archives". Never report it as "does not exist in Windows".
* `package_version` comes from the update package, not from the file's own properties.
* `hash_conflict: true` means the listed SHA-256 may be wrong for that URL.
* The links are PE files. The PDB URL must be read from the PE: see the guide.
* For Windows 10/11 use the symbol matrix (section 4) instead.

## 4b. Never commit downloaded binaries or generated caches
PEs, PDBs, winbindex payloads and parsed symbol indexes live in `.cache/` (git-ignored).
Reference clones and the venv live in `.sandbox/` (git-ignored). Machine-specific matrix
overrides go in `configs/symbol-matrix.local.yaml`. Only `configs/symbol-matrix.yaml`,
which holds public metadata (version strings, PE timestamps and sizes), is committed.

## 4c. Choosing an execution backend (and not over-claiming from it)
```bash
python3 -m awt.backends                                # availability + reasons, per backend
python3 -m awt.backends --backend windows-runner --mod mod.wh.cpp --screenshot
python3 -m awt.backends --backend self-hosted-vm --mod mod.wh.cpp   # needs configs/vm.local.yaml
python3 -m awt.backends.windows_ci --selftest          # what a Windows box can do here
```
Read `run.environment` before you quote any result:
* `shell_profile: client` — a workstation Windows shell. The strongest environment this
  bench can reach (self-hosted VM with a client edition).
* `shell_profile: server` — Windows Server, including **every GitHub-hosted Windows
  runner**. `verdict.indicative` says so in words. Never write "verified on Windows" for
  a taskbar/Start-menu/notification mod from a CI run; write "compiles, loads and does
  not crash on Windows Server 2022; the shell itself was not exercised".
* `shell_profile: wine` — simulated. Not indicative, not verified: it is not Windows.
* `shell_profile: unknown` — the environment could not be identified. Report that.
`verdict.indicative` never downgrades `verdict.level`; it qualifies it. Quote both.
A backend that cannot run produces `level: not_executed` with a reason and exit code 3 —
do not re-run it in a loop hoping for a different answer, and never present a
`not_executed` report as a passing one. VM configuration is local and git-ignored
(`configs/vm.local.yaml`, or `$AWT_VM_CONFIG`); no image path, snapshot name or
credential is committed. Protocol: `docs/vm-protocol.md`; VMs worth building:
`docs/reference-vms.md`.

## 4d. Reading a visual comparison (and not over-claiming from it)
```bash
python3 -m awt.visualdiff shot.png reference.png                  # 0 match, 1 mismatch, 3 incomparable/unavailable
python3 -m awt.visualdiff shot.png --mod mod.wh.cpp --diffmap diff.png --json out.json
python3 -m awt.visualdiff shot.png reference.png --report .sandbox/report.json   # additive attach
python3 -m awt.visualdiff --show-config --mod-id taskbar-clock    # which thresholds will be applied
```
The section is **descriptive, not a verdict**. It is added next to `verdict.level`
(`visual_comparison`, plus `verdict.visual_comparison_note`) and never changes it, so a
matching picture does not upgrade `loads_no_crash` and a mismatch does not downgrade a
verified hook.
* Read `checks`, not just `status`: every rule is reported with its value, threshold,
  `direction` (`at_least` floor / `at_most` ceiling) and whether it passed, so you can see
  *which* rule decided. Similarity floors hide small sharp changes — a window shifted by
  two pixels keeps 98.7 % of the image similar — which is what `max_differing_ratio` and
  `max_region_area` are for.
* Act on `regions`: box, area, worst delta, centroid, and `coordinate_precision` (exact,
  or approximate after downscaling). Coordinates are relative to the ROI when one was
  used.
* `incomparable` means the two images cannot be compared as they are (say, different
  resolutions). Fix the capture or pass `--resize` / `--roi`; the resize is then recorded
  as an approximation. `unavailable` means a file could not be read — never present that
  as a zero difference.
* Record which implementation ran: `ssim-gaussian-11x11-numpy` and `ssim-block-8x8-pure`
  are both valid structural similarities and their numbers are **not** interchangeable.
  Configure `ssim_min_numpy` / `ssim_min_pure` separately if you use both.
* Thresholds resolve built-in defaults ← file `defaults:` ← mod ← reference
  (`<mod>.visual.yaml`, `configs/visual.local.yaml`, or `--config`). Reference screenshots
  are images of Microsoft interfaces: they live in the git-ignored `.cache/refshots/` and
  are **never committed**. A configured reference that does not exist yet reports
  `unavailable`. Details: `docs/visual-diff.md`.

## 4e. Visual playground preview
```bash
python3 -m awt.cli preview examples/visual-playground.wh.cpp
python3 -m awt.cli preview examples/visual-playground.wh.cpp --settings enabled=false
```
Open the printed `index.html` (self-contained; images embedded), read `preview.json`
and quote `verification` and phase statuses. This is a forced Win32 specimen under
Wine, not the mod's metadata target, Explorer or real Windhawk. Only client pixels
are captured. `captured` means clean completion and two comparable captures, not
that the mod works; match/mismatch is descriptive. Missing tools return exit 3 with
no substitute screenshots. Never show generated unit-test image fixtures as real
captures. There is no live desktop or hot reload. Do not expose the repo, prefixes
or arbitrary execution endpoints via a preview server. Runtime acceptance:
`python3 tests/run_preview_tests.py`; details: `docs/visual-preview.md`.

## 4f. Windhawk PR validators (offline replay)
Use this when asked whether a PR could be accepted; never answer from the Wine verdict alone.
```bash
python3 -m awt.prgate mod.wh.cpp --author LOGIN --pr-body pr-body.md \
    --author-id 123456 --json .sandbox/prgate-report.json
```
It runs upstream's *own* `pr_validation.py` (hash-pinned snapshot) against a synthetic
one-file PR diff, plus a dated catalog snapshot. Read `verdict.submission_readiness`,
`verdict.blocking_errors`, `verdict.review_items`, every gate's `status` and
`verdict.not_verifiable_here` literally:
* `blocked` — upstream errors; fix them before submitting.
* `needs_manual_review` — no errors, but review items or an unverified X account.
* `ready_for_ci` — no local blockers. Say "no local blockers"; **never** "accepted",
  "approved" or "will be merged".
* `unknown` — the validator did not complete. Report nothing as checked.
The official compile matrix (Windhawk 1.6.1, 1.7.3, 2.0.0-beta.1), PR flow/AI review
and human approval are always `unavailable`/`not_verifiable_here`. Quote that list, not a
guess. `docs/pr-readiness.md` has the snapshot provenance and refresh procedure; keep the
snapshot hashes verified with `python3 tests/unit/run_unit.py prgate`.

## 4h. Reviewing a mod before submitting (the reconstructed AI reviewer)
When asked "what is wrong with this mod?" or "does this look like the AI reviewer
would accept it?", do not improvise a review and do not claim to have upstream's
prompt (it is not public).
```bash
python3 -m awt.reviewprompt mod.wh.cpp --review --out review.md --json scan.json
python3 -m awt.reviewprompt mod.wh.cpp --profile update      # update PR
```
`--review` composes the document in the upstream format (numbered findings,
`Optional improvements`, `Code overview` with `Code regions` and `Side effects of
interest`, `Next steps`); its first line says it is a reconstruction. Report its
`blocking` items as candidates and its `Maintainer's call` items as decisions.
Give `review-packet.md` to a model as the reviewer, then cross-check its findings
against `scan.json`. Report `severity` (`blocking` / `maintainer` / `optional`) and
`confidence` (`observed` = seen verbatim in the 17 published reviews,
`documented` = a wiki rule, `inferred` = plausible, not observed) literally.
* A scan match is a **candidate**, not a defect. A clean scan is **not** a clean
  bill of health: say that. The scan is regex over comment-stripped text.
* Never turn a finding into "verified", "tested" or "works". The scan compiles
  nothing, runs nothing and never changes `verdict.level`.
* `maintainer` findings (persistent registry/system changes, network, elevation,
  overlap with an existing mod) are decisions: present facts and options, do not
  decide for the author.
* When a finding does not hold up, say so; the upstream process explicitly allows
  rejecting an AI finding with a reason.
If the code under review is your own, do not skip to judgement: run
`python3 -m awt.reviewprompt mod.wh.cpp --self-review DIR`, answer one lens per
call without the scan in context, run `--verify`, and then `--check-answers` on
every answer. A cited line that does not point at the quoted snippet means the
answer came from memory of an older revision: report it as unusable instead of
using it. Self-review never proves the mod works.

The scan covers 13 categories and 40 rules. Two of them exist because a mod
inside `explorer.exe` that gets it wrong does not throw: it takes the desktop
down. `crash.*` (a hook that calls itself instead of the saved original, an
unchecked `FindWindowW`, a fixed buffer, a recursive function) and `shell.*`
(`INFINITE` waits, blocking sends, re-entering user32 locks from a hook,
terminating the host) are reported with the same severity buckets as the rest:
`blocking` for what freezes or crashes the shell, `maintainer` for "restart the
shell" decisions. When a mod targets `explorer.exe`, say out loud what runs on
the host's UI thread and what waits without a deadline - a category with no
match is a question to answer, not a pass.

Background, evidence and the checklist: `docs/mod-review-prompt.md`. The packaged
skill is `skills/windhawk-mod-review/SKILL.md`; `python3 -m awt.reviewprompt
--schema` prints the JSON contract, and `python3 tests/unit/run_unit.py skills`
checks the packaging stays consistent with the tool.

## 4i. Running the mod for real (windhawk-ai-lab)
The review is static. To find out whether a mod hangs or crashes `explorer.exe`,
hand it to the external Windows lab instead of claiming a result:
```bash
python3 -m awt.labprep run mod.wh.cpp --yes               # the whole loop (~10 min of CI)
python3 -m awt.labprep plan mod.wh.cpp --out lab/         # scenario.json + mod + notes
python3 -m awt.labprep review report.md --mod mod.wh.cpp  # read what the runner published
```
`run` writes a `test/...` branch on the lab repository and dispatches its
workflow: never call it without the user's go-ahead, and never without `--yes`.
If the token cannot write there, say which of the two ways forward applies; do
not retry the same push.
Upload `lab/scenario.json` and `lab/active_mod.wh.cpp` to
`babamohammed2022/windhawk-ai-lab`, download `latest/report.md` from its
`ci-results` branch, then `review` it next to the static review.
* A lab PASS is **not** an approval and **not** proof that the risky path ran: the
  runner is Windows **Server** at 1024x768, its assertions only check that window
  classes exist, the crash check reads Application events 1000/1001/1002, and the
  scenario may never reach the code under suspicion. Quote the composed
  "What this run does not prove" block instead of summarising it away.
* The lab restarts `explorer.exe` on purpose before testing (and a tool mod can
  leave two of them): a taskbar pid change is not a defect of the mod.
* `mod-log.txt` empty or `mod_loaded: false` is a known log-capture gap on that
  runner, not evidence that the mod failed to load.
* Never write "tested on Windows" from a `plan` alone: `plan` writes files and
  runs nothing.

## 4g. Simulated desktop lab
For window/menu/flyout experiments use the additive lab, never the Wine verdict alone:
```bash
python3 -m awt.desktop mod.wh.cpp                 # or --no-mod for the control
python3 tests/unit/run_unit.py desktop            # offline logic
python3 tests/run_desktop_tests.py                # real Wine, exit 3 if unavailable
```
Read `status`, `assertions`, `verification.verified`, `verification.simulated` and
`verification.not_verifiable_here` literally. `passed` means: this bespoke Win32
scene, loaded in-process through the shim, produced these observed pixels and markers.
The process is `awt-desktop.exe`, **not** explorer.exe. The Win10 profile may
register a synthetic child class named `Shell_TrayWnd` inside that process; it is
still not Explorer and never replaces the shell.
Never say "loaded into Explorer", "verified on Windows" or "the mod works" from this.
`input-click`/`input-key` only report what `SendInput` returned; the default scenario
uses synthetic WM_* messages. Internal-symbol hooks stay `not_verifiable_here`.
Use `--scenario taskbar-compat` / `tests/run_taskbar_probe.py` only to observe a
real mod's build/init refusals and errors; never claim that Explorer, resource
downloads or internal-symbol hooks work here. See `docs/desktop-lab.md` for the
architecture, sources and licensing constraints:
no ReactOS code/assets, no leaked Windows code; raise licensing doubts with the maintainer.

## 5. Iteration rules
- Change one thing at a time; re-run `./run.sh`; compare with the previous report in
  `.sandbox/history/`.
- A call to an unimplemented shim function, or a Windhawk-specific compile error, is a
  probable SHIM bug: consult `docs/official/`, fix the shim, add a regression test in
  `tests/`, re-run. Edit the mod only when the mod itself is wrong.
- Keep `docs/shim-status.md` fresh: `python3 -m awt.conformance`.

## 6. Links
See `docs/links.md` (all URLs verified). Official headers cached in `docs/official/`.
For background on what the real engine does — injection, mod lifetime, API,
tool mods — read `docs/how-windhawk-works.md` (Italian, source-based summary).
Never use that background to claim that this bench performs those steps.

## 7. Safety
Everything stays inside this repository directory: Wine prefix, logs, builds and
storage live in `.sandbox/`. Never write outside it; never touch host config except
the per-prefix registry (CrashHandler) that `setup.sh` sets inside `.sandbox/prefix`.

## Optional LiberNT evidence (separate from the normal verdict)
For reviewed Win32 sources and a Linux x64 cross-build host, see
[the unattended guest runbook](vm/libernt/AUTOMATION.md). It uses the existing
builder, not Wine injection or an installed Windhawk service. Never promote a
LiberNT initialization report to a Windows or public-hooks verdict. No BenchDesk
bundle is required for this headless path. Existing defaults remain unchanged.
