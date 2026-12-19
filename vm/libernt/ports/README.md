# Optional LiberNT guest ports (x64)

These are separate, opt-in GUI experiments for an isolated, disposable LiberNT LiveCD (X:, BIOS, 1536 MiB, 1024×768). They do not alter the testbench runner, the Windows verdict, or the default boot image. Never launch the binaries on the host. Use a blank VM without network, shared folders or credentials. Do not run both bars together. Reboot from the stock CD to discard guest changes.

## Build on Linux

Use Bash, MinGW-w64 x64 GCC/G++, Python 3 and `python -m pip install -r seven/requirements.txt` in a virtual environment. Run from this folder. All paths below are local; supply your own licensed inputs. The scripts do not download them.

* `bash build.sh /absolute/path/to/RetroBar` takes the folder with Themes and Resources from [RetroBar v1.22.122](https://github.com/dremin/RetroBar/tree/v1.22.122). It generates `bin/theme.h`, builds the independent GDI bar, Open-Shell adapter and clock, and records hashes. This is a partial native port, not the upstream WPF application. `python stage.py old.iso new.iso` only updates an existing RetroBarNT LiveCD with those three files, not a stock CD.
* `bash seven/compile.sh` builds Panel7, the profile launcher, Open-Shell adapter and clock into `seven/bin`. Add the absolute path to a local Windows 7 SP1 ExplorerFrame.dll (6.1.7601.17514, digest pinned in nav.py) to generate the private arrow header and also build SevenFrame. The DLL is parsed as data only. The guest variant of the mod runs outside the Windhawk service. Do not copy the generated header into git.
* `seven/build.py` is an **optional** offline image recipe, not a self-contained installer. It needs the pinned LiberNT 8e478a22 boot CD, Pane7.zip, a wallpaper and extracted Open-Shell 4.4.198 x64 with Skins. It also needs external adapted payloads under `seven/bin`: bar.exe, mod.exe, test.dll (Taskbar Recreation), widget.dll (Desktop Widgets), rt.dll, oscompat.dll, libwinpthread-1.dll. Those are not built by compile.sh. See `seven/src` for the guest adapters. From `seven/`: `python build.py cd.iso Pane7.zip wallpaper.png Open-Shell new.iso`. Use only trusted inputs and a fresh output path.

## Manual checks, not automated verdicts

1. In a prepared guest, `RetroBarNT.exe --bench` hides the native bar temporarily without configuring Open-Shell, launching widgets or moving shortcuts. Ctrl+F10 toggles desktop; Ctrl+F9 closes the bar and requests restoration. Normal mode uses the adapted Open-Shell under X:\\OS and changes the live profile.
2. On the separate Seven image, `glass.exe` starts Taskbar Recreation, widgets and SevenFrame. The no-blur profile sets per-pixel background alpha to 134. Win+E opens native Explorer; its command band invokes `Panel7.exe`. This is a category launcher for real guest CPLs, not a replacement for control.exe. F12 stops SevenFrame. The launcher can hide the native tray; reboot the disposable guest if the alternate bar fails.
3. Capture baseline, stimulus, screenshots and failures outside the checkout. The Vista manifest is descriptive, not an official runner schema. This is not a real Windows or Windhawk pass. `python test_ports.py` runs configuration checks only.

## Scope and attribution

The optional lab additions in this directory are GPL-3.0-or-later (COPYING); the parent project's license is unchanged. RetroBar notices are provided separately. External projects: [Taskbar Recreation](https://windhawk.net/mods/win81-taskbar-recreation), [Desktop Widgets](https://windhawk.net/mods/win7-desktop-widgets), [Open-Shell](https://github.com/Open-Shell/Open-Shell-Menu). Third-party binaries, skins, wallpapers, generated art, full upstream mod trees and screenshots are intentionally excluded.
