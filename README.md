# A Modest Testbench for Windhawk Mods
### (working title: `automatic-windhawk-testing`; suggested GitHub name: `modest-windhawk-testbench`)

An unofficial, provisional bench where AI agents (and humans) can compile, load and
exercise a Windhawk mod (`.wh.cpp`) end-to-end, and receive a structured JSON report
that separates **verified** from **simulated** from **not verifiable without real
Windows**. It claims only what it has executed, and since Feature 2 it also says
*where*: the default backend is headless Wine on Linux, and the same report can be
produced by a native Windows CI runner or by a Windows VM you own.

*This project is not Windhawk, is not affiliated with it, and does not pretend to
replace testing on a real Windows machine.*

It is NOT Windhawk: no real service, no hooking of internal shell components. A green
result means *compiles, loads, public-API hooks behave, no crash in the sandbox*.

## Quick start
```bash
./setup.sh                      # once; idempotent
./run.sh examples/hello-log.wh.cpp
cat .sandbox/report.json
./tests/run_tests.sh            # the tool's own acceptance suite
```

## Longitudinal monitor

The monitor sweeps mod sources from a tab-separated subject list, runs each
through an external command template, compares report verdicts with its local
SQLite manifest, and writes `feed.json`, `dashboard.html`, `issue-body.md` and
`summary.md`. State and feed files belong under `.cache/monitor/`; the workflow
runs weekly and can also be started with `workflow_dispatch`. The scheduled
workflow prepares the existing Wine/MinGW toolchain and discovers every
`examples/**/*.wh.cpp` source automatically. Each source's SHA-256 is used as
its sweep version, so edits are picked up without manually bumping a version;
unchanged sources are skipped on later sweeps. For manual curation, use
`monitor/subjects.tsv`; for automatic discovery, pass `--subjects-dir`.

Try a single real mod locally:

```bash
mkdir -p .cache/monitor
printf 'examples/hello-log.wh.cpp\t1.0.0\n' > .cache/monitor/one-subject.tsv
AWT_OFFLINE=1 python3 -m awt.monitor \
  --root . \
  --state-dir .cache/monitor/local \
  --subjects-file .cache/monitor/one-subject.tsv \
  --run-cmd 'python3 -m awt.cli run {subject}' \
  --publish
```

The subject file format is `source-path<TAB>version`; update the version when
the source changes. The command template is split into argv (no shell is used)
and `{subject}` is passed as one argument. The current `awt.cli run` writes its
report to `.sandbox/report.json`; the monitor ingests that report into its own
state directory. Repeated sweeps skip a source/version already recorded. Use
`--full` to re-run it. Exit code **3** means no mod execution was possible, not
that the mod failed; inspect the report's `not_executed` level and grey health.

A smoke run in this environment produced `hello-log / not_executed / grey`
because Wine, MinGW and Xvfb are unavailable here. That is an honest skipped
execution, not a green runtime result. With the toolchain installed, inspect the
four feed files under `.cache/monitor/local/` after the run.

## Visual playground — before / after

```bash
python3 -m awt.cli preview examples/visual-playground.wh.cpp
python3 -m awt.cli preview examples/visual-playground.wh.cpp --settings enabled=false
```

Open the printed `index.html`: a self-contained viewer shows real Win32 client
captures without/with the mod, the derived difference map, logs and provenance.
Edit, rerun and open the new report. The demo uses a real `DrawTextW` inline hook
to paint a visible accent. Each phase uses fresh Wine/display/storage state; no
fake screenshots are substituted when prerequisites, compilation or execution fail.

**Linux + Wine/MinGW/Xvfb required.** This is a static specimen preview, not a live
Windows desktop, Explorer or hot reload. Pixels do not prove functional correctness.
Details, statuses and runtime acceptance: [visual preview](docs/visual-preview.md).

## Offline checks, settings cases and batch execution

```bash
python3 -m awt.cli check examples/settings-demo.wh.cpp --json .sandbox/check.json
python3 -m awt.cli run examples/settings-demo.wh.cpp --mode self --settings enabled=false --settings retries=0
python3 -m awt.cli batch examples/ --json .sandbox/batch.json --junit .sandbox/junit.xml
```

`check` is heuristic source analysis, not compilation or execution. Settings
support flat scalar overrides; the current shim cannot decode JSON escapes, so
unsupported override strings/shapes are rejected rather than silently altered.
The VM guest protocol does not yet support overrides and explicitly refuses them.

Execution reports add descriptive `static_checks`, `hook_coverage` and `crash`
sections where evidence is available. Host activity markers record **attempted**
API calls; hook firing counts still come from the mod's own logs, not independent
instrumentation. These sections do not change `verdict.level` or prove behaviour.

Batch runs are sequential, retain every report in the batch JSON, and export
JUnit. Exit codes: **0** execution outcomes positive, **1** failure/unknown/timeout,
**2** usage/output error or empty discovery, **3** at least one unexecuted mod
(without failures). Unlike historical `run`, batch treats crash/load failures as
CI failures and requires confirmed init plus a zero exit code for positive levels.
Intentional failures in `examples/` are not a green regression suite.

## Fidelity-oriented report (additive v1)

Every execution report now carries four extra, **descriptive** sections next to
the unchanged `verdict.level`:

- `capabilities.items` — one entry per capability (`compile`, `load`,
  `public_hooks`, `internal_symbols`, `settings`, `persistent_storage`,
  `target_shell`, `injection`, `tool_mod`, `disassembly`, `url_fetch`,
  `dynamic_select`, `unload_hook_integrity`, `screenshot`), each with a status
  and the evidence behind it: `verified` (executed here), `simulated`
  (emulated by this bench), `not_verifiable` (needs real Windhawk/Windows),
  `not_executed`, `failed` or `not_applicable`;
- `api_inventory.apis` — every `Wh_*` / `WindhawkUtils::*` call visible in the
  source, with its status against the cached official headers and the shim;
  unknown names and stubs are also listed in `fidelity_warnings`;
- `target_selection` — `@include` / `@exclude` matching and the declared
  stand-in, separate from the runtime target/fallback in `include_analysis`;
- `build.toolchain` and `build.compiler_options` — the compiler versions that
  actually answered `--version`, effective `-std=`, accepted/rejected
  `@compilerOptions`, libraries and flagged unknowns.

```bash
python3 -m awt.cli check examples/settings-array-demo.wh.cpp
python3 -m awt.cli run examples/hook-createfilew.wh.cpp
python3 -c 'import json; r=json.load(open(".sandbox/report.json")); print(r["capabilities"]["summary"])'
```

These sections never promote a simulation to a pass and never downgrade or
upgrade `verdict.level`. A `verified` capability means this bench executed
something that demonstrated it; it never means "works on Windows". See
[`docs/fidelity-gap.md`](docs/fidelity-gap.md) for the observed comparison and
[`docs/limitations.md`](docs/limitations.md) for what stays out of reach.

## Shell-recreation mods: what the bench can and cannot show

For mods that recreate a Start menu, taskbar, network flyout or classic dialog,
`run` now adds `shell_surfaces`: detected Win32/UI surfaces, the stand-in (if
any) and whether the observation would be `simulated` or `not_verifiable`. It
also provides a short `verification_plan` of checks to run on real Windows.

```bash
python3 -m awt.cli run /path/to/shell-recreation.wh.cpp
python3 -c 'import json; r=json.load(open(".sandbox/report.json")); \
print([(s["id"], s["coverage"]) for s in r["shell_surfaces"]["surfaces"]]); \
print(r["shell_surfaces"]["verification_plan"])'
```

A `start_menu`, `network_shell`, `common_dialogs`, `dark_mode_undocumented` or
`resources_download` surface has no faithful stand-in here: the report says
`not_verifiable` and the agent should stop and list the remaining Windows
checks instead of calling the mod good. `taskbar`, `tray_icon`, `menus`, `dwm`
and `control_panel` can be *observed* only through declared stand-ins and stay
`simulated`. The human summary prints `real Windows: unknown` for any report
where nothing was executed; it never implies that a shell mod needs no Windows
verification. Third-party mods may be GPL-3.0: this repository never vendors
their source, only the static analysis code that reads a user-supplied file.

## PR readiness — replay Windhawk's PR validators (offline)

Before submitting a mod to `ramensoftware/windhawk-mods`, replay the checks that
the upstream repository actually runs, using **upstream's own validator** (a
dated, hash-pinned snapshot), not an imitation:

```bash
python3 -m pip install pyyaml                       # the upstream script needs it
python3 -m awt.prgate mod.wh.cpp --author LOGIN --pr-body pr-body.md \
    --author-id 123456 --json .sandbox/prgate-report.json
```

It reproduces the one-file PR diff that upstream's `PR mod validation` job sees
and reports blocking errors, review items and the gates that cannot be run here
(official Windhawk compile matrix, X account verification, PR flow/AI review and
human approval). `ready_for_ci` means *no local blockers*, **not** "accepted" and
not "will be merged"; the verdict always carries `not_verifiable_here`.
Snapshot provenance, limits and refresh procedure: [`docs/pr-readiness.md`](docs/pr-readiness.md).

## Reviewer prompt, reconstructed — finding defects in AI-written mods

The `/ai-review` bot does not publish its prompt. This bench reconstructs its
*behaviour* from 17 published review comments and turns it into a prompt packet
plus a heuristic defect scan with line numbers — the fastest way to find the
mistakes an AI-written mod usually ships with (work inside `Wh_ModInit`, threads
that outlive `Wh_ModUninit`, hooks on hot APIs installed regardless of settings,
missing DPI handling, undisclosed registry/network side effects):

```bash
python3 -m awt.reviewprompt mod.wh.cpp --review --out review.md   # the review itself
python3 -m awt.reviewprompt mod.wh.cpp --out review-packet.md --json scan.json
python3 -m awt.reviewprompt tests/fixtures/review-vibecoded.wh.cpp   # what it reports
```

`--review` composes the document in the same format as the published comments
(identical opening lines, numbered findings, `Optional improvements`, `Code
overview`): 13 categories and 40 rules, including a dedicated `leaks` one (GDI
objects, handles, COM references, modules acquired and never released) and two
about the host process itself — `crash` (a hook that calls itself instead of the
saved original, an unchecked `FindWindowW`, a fixed buffer) and `shell`
(`INFINITE` waits, blocking sends, re-entering user32 locks from a hook,
`TerminateProcess` on the shell). Those two are why the scan exists for mods that
target `explorer.exe`: getting them wrong does not throw an exception, it takes
the desktop down.

The packet is input for a model, not a verdict: every finding is a candidate with
`severity` and `confidence` (`observed` in the real reviews, `documented` in the
wiki, `inferred` otherwise), and a clean scan is not a clean bill of health.
Reconstruction, evidence and limits: [`docs/mod-review-prompt.md`](docs/mod-review-prompt.md).
Packaged for agents, with front matter, procedure and success criteria:
[`skills/windhawk-mod-review/SKILL.md`](skills/windhawk-mod-review/SKILL.md).

### Running it on Windows instead of reasoning about it

The scan cannot tell you whether the mod freezes Explorer; a real runner can try.
[`babamohammed2022/windhawk-ai-lab`](https://github.com/babamohammed2022/windhawk-ai-lab)
compiles the mod with Windhawk's own clang, injects it into a real
`explorer.exe` on a Windows runner, drives input, screenshots the desktop and
reads the Application event log for crashes and hangs. This repository only
connects the two ends and refuses to oversell the result:

```bash
python3 -m awt.labprep run mod.wh.cpp --yes               # push, dispatch, wait, read (~10 min)
python3 -m awt.labprep plan mod.wh.cpp --out lab/        # or prepare the files by hand
python3 -m awt.labprep review report.md --mod mod.wh.cpp # read what the runner published
```

`run` needs a token that may write to the lab repository; without it, the
command fails with the two ways forward instead of a traceback.

`review` prints the verdict, the environment, the assertions, the crash check and
then **"What this run does not prove"**: the runner is Windows **Server** at
1024x768, its assertions only check that window classes exist, events
1000/1001/1002 miss a host that freezes without logging anything, and a PASS with
open `crash`/`shell` candidates in the source means the scenario may never have
reached that code. Details, and what was measured rather than assumed:
[`docs/mod-review-prompt.md` §9c](docs/mod-review-prompt.md). Fixture: a real
report published by the lab, kept verbatim in
`tests/fixtures/lab/report-pass.md`.

**Roadmap (Italian): [reducing manual Windows testing](docs/testing-roadmap.md).**
The highest-value next step is behavioural scenarios with assertions and clean vs
mod comparisons, followed by calibration against real Windhawk on Windows client.
The expanded C++ activity driver still needs runtime acceptance on a Wine/MinGW
machine; Python unit tests alone cannot validate it.

## Simulated desktop lab (Feature 5)

A repeatable Win32 scene under Wine/Xvfb for mods that create windows, menus or
flyouts. It is **not** Explorer and not a Windows shell; it loads the mod through
this bench's shim, runs a scripted interaction and captures the whole simulated
desktop with concrete assertions.

```bash
python3 -m awt.desktop examples/visual-playground.wh.cpp
python3 -m awt.desktop --no-mod           # negative control
python3 -m awt.cli desktop mod.wh.cpp
python3 -m awt.desktop mod.wh.cpp --scenario taskbar-compat --no-mod-effect
python3 tests/run_taskbar_probe.py --mod /path/to/win81-taskbar-recreation.wh.cpp
```

The default surface is a Win10-like strip drawn with public GDI calls;
`--profile basic` restores the minimal strip. A probe logs visible windows,
appbar calls and any errors/crash markers. `taskbar-compat` observes a real
public taskbar-recreation mod from a user-supplied clone; it does not vendor it
or claim that Explorer/symbol-hook behaviour works. Each attempt writes
`.sandbox/desktop/<id>/report.json`, logs and `capture.png`.
`status: passed` means the scene, capture and assertions were observed in that
Wine process; it never means "works on real Windows". Missing Wine/MinGW/Xvfb
returns exit 3 with `not_executed`. Details, action language, sources and
licensing notes: [`docs/desktop-lab.md`](docs/desktop-lab.md).

## Symbol matrix — shell mods, checked on Linux (Feature 1)
The bench cannot hook `twinui.pcshell.dll` under Wine, but it *can* answer the
question that decides whether such a mod does anything at all: does the internal
symbol it asks for exist in the Windows build the user runs?

```bash
python3 -m awt.symbols examples/internal-symbol-demo.wh.cpp     # CLI table
python3 -m awt.symbols mod.wh.cpp --json .sandbox/symbols.json  # report section
python3 -m awt.symbols mod.wh.cpp --list                        # no network at all
python3 -m awt.cli run mod.wh.cpp --symbols-json .sandbox/symbols.json
```

It extracts the symbols and target modules from the mod source, resolves each
module + build to a PE signature (pinned table or winbindex), downloads the PE
and its PDB from Microsoft's public symbol server into the git-ignored
`.cache/`, parses both with the pure-Python readers in `awt/pe.py` and
`awt/pdb/`, and reports per symbol per build: `found` / `missing` / `ambiguous`,
or `unknown` when the check could not be performed — never `found`. Builds are
configured in `configs/symbol-matrix.yaml` (Windows 10 1507 and 22H2, Windows 11
21H2/23H2/24H2/25H2 by default). A `found` is a statement about **names**: it is
not an execution and it does not change the verdict ladder.
Details, evidence and limits: [`docs/symbol-matrix.md`](docs/symbol-matrix.md).

## Microsoft symbol-server links for Windows 7, 8.0 and 8.1
Direct `msdl.microsoft.com` links, sizes and SHA-256 for 4,331 x64 system files.
Metadata only, no Microsoft binary is stored here.

```bash
python3 -m awt.msdl uxtheme.dll          # offline lookup, all three Windows versions
```

Agents that can only read web pages start at [`msdl-links/README.md`](msdl-links/README.md).

## Real Windows backends (Feature 2)
The same report, three places it can come from. `run.environment` records the OS,
edition, build number, product type, whether a VM was used and whether a snapshot
was restored; `verdict.indicative` carries every caveat that qualifies the level.

```bash
python3 -m awt.backends                                   # what can THIS machine run, and why not
python3 -m awt.backends --list-json                       # the same, as JSON
python3 -m awt.backends --backend self-hosted-vm --mod mod.wh.cpp --screenshot
python3 -m awt.backends.windows_ci --selftest             # native Windows backend
```

- **`wine`** — the existing path, wrapped not rewritten: Linux + Xvfb + a per-repo
  prefix. Shell outcomes stay *simulated*.
- **`windows-runner`** — compiles and runs the mod in a native Windows process.
  `.github/workflows/windows-ci.yml` does this on `windows-latest` and uploads the
  report plus a screenshot as the `windows-report` artifact. GitHub runners are
  Windows **Server** (build 20348), so shell-related outcomes are marked
  **indicative**, never verified. A mod that crashes does not fail the job: the
  verdict lives in the artifact.
- **`self-hosted-vm`** — drives a Windows VM you already have (QEMU/VirtualBox/
  Hyper-V), reverting a clean snapshot before each run, over a shared folder and a
  small in-guest PowerShell agent (`vm/agent/awt_agent.ps1`). Configuration lives in
  `configs/vm.local.yaml` (git-ignored; copy `configs/vm.example.yaml`): no VM image,
  disk path or credential is ever committed.

Even on real Windows the mod is loaded by this bench's shim host, not by the Windhawk
engine, so internal-symbol hooks stay `not_verifiable_here` — pair this with the symbol
matrix above. Details: [`docs/backends.md`](docs/backends.md),
[`docs/vm-protocol.md`](docs/vm-protocol.md),
[`docs/reference-vms.md`](docs/reference-vms.md).

## Visual comparison (Feature 3)
"Does the screen look right?" as numbers, coordinates and a picture of *where* the
difference is — with an explicit statement of what those numbers cannot prove.
Descriptive, never a verdict: the section is added next to `verdict.level` and never
changes it.

```bash
python3 -m awt.visualdiff shot.png reference.png
python3 -m awt.visualdiff shot.png win11.png win7.png --diffmap diff.png --json out.json
python3 -m awt.visualdiff shot.png --mod examples/taskbar-clock.wh.cpp --roi 0,980,1920,120
python3 -m awt.visualdiff shot.png reference.png --report .sandbox/report.json
```

Per-pixel statistics (identical / within-tolerance / differing, mean, max, RMSE,
histogram), SSIM, and divergent **regions** with box, area, worst delta and centroid.
Similarity floors alone hide small sharp changes — a window moved by two pixels keeps
98.7 % of the image similar — so two ceilings (`max_differing_ratio`,
`max_region_area`) run in the other direction and the report shows which rule decided.
Statuses are `match` / `mismatch` / `incomparable` / `unavailable` (exit 0/1/3/3):
different resolutions are *incomparable* rather than silently rescaled, and an
unreadable image is never presented as a difference of zero. No Pillow, no numpy —
`awt/png.py` reads and writes PNG itself, and with numpy installed the SSIM uses the
standard 11×11 Gaussian window instead of the documented 8×8 block fallback.
Reference screenshots are images of Microsoft interfaces and are never committed.
Details: [`docs/visual-diff.md`](docs/visual-diff.md).

## Layout
- `awt/` — Python tool: metadata parser, dependency analyzer, builder, runner, report,
  conformance checker (`python3 -m awt.conformance`), environment probe (`awt/env.py`),
  dependency-free YAML subset (`awt/yamlmini.py`), PE reader (`awt/pe.py`), PDB reader
  (`awt/pdb/`), the symbol matrix (`awt/symbols/`, `python3 -m awt.symbols`), the shared
  marker/verdict logic (`awt/verdict.py`), the execution backends (`awt/backends/`,
  `python3 -m awt.backends`), the dependency-free PNG reader/writer (`awt/png.py`) and
  the visual comparison (`awt/visualdiff/`, `python3 -m awt.visualdiff`) and the
  reconstructed reviewer prompt (`awt/reviewprompt.py`,
  `python3 -m awt.reviewprompt`) and the bridge to the external Windows runner
  (`awt/labprep.py`, `python3 -m awt.labprep`).
- `skills/` — agent skills. `skills/windhawk-mod-review/` wraps the reviewer
  prompt with a `SKILL.md` (when to use it, commands, rules, success criteria)
  and a per-category checklist in `reference/`.
- `msdl-links/` — entry point for the Microsoft symbol-server links, one page per
  two-letter file-name prefix; generated by `tools/build_msdl_index.py` from
  `win7-msdl-links/`, `win8-msdl-links/` and `win81-msdl-links/`. Lookup: `awt/msdl.py`.
- `configs/symbol-matrix.yaml` — the Windows builds Feature 1 checks against.
- `configs/visual.example.yaml` — template for visual thresholds and reference sets
  (copy to the git-ignored `configs/visual.local.yaml`, or put `<mod>.visual.yaml`
  next to the mod).
- `configs/vm.example.yaml` — template for the self-hosted VM backend (copy to the
  git-ignored `configs/vm.local.yaml`).
- `vm/agent/awt_agent.ps1` — the in-guest agent: plain PowerShell 5.1, no network, no
  credentials.
- `.github/workflows/` — `ci.yml` (ubuntu, Wine acceptance suite) and `windows-ci.yml`
  (native Windows run, report + screenshot artifacts).
- `shim/` — re-implementation of the Windhawk engine API (`InternalWh_*`) on top of
  MinHook; compiled into every mod DLL. Official headers in `shim/include/`.
- `host/` — loader: in-process self mode, or injection into a target process.
- `targets/` — `testapp.exe` (generic Win32 hook target), `trayapp.exe` (tray client),
  `enumwins.exe` (window-class probe).
- `examples/`, `tests/shim_conformance/` — mods used as acceptance tests.
- `docs/` — `how-windhawk-works.md` (spiegazione introduttiva, in italiano, con fonti ufficiali), `links.md`, `limitations.md`, `shim-status.md`, `symbol-matrix.md`,
  `backends.md`, `vm-protocol.md`, `reference-vms.md`, `visual-diff.md`, official
  headers cache.
- `host/desktop.cpp`, `awt/desktop.py` — scripted simulated desktop: windows, taskbar, notification area, input messages, capture and assertions.
- `awt/prgate.py`, `awt/prgate_runner.py` — offline replay of Windhawk's PR validators;
  `third_party/windhawk-pr-validation/` holds the hash-pinned upstream scripts and data snapshot.
- `tools/refresh_prgate_snapshot.py` — refreshes that public, metadata-only snapshot.
- `tests/unit/` — Wine-free unit tests (`python3 tests/unit/run_unit.py`), including an
  end-to-end symbol-matrix run against a local fake symbol server, an end-to-end VM
  protocol run against a fake hypervisor and fake guest agent
  (`tests/unit/fixtures/fake_vm.py`), and visual-comparison tests on generated
  screenshots (`tests/unit/fixtures/images.py`) including a byte-for-byte PNG
  cross-check against Pillow when it is installed.

## How a mod is loaded (Wine backend)
1. metadata + YAML settings parsed (`awt/metadata.py`);
2. mod compiled as x86-64 DLL with `-DWH_MOD`, linked with the shim and MinHook,
   lifecycle exports generated from `nm`+`c++filt` into a `.def`;
3. Xvfb + clean per-repo Wine prefix (`.sandbox/prefix`);
4. target chosen from `@include` (Wine-native program when possible, else sandbox
   testapp or the simulated self-host; every fallback is recorded with a reason);
5. mod initialised, hooks applied, target driven so hooks fire, teardown, logs and
   optional screenshots collected into `.sandbox/report.json`.

See `AGENTS.md` for agent workflow, `docs/limitations.md` for what Wine cannot do, and `docs/how-windhawk-works.md` for a source-based explanation of real Windhawk (in Italian).

### Optional LiberNT guest lab (experimental)

[Build a disposable BenchDesk data disk or combine it with LiberNT for UEFI](vm/libernt/README.md).
This opt-in Win32 preflight is separate from the Wine and Windows runners.
It neither runs a mod automatically nor counts guest readiness as a Windows pass.

**Unattended probe:** [compile a reviewed `.wh.cpp`, provision an offline UEFI
VM, record before/after screenshots and read the shim's initialization result](vm/libernt/AUTOMATION.md).
No BenchDesk installation required for this path. No Windows compatibility claim.
