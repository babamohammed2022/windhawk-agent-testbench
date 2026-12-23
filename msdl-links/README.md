# Microsoft Symbol Server links — start here

Direct `msdl.microsoft.com` links for system files (`.dll`, `.exe`, `.cpl`, `.sys`,
`.ocx`) of **Windows 7 SP1, 8.0 and 8.1, x64**: 4,331 file names, 7,182 entries. Only
metadata is stored here, never a Microsoft binary.

## Find a file

**You can only fetch web pages.** Take the first two letters of the file name, in
lower case, and open that page. It has every archived Windows version of the file:

```
https://raw.githubusercontent.com/babamohammed2022/windhawk-agent-testbench/main/msdl-links/by_name/<first two letters>.md
```

`uxtheme.dll` → `by_name/ux.md`, `ExplorerFrame.dll` → `by_name/ex.md`. Each page is
under 40 KB. Where a prefix has too many files (`ap`, `im`, `ms`, `wi`, `wm`), the page
lists which part (`ms-1.md`, `ms-2.md`, ...) holds each name. If the page does not exist, no archived file starts with
those letters.

**You have a checkout of this repository.** Use the lookup command (offline):

```bash
python3 -m awt.msdl uxtheme.dll                 # every archived Windows version
python3 -m awt.msdl explorerframe --os win7     # extension optional; win7, win8, win81
python3 -m awt.msdl 'theme*' --json             # wildcards, machine-readable
```

Exit code 0 means found, 3 means not in the archives.

## Files Windhawk mods use most

Each link is the entry with the highest package version. Windows 7 often has older
ones too: open the last column to match the build the user really runs.

<!-- generated:start (tools/build_msdl_index.py) -->
| File | Windows 7 SP1 | Windows 8.0 | Windows 8.1 | All versions and hashes |
|---|---|---|---|---|
| `explorer.exe` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/explorer.exe/56F57D18319000/explorer.exe) | [6.2.9200.20733](https://msdl.microsoft.com/download/symbols/explorer.exe/51A96735243000/explorer.exe) | not archived | [ex.md](by_name/ex.md) |
| `explorerframe.dll` | [6.1.7601.26167](https://msdl.microsoft.com/download/symbols/explorerframe.dll/6324C4651cb000/explorerframe.dll) | [6.2.9200.22484](https://msdl.microsoft.com/download/symbols/explorerframe.dll/5B1E8BBF2da000/explorerframe.dll) | [6.3.9600.19062](https://msdl.microsoft.com/download/symbols/explorerframe.dll/5B1EA4FA2fe000/explorerframe.dll) | [ex.md](by_name/ex.md) |
| `shell32.dll` | [6.1.7601.17514](https://msdl.microsoft.com/download/symbols/shell32.dll/4CE7C9A6d88000/shell32.dll) | [6.2.9200.21269](https://msdl.microsoft.com/download/symbols/shell32.dll/5438A2AE12e5000/shell32.dll) | [6.3.9600.20617](https://msdl.microsoft.com/download/symbols/shell32.dll/6322ABF6152f000/shell32.dll) | [sh.md](by_name/sh.md) |
| `shlwapi.dll` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/shlwapi.dll/56F58B7771000/shlwapi.dll) | [6.2.9200.23913](https://msdl.microsoft.com/download/symbols/shlwapi.dll/6261A8B04b000/shlwapi.dll) | [6.3.9600.20617](https://msdl.microsoft.com/download/symbols/shlwapi.dll/582A949D7000/shlwapi.dll) | [sh.md](by_name/sh.md) |
| `authui.dll` | [6.1.7601.26316](https://msdl.microsoft.com/download/symbols/authui.dll/639AA8C01de000/authui.dll) | [6.2.9200.24365](https://msdl.microsoft.com/download/symbols/authui.dll/639A9DE7237000/authui.dll) | [6.3.9600.20772](https://msdl.microsoft.com/download/symbols/authui.dll/639AB0962aa000/authui.dll) | [au.md](by_name/au.md) |
| `twinui.dll` | not archived | [6.2.9200.24365](https://msdl.microsoft.com/download/symbols/twinui.dll/639AA1C18f8000/twinui.dll) | [6.3.9600.20363](https://msdl.microsoft.com/download/symbols/twinui.dll/624E5192dd9000/twinui.dll) | [tw.md](by_name/tw.md) |
| `stobject.dll` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/stobject.dll/56F58B9043000/stobject.dll) | [6.2.9200.20708](https://msdl.microsoft.com/download/symbols/stobject.dll/5184716255000/stobject.dll) | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/stobject.dll/54503A4356000/stobject.dll) | [st.md](by_name/st.md) |
| `pnidui.dll` | [7.1.7601.23403](https://msdl.microsoft.com/download/symbols/pnidui.dll/56F58B4D1bd000/pnidui.dll) | not archived | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/pnidui.dll/5450390D9d000/pnidui.dll) | [pn.md](by_name/pn.md) |
| `batmeter.dll` | [6.1.7601.17514](https://msdl.microsoft.com/download/symbols/batmeter.dll/4CE7C4E9ba000/batmeter.dll) | [6.2.9200.20521](https://msdl.microsoft.com/download/symbols/batmeter.dll/505AB1941f0000/batmeter.dll) | not archived | [ba.md](by_name/ba.md) |
| `sndvolsso.dll` | [6.1.7601.17514](https://msdl.microsoft.com/download/symbols/sndvolsso.dll/4CE7C9CF3b000/sndvolsso.dll) | not archived | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/sndvolsso.dll/5450366040000/sndvolsso.dll) | [sn.md](by_name/sn.md) |
| `timedate.cpl` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/timedate.cpl/56F58B9583000/timedate.cpl) | not archived | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/timedate.cpl/545039FC84000/timedate.cpl) | [ti.md](by_name/ti.md) |
| `uxtheme.dll` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/uxtheme.dll/56F58BB956000/uxtheme.dll) | [6.2.9200.20534](https://msdl.microsoft.com/download/symbols/uxtheme.dll/50763659e3000/uxtheme.dll) | [6.3.9600.19597](https://msdl.microsoft.com/download/symbols/uxtheme.dll/5DF82D1B129000/uxtheme.dll) | [ux.md](by_name/ux.md) |
| `themeui.dll` | [6.1.7601.17514](https://msdl.microsoft.com/download/symbols/themeui.dll/4CE7C9CF2d2000/themeui.dll) | [6.2.9200.22569](https://msdl.microsoft.com/download/symbols/themeui.dll/5B92DCDE2c5000/themeui.dll) | not archived | [th.md](by_name/th.md) |
| `themecpl.dll` | [6.1.7601.17514](https://msdl.microsoft.com/download/symbols/themecpl.dll/4CE7C9CD21b000/themecpl.dll) | not archived | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/themecpl.dll/5450498127d000/themecpl.dll) | [th.md](by_name/th.md) |
| `dwm.exe` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/dwm.exe/56F579DA23000/dwm.exe) | [6.2.9200.20521](https://msdl.microsoft.com/download/symbols/dwm.exe/505A96ED22000/dwm.exe) | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/dwm.exe/54503CD623000/dwm.exe) | [dw.md](by_name/dw.md) |
| `dwmcore.dll` | [6.1.7601.17514](https://msdl.microsoft.com/download/symbols/dwmcore.dll/4CE7C62D192000/dwmcore.dll) | [6.2.9200.22431](https://msdl.microsoft.com/download/symbols/dwmcore.dll/5ACB7A7321c000/dwmcore.dll) | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/dwmcore.dll/54503FC022c000/dwmcore.dll) | [dw.md](by_name/dw.md) |
| `dwmapi.dll` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/dwmapi.dll/56F58A7B18000/dwmapi.dll) | not archived | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/dwmapi.dll/5450404A21000/dwmapi.dll) | [dw.md](by_name/dw.md) |
| `udwm.dll` | not archived | [6.2.9200.20521](https://msdl.microsoft.com/download/symbols/udwm.dll/505A95CEbf000/udwm.dll) | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/udwm.dll/54503C6Ed3000/udwm.dll) | [ud.md](by_name/ud.md) |
| `dui70.dll` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/dui70.dll/56F58A79f2000/dui70.dll) | not archived | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/dui70.dll/54503E181c1000/dui70.dll) | [du.md](by_name/du.md) |
| `duser.dll` | not archived | [6.2.9200.20623](https://msdl.microsoft.com/download/symbols/duser.dll/510C8F44b7000/duser.dll) | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/duser.dll/54503E5Ba4000/duser.dll) | [du.md](by_name/du.md) |
| `comdlg32.dll` | [6.1.7601.23403](https://msdl.microsoft.com/download/symbols/comdlg32.dll/56F58A7E97000/comdlg32.dll) | not archived | [6.3.9600.17415](https://msdl.microsoft.com/download/symbols/comdlg32.dll/5450469Ab6000/comdlg32.dll) | [co.md](by_name/co.md) |
| `user32.dll` | [6.1.7601.24559](https://msdl.microsoft.com/download/symbols/user32.dll/5F0FBF3Dfb000/user32.dll) | [6.2.9200.20521](https://msdl.microsoft.com/download/symbols/user32.dll/505A9A4514c000/user32.dll) | [6.3.9600.20772](https://msdl.microsoft.com/download/symbols/user32.dll/62F2AC76177000/user32.dll) | [us.md](by_name/us.md) |
| `gdi32.dll` | [6.1.7601.26167](https://msdl.microsoft.com/download/symbols/gdi32.dll/6324C3CC68000/gdi32.dll) | [6.2.9200.20708](https://msdl.microsoft.com/download/symbols/gdi32.dll/51847B16140000/gdi32.dll) | [6.3.9600.20772](https://msdl.microsoft.com/download/symbols/gdi32.dll/6369EE4614f000/gdi32.dll) | [gd.md](by_name/gd.md) |
| `win32k.sys` | [6.1.7601.26316](https://msdl.microsoft.com/download/symbols/win32k.sys/639AA1EB32b000/win32k.sys) | [6.2.9200.20683](https://msdl.microsoft.com/download/symbols/win32k.sys/516338EF3f0000/win32k.sys) | [6.3.9600.20777](https://msdl.microsoft.com/download/symbols/win32k.sys/63AFD96A415000/win32k.sys) | [wi-1.md](by_name/wi-1.md) |
| `kernel32.dll` | [6.1.7601.26321](https://msdl.microsoft.com/download/symbols/kernel32.dll/63B78B4F11f000/kernel32.dll) | [6.2.9200.20708](https://msdl.microsoft.com/download/symbols/kernel32.dll/51849085136000/kernel32.dll) | [6.3.9600.20778](https://msdl.microsoft.com/download/symbols/kernel32.dll/63B7A06B13f000/kernel32.dll) | [ke.md](by_name/ke.md) |
| `ntdll.dll` | [6.1.7601.26321](https://msdl.microsoft.com/download/symbols/ntdll.dll/63B78B0919f000/ntdll.dll) | [6.2.9200.20683](https://msdl.microsoft.com/download/symbols/ntdll.dll/515FAECF1bd000/ntdll.dll) | not archived | [nt.md](by_name/nt.md) |
<!-- generated:end -->

`comctl32.dll` is not in the table because Windows ships two of them side by side:
5.82 and 6.0 (the themed one). Choose from [`by_name/co.md`](by_name/co.md) by size
as well as version. The Windows 7 entry `6.1.7601.23403` has exactly the size of the
5.82 file (633,856 bytes), so it is probably 5.82; the 8.1 entry is of similar size.

## Download and check

```bash
curl -fL --retry 5 --retry-delay 2 -o uxtheme.dll '<URL>'
sha256sum uxtheme.dll      # compare with the SHA-256 on the page
```

The server redirects, so `-L` is required. It sometimes answers HTTP 503: retry
before concluding that a link is dead. Never commit what you download.

## Rules that avoid wrong answers

- **Copy URLs, never guess them.** The middle part of
  `<name>/<TIMESTAMP><SizeOfImage>/<name>` comes from the PE header of one exact
  build. It cannot be derived from the version number or the file size.
- **Not archived does not mean it does not exist.** The archives only contain files
  shipped in the update packages they list. `explorer.exe` is missing for
  Windows 8.1, for example.
- **`version` is the update package's version for that file**, not always the version
  in the file's own properties. In 18 cases the same SHA-256 is listed under
  different versions. To know the real one, read the downloaded file.
- **Four URLs are listed with two different hashes** and marked `conflict`:
  `adaminstall.exe`, `adamuninstall.exe`, `compattelrunner.exe`, `pclxl.dll`.
- **These links are binaries, not PDB symbols.** See below for the PDB.
- The links were checked against the server when the archives were published
  (November 2026), and 22 files were downloaded and hash-checked. They have not
  been checked again since.

## From the binary to its PDB

The PDB link needs a GUID that is inside the binary. Download it, then from the
root of this repository:

```bash
python3 - uxtheme.dll <<'PY'
import sys
from awt import pe
cv = pe.read(sys.argv[1]).codeview()
print("https://msdl.microsoft.com/download/symbols/%s/%s/%s"
      % (cv["pdb_name"], cv["signature"], cv["pdb_name"]) if cv else "no PDB record")
PY
```

## Windows 10 and 11

Not covered here. `python3 -m awt.symbols mod.wh.cpp` finds the binaries and PDBs a
mod needs on those builds: see [`docs/symbol-matrix.md`](../docs/symbol-matrix.md).

## Full data for scripts

One archive per Windows version, with full CSV and JSON, the source packages, and
tables by category:
[Windows 7 SP1](../win7-msdl-links/README.md),
[Windows 8.0](../win8-msdl-links/README.md),
[Windows 8.1](../win81-msdl-links/README.md).

`by_name/` and the table above are generated from those CSVs. After changing a CSV,
run `python3 tools/build_msdl_index.py`.
