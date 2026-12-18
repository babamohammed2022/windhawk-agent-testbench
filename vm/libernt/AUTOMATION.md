# Agent guide: one reviewed mod, one disposable LiberNT boot

## Choose the right path

| Need | Use | Evidence |
| --- | --- | --- |
| Compile with the existing x64 shim | `run_mod.py --build-only` | Compiler diagnostics and hashes; nothing executed in a guest |
| Observe one Win32 DLL in a clean secondary OS | `run_mod.py` with the image and firmware | Probe stages, optional shim log, before/after screenshots |
| Browse a cached catalog, try builds manually | [BenchDesk instructions](README.md) | Interactive observations, separate payload required |
| Exercise the existing Wine public-hook tests | Repository root `run.sh` | Normal `awt` report, unchanged |
| Verify Microsoft Explorer, real service injection or private symbols | A separately authorized Windows environment | Windows-specific observations only |

The automated path needs **no BenchDesk download, Windows license key, guest Python, guest compiler, guest agent service, network interface or GitHub token**. It is an opt-in sidecar, not a replacement for the core report or a claim that all mods work. Do not edit the upstream default backend to enable it.

## Scope and safety

Only use sources, toolchains and firmware you trust on a disposable, unprivileged Linux machine. Read the code before supplying `--trusted-source`. It is a required acknowledgement, not a security check. The compiler runs on the **host**; the resulting DLL runs in the guest with the rights of its session. Do not expose secrets in source, settings, host files, environment, logs or screenshots. Run with a clean environment. No host folder is shared with the guest. Never run the probe against a production disk. QEMU is not a guarantee of isolation. Treat reports from a guest as untrusted observations, not proof against a malicious mod. Never automatically execute commands from logs or output files.

The runner creates a new output directory, builds a small standalone `go.exe`, copies the DLL, settings and available pthread runtime to a fresh data disk, then appends that disk's filesystem to a **new** UEFI guest. Only a temporary copy is writable. Network is disabled. The original archive and checkout are not used as VM disks. QMP uses private process pipes; no listening ports, password or guest TCP bridge. The runner does not modify the user's installed OS or install the Windhawk service.

## 1. Host requirements

Start at the repository root. Linux, Python 3.10+, QEMU x86_64, combined OVMF firmware, MinGW-w64 x86_64 C and C++ (POSIX threading recommended), MinGW binutils and `mtools`. Use the project's normal compiler environment. Check available packages with your distro. Debian 12 example for a user who administers the host:

```sh
sudo apt-get install python3 qemu-system-x86 ovmf mtools gcc-mingw-w64-x86-64-posix g++-mingw-w64-x86-64-posix binutils-mingw-w64-x86-64
command -v qemu-system-x86_64 x86_64-w64-mingw32-g++ x86_64-w64-mingw32-gcc x86_64-w64-mingw32-nm mcopy mtype mformat mdir
python3 -m unittest discover -s vm/libernt -p 'test_*.py'
```

Do not install packages without permission. If unavailable, record a skipped prerequisite instead. Allow 4 GiB of free local space and RAM for 1280 MiB of guest memory plus host overhead. Use a real filesystem supporting hard links. Avoid `/tmp` when it is a small RAM disk. Set `TMPDIR` for the compiler if necessary. Keep evidence outside the repository. The probe makes a fresh ~1.5 GiB disk per run, not an incremental update to a user disk.

## 2. Acquire the exact system image once

Use the [official LiberNT release](https://github.com/LiberNT/LiberNT/releases/tag/nt10.0-043-2555-g8e478a22a1e). The runner consumes the ZIP, **not** a LiveCD or an extracted ISO. With permission to download the public image:

```sh
mkdir -p "$HOME/libernt-inputs"
IMG="$HOME/libernt-inputs/LiberNT.zip"
FW=/usr/share/ovmf/OVMF.fd
curl -fL --output "$IMG" 'https://github.com/LiberNT/LiberNT/releases/download/nt10.0-043-2555-g8e478a22a1e/LiberNT-img-clang-amd64-Debug-target0xA00-8e478a22a1e.zip'
printf '%s  %s\n' 059d153ae68415503461fe171725b32c62b5bd6e1da68ce7142240c7f348fba0 "$IMG" | sha256sum -c -
test -r "$FW"
```

Choose an unused destination for curl. `system.py` also checks the ZIP size, digest and inner `ReactOS.img` hash before using it. Do not silence mismatches. A different release requires a reviewed update to the partition layout, startup timing, firmware and expected hashes. Use an x64 **combined** OVMF image. Do not pass a VARS file or assume every distro ships the combined file. Record the firmware source/version separately.

## 3. Verify the build without booting

```sh
RUNNER=vm/libernt/run_mod.py
FIXTURE=vm/libernt/smoke.wh.cpp
EVIDENCE=$(mktemp -d "$HOME/libernt-run.XXXXXX")
python3 "$RUNNER" "$FIXTURE" --trusted-source --build-only --out "$EVIDENCE/compile"
cat "$EVIDENCE/compile/report.json"
```

Expected: `compiled_only`, `mod_test=not_run`. `build.json` has compiler diagnostics, exports, toolchain details and warnings from `awt.builder`. Transient paths in it describe the removed staging directory. The binary isn't retained. If `@id` is missing, supply a reviewed, explicit simple ID in a separate fixture; do not silently edit the upstream mod. IDs allow ASCII letters, digits, underscores and hyphens with an alphanumeric first character. Testbench compatibility headers and toolchain behavior differ from official Windhawk. For native-only dependencies, record the limits rather than faking a result.

## 4. Run the full visible fixture

```sh
python3 "$RUNNER" "$FIXTURE" --trusted-source --archive "$IMG" --firmware "$FW" \
  --out "$EVIDENCE/visible" --boot-wait 180 --observe 15 --timeout 600
cat "$EVIDENCE/visible/report.json"
```

The first boot installs devices. Timing is deliberately explicit: the host waits, takes `before.ppm`, sends Win+R and `D:\BD\go.exe` on the US keyboard using QMP, waits for the observation interval, captures `after.ppm`, stops the disposable VM, then reads the offline FAT32 volume. It never reruns a failed launch automatically. If the desktop was not ready, use a **new output directory** and increase `--boot-wait` and `--timeout`. Do not send arbitrary text to a guest whose foreground window you cannot identify. A guest that has changed drive letters or keyboard layout needs manual inspection.

For the fixture, look for a window titled **Windhawk shim | LiberNT smoke fixture**. Verify that it was absent before and present after. A report alone does not establish this. PPM is a portable image format. With ImageMagick installed: `convert "$EVIDENCE/visible/after.ppm" "$EVIDENCE/visible/after.png"`. Keep the originals as evidence.

## 5. Run your own mod

Repeat the invocation with a reviewed `.wh.cpp` instead of the fixture. Optional `--settings /path/to/overrides.json` accepts a JSON object with the upstream builder's flat keys and values. Unknown keys fail the run. The runner itself does not initiate prompts, remote dependency installation or downloads in the guest. Review build warnings even on exit 0.

`go.exe` sets storage, settings and log paths, calls `LoadLibrary`, `Wh_ModInit`, the shim's `AwtModInitReturned`, and optional `Wh_ModAfterInit`, then pumps messages. Only that process hosts the DLL. The runner does **not** emulate process selection, `@include`, `@exclude`, tool-process modes, Microsoft shell internals or actual Explorer injection. It cannot load a missing dependency on your behalf. Hooks may have no suitable target. It does not assert a hook fired, benchmark timing, exercise unload, or confirm that the process stayed alive after reporting. The disposable VM is intentionally stopped, not saved as a clean OS baseline.

## 6. Evidence and exit contract

| Artifact | Meaning |
| --- | --- |
| `report.json` | Host stage, input hashes when available, observation duration, status and limitations |
| `build.json` | Builder result, including errors and warnings |
| `qemu.log` | Hypervisor stderr; may be empty |
| `before.ppm`, `after.ppm` | Raw QEMU screenshots; inspect them before claiming visible changes |
| `result.json` | Last guest stage written; absence is not a negative hook test |
| `mod.log` | Optional shim messages, up to 1 MiB; empty is possible |

Exit 0 means compile-only success **or** a guest-reported initialization, depending on the command. Exit 2 during collection means an incomplete/negative guest stage (also argparse usage errors before a run). Exit 1 indicates a setup, compiler, QEMU, timeout or collection error. Fresh output paths are required; errors before output creation may not produce a report. Never read an old report as evidence for a new attempt.

`loading`, `initializing`, `applying`, `after_init` are checkpoints, not passes. `load_failed` carries a Win32 error (e.g. 126: missing module or dependency). `missing_export`, `init_refused` and `apply_failed` are explicit negatives. `initialized` with integer code zero is the only accepted positive observation. A crash can leave only a partial checkpoint. A blank or damaged result means **inconclusive**. Use `before.ppm` to distinguish a slow boot from a probable DLL issue. A watchdog deadline is not a hard OS resource limit; keep an external job timeout too.

## 7. Report back to a maintainer

Include revision, source hash, build warnings, target OS, guest host process, settings, exact trigger, before/after observations, contradictory evidence, reproducibility and next test. Redact secrets and private paths. A useful statement is: “Initialization was reported in go.exe on LiberNT. A new window was observed. Explorer integration and Windows behavior remain unverified.” Do not mark a mod working on real Windows based on a screenshot or return code. Keep this sidecar separate from `.sandbox/report.json` and the repository's verified Wine evidence. When validation requires private symbols or Microsoft shell behavior, stop and request a real Windows run.
