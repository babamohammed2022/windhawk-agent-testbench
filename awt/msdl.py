"""Look up Microsoft Symbol Server links for Windows 7 SP1, 8.0 and 8.1 (x64).

    python3 -m awt.msdl uxtheme.dll                 # every archived Windows version
    python3 -m awt.msdl explorerframe --os win7     # extension optional
    python3 -m awt.msdl 'theme*' --json             # wildcards, machine-readable

Reads the metadata CSVs committed in `win7-msdl-links/`, `win8-msdl-links/` and
`win81-msdl-links/`. It never touches the network and downloads nothing.

Exit codes:
    0  at least one link found
    2  usage error
    3  no such file in the archives - which does NOT mean that the file does not
       exist in that Windows version: the archives only cover files shipped in
       the update packages listed in their READMEs
"""
import argparse
import csv
import difflib
import fnmatch
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# id -> (label, archive path relative to the repository root)
ARCHIVES = {
    "win7": ("Windows 7 SP1", "win7-msdl-links/win7_x64_msdl.csv"),
    "win8": ("Windows 8.0", "win8-msdl-links/win8_x64_msdl.csv"),
    "win81": ("Windows 8.1", "win81-msdl-links/win81_x64_msdl.csv"),
}


def load(root=ROOT):
    """All archive rows, in archive order (highest package version first)."""
    rows = []
    for os_id, (label, relative) in ARCHIVES.items():
        path = os.path.join(root, *relative.split("/"))
        with open(path, encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                rows.append({
                    "name": row["name"].lower(),
                    "os": os_id,
                    "windows": label,
                    "package_version": row["version"],
                    "size": int(row["size"]),
                    "sha256": row["sha256"],
                    "url": row["url"],
                    "package": row["source"],
                })
    hashes = {}
    for row in rows:
        hashes.setdefault(row["url"], set()).add(row["sha256"])
    for row in rows:
        # One URL serves one file: with two hashes on record, one must be wrong.
        row["hash_conflict"] = len(hashes[row["url"]]) > 1
    return rows


def find(rows, query, os_id=None):
    """Rows matching a file name, a name without extension, or a wildcard."""
    query = query.strip().replace("\\", "/").split("/")[-1].lower()
    if any(c in query for c in "*?["):
        hits = [r for r in rows if fnmatch.fnmatchcase(r["name"], query)]
    else:
        hits = [r for r in rows if r["name"] == query] or \
               [r for r in rows if r["name"].rsplit(".", 1)[0] == query]
    return [r for r in hits if os_id in (None, r["os"])]


def suggest(rows, query, limit=5):
    return difflib.get_close_matches(
        query.lower(), sorted({r["name"] for r in rows}), n=limit, cutoff=0.7)


def main(argv=None):
    ap = argparse.ArgumentParser(
        prog="python3 -m awt.msdl",
        description="Find msdl.microsoft.com links for Windows 7/8/8.1 x64 "
                    "system files (offline; downloads nothing).")
    ap.add_argument("name", nargs="+",
                    help="file name, name without extension, or quoted wildcard")
    ap.add_argument("--os", choices=sorted(ARCHIVES), help="only this Windows version")
    ap.add_argument("--json", action="store_true", help="print a JSON document")
    args = ap.parse_args(argv)

    rows = load()
    results, not_found = [], []
    for query in args.name:
        hits = find(rows, query, args.os)
        results += [r for r in hits if r not in results]
        if not hits:
            other = sorted({r["os"] for r in find(rows, query)})
            not_found.append({"query": query, "available_for": other,
                              "similar": [] if other else suggest(rows, query)})

    if args.json:
        print(json.dumps({"results": results, "not_found": not_found}, indent=2))
        return 0 if results else 3

    for row in results:
        print("%s | %s | package version %s | %d bytes | %s"
              % (row["name"], row["windows"], row["package_version"],
                 row["size"], row["package"]))
        print("  url    %s" % row["url"])
        print("  sha256 %s%s" % (row["sha256"], "  [CONFLICT: this URL is listed "
                                 "with more than one hash]" if row["hash_conflict"] else ""))
    for miss in not_found:
        line = "%s: not in the archives%s (it may still exist in Windows)" % (
            miss["query"], " for %s" % args.os if args.os else "")
        if miss["available_for"]:
            line += "; archived for: " + ", ".join(miss["available_for"])
        elif miss["similar"]:
            line += "; similar names: " + ", ".join(miss["similar"])
        print(line, file=sys.stderr)
    return 0 if results else 3


if __name__ == "__main__":
    sys.exit(main())
