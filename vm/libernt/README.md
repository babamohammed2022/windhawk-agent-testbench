# LiberNT guest lab · experimental

**Headless agents:** start with [AUTOMATION.md](AUTOMATION.md). The GUI dependencies below apply only to interactive BenchDesk use.

This optional sidecar builds fixed VHDs without mounting them, requiring root,
modifying `awt`, or changing any existing runner. No automatic network access.
Use a disposable VM: the LiveCD can run as SYSTEM. No host shares, credentials,
production disks, or unreviewed mod binaries. A snapshot does not isolate a
malicious guest from the hypervisor. Never use a GitHub token in this guest.

## Inputs, not committed

* Linux, Python 3.10+, mtools, MinGW-w64 x64 C compiler, QEMU x86_64.
* A **trusted external BenchDesk 0.4** portable directory (not bundled here):
  BenchDesk.exe, Native.exe, windhawk.json, runtime/, catalog/, licenses and
  dependencies. The optional `Lab.exe` is compiled from `lab.c` if absent.
  Only use a clean staging directory: the entire tree goes on disk. Never point
  this at a home directory, a repository checkout or a used guest profile.
* Optional w64devkit 1.23.0 x64 directory with `bin/g++.exe` for guest builds.
  A compiler alone does not provide offline source downloads or Windows APIs.
* [Pinned LiberNT release](https://github.com/LiberNT/LiberNT/releases/tag/nt10.0-043-2555-g8e478a22a1e).
  Use the **amd64 Debug** bootcd ISO (extracted) or **LiberNT-img** ZIP (unmodified).
  These are different artifacts. The scripts verify the ISO or ZIP and inner
  disk digest. Review compatibility, licenses and hashes before changing pins.

## Paths relative to this directory, outputs outside the repository

```sh
python3 test_lab.py
python3 lab.py build /tmp/data.vhd /path/to/BenchDesk04  # optionally --sdk /path/to/w64devkit
python3 lab.py check /tmp/data.vhd
python3 lab.py run /tmp/data.vhd /path/to/cd.iso --dry-run
python3 lab.py run /tmp/data.vhd /path/to/cd.iso
```

Default: no NIC, temporary changes only. `--online` explicitly enables NAT,
`--persist` keeps guest changes on a writable **copy**. Press Space if prompted
at CD boot, then Enter to select LiberNT, then choose LiveCD, never Install.
Run `C:\BD\Lab.exe` (or find WHLAB by label). A normal launch writes
`lab-status.json` and asks before opening BenchDesk. F8 opens the cached catalog.
`Lab.exe --check` skips the GUI: 0 files present, 2 incomplete, 10/11 path error,
12 write failure, 13 missing UI. Check return status and report freshness;
these are untrusted guest claims, not an `awt` report. With QEMU stopped after
a persistent run, `python3 lab.py status /tmp/data.vhd` reads the last report
using mtools. A missing report is an error, not a passing run. Never access a
live disk concurrently. `check` validates geometry/footer, not file authenticity.

## Single bootable UEFI disk (optional, no ISO)

```sh
python3 system.py /path/to/LiberNT-img.zip /tmp/data.vhd /tmp/guest.vhd
qemu-system-x86_64 -cpu max -m 1280 -nic none -bios /usr/share/ovmf/OVMF.fd \
  -drive file=/tmp/guest.vhd,format=vpc,if=ide,snapshot=on
```

Requires a combined x64 OVMF firmware image (tested on Debian 12). The official
ESP and NTFS contents are left untouched; slot 3 maps the appended FAT32 data
volume. Hidden-sector offsets are rebased and geometry is padded for QEMU vpc.
First boot installs devices; wait for the desktop. Run `D:\BD\Lab.exe` on the
tested layout. To retain initialization, remove `,snapshot=on` only on a copy,
shut down cleanly, then use that copy with snapshots. `lab.py check/run/status`
are for the **data disk only**. For a powered-off persistent combined disk:
`mtype -i /tmp/guest.vhd@@1074790400 ::/BD/lab-status.json`.

The builder refuses existing output paths and uses hard links on the destination
filesystem. Allow 2+ GiB free. Guest tests cannot confirm Microsoft Explorer
internals, PDB compatibility, UAC, or WinUI. This does not install Windhawk.
No OS, firmware, SDK, or third-party GUI payload belongs in this source PR.
