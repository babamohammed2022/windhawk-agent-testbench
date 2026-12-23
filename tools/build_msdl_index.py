#!/usr/bin/env python3
"""Generate `msdl-links/` from the three per-Windows archives.

    python3 tools/build_msdl_index.py           # rewrite the generated pages
    python3 tools/build_msdl_index.py --check   # exit 1 when they are out of date

The CSVs in `win7-msdl-links/`, `win8-msdl-links/` and `win81-msdl-links/` stay
the source of truth. Generated here: every page of `msdl-links/by_name/` and the
table between the `generated` markers of `msdl-links/README.md`.
"""
import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from awt import msdl  # noqa: E402  (ROOT is on sys.path above)

README = "msdl-links/README.md"
PAGES = "msdl-links/by_name"
START = "<!-- generated:start (tools/build_msdl_index.py) -->"
END = "<!-- generated:end -->"

# A page above this size is split, so that a fetch tool does not truncate it.
MAX_PAGE_BYTES = 40000

# Files that Windhawk shell mods hook or inspect most often. comctl32.dll is
# left out on purpose: "the highest version" is misleading for it (see README).
COMMON = (
    "explorer.exe", "explorerframe.dll", "shell32.dll", "shlwapi.dll",
    "authui.dll", "twinui.dll", "stobject.dll", "pnidui.dll", "batmeter.dll",
    "sndvolsso.dll", "timedate.cpl", "uxtheme.dll", "themeui.dll",
    "themecpl.dll", "dwm.exe", "dwmcore.dll", "dwmapi.dll", "udwm.dll",
    "dui70.dll", "duser.dll", "comdlg32.dll", "user32.dll", "gdi32.dll",
    "win32k.sys", "kernel32.dll", "ntdll.dll",
)


def file_section(name, rows):
    out = ["## %s" % name, "",
           "| Windows | Package version | Size (bytes) | Package | URL | SHA-256 |",
           "|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| %s | %s | %d | %s | %s | `%s`%s |" % (
            r["windows"], r["package_version"], r["size"], r["package"], r["url"],
            r["sha256"], " (conflict)" if r["hash_conflict"] else ""))
    missing = [label for os_id, (label, _path) in msdl.ARCHIVES.items()
               if os_id not in {r["os"] for r in rows}]
    if missing:
        out += ["", "Not archived for: %s." % ", ".join(missing)]
    if any(r["hash_conflict"] for r in rows):
        out += ["", "**Conflict:** the same URL is listed with more than one "
                "SHA-256, so at least one of them is wrong. A mismatch here does "
                "not prove a bad download."]
    return "\n".join(out) + "\n"


def page(title, body):
    return ("# %s\n\nx64 only. Links to Microsoft's public symbol server; no binary "
            "is stored here. How to read this page: [guide](../README.md).\n\n%s"
            % (title, body))


def common_table(by_name, page_of):
    out = ["| File | %s | All versions and hashes |"
           % " | ".join(label for label, _path in msdl.ARCHIVES.values()),
           "|---|---|---|---|---|"]
    for name in COMMON:
        cells = []
        for os_id in msdl.ARCHIVES:
            rows = [r for r in by_name[name] if r["os"] == os_id]
            cells.append("[%s](%s)" % (rows[0]["package_version"], rows[0]["url"])
                         if rows else "not archived")
        out.append("| `%s` | %s | [%s](by_name/%s) |"
                   % (name, " | ".join(cells), page_of[name], page_of[name]))
    return "\n".join(out)


def build(rows):
    """{relative path: content} for every generated page, plus the README table."""
    by_name = {}
    for row in rows:
        by_name.setdefault(row["name"], []).append(row)
    prefixes = {}
    for name in sorted(by_name):
        if not re.match(r"^[a-z0-9_]{2}", name):
            raise SystemExit("cannot derive a page name from %r" % name)
        prefixes.setdefault(name[:2], []).append(name)

    files, page_of = {}, {}
    for prefix, names in prefixes.items():
        parts, size = [[]], 0
        for name in names:
            section = file_section(name, by_name[name])
            if parts[-1] and size + len(section) > MAX_PAGE_BYTES - 1000:
                parts.append([])
                size = 0
            parts[-1].append((name, section))
            size += len(section) + 1
        title = "Files starting with `%s`" % prefix
        if len(parts) == 1:
            files["%s/%s.md" % (PAGES, prefix)] = page(
                title, "\n".join(s for _n, s in parts[0]))
            page_of.update((n, prefix + ".md") for n in names)
            continue
        index = ["This page is split. Find the file name, then open its part."]
        for number, part in enumerate(parts, 1):
            target = "%s-%d.md" % (prefix, number)
            page_of.update((n, target) for n, _s in part)
            files["%s/%s" % (PAGES, target)] = page(
                "%s, part %d of %d" % (title, number, len(parts)),
                "\n".join(s for _n, s in part))
            index.append("## [%s](%s)\n\n%s" % (
                target, target, ", ".join("`%s`" % n for n, _s in part)))
        files["%s/%s.md" % (PAGES, prefix)] = page(title, "\n\n".join(index) + "\n")
    return files, common_table(by_name, page_of)


def read(relative):
    try:
        with open(os.path.join(ROOT, relative), encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return None


def outdated(files, table):
    """({path: wanted content}, [stale paths]) compared with the working tree."""
    head, rest = read(README).split(START)
    files = dict(files)
    files[README] = "%s%s\n%s\n%s%s" % (head, START, table, END, rest.split(END)[1])
    changed = {p: text for p, text in files.items() if read(p) != text}
    directory = os.path.join(ROOT, PAGES)
    existing = os.listdir(directory) if os.path.isdir(directory) else []
    stale = [p for p in ("%s/%s" % (PAGES, n) for n in existing) if p not in files]
    return changed, stale


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true",
                    help="write nothing; exit 1 when a page is out of date")
    args = ap.parse_args(argv)

    changed, stale = outdated(*build(msdl.load()))
    if args.check:
        for path in sorted(changed) + sorted(stale):
            print("out of date: %s" % path)
        return 1 if changed or stale else 0
    os.makedirs(os.path.join(ROOT, PAGES), exist_ok=True)
    for path, text in changed.items():
        with open(os.path.join(ROOT, path), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
    for path in stale:
        os.remove(os.path.join(ROOT, path))
    print("%d page(s) written, %d removed" % (len(changed), len(stale)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
