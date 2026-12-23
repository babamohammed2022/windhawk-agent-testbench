"""The msdl link index must agree with the archives and be easy to look up.

Offline: these tests prove the pages and the lookup match the committed CSVs, not
that Microsoft's server still answers for any link.
"""
import contextlib
import importlib.util
import io
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from awt import msdl
from tests.unit.fixtures import build_pe

REPO = Path(__file__).resolve().parents[2]
ROWS = msdl.load()

_spec = importlib.util.spec_from_file_location(
    "build_msdl_index", REPO / "tools" / "build_msdl_index.py")
builder = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(builder)


def _run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = msdl.main(list(argv))
    return code, out.getvalue(), err.getvalue()


def test_every_archived_url_has_the_symbol_server_shape():
    shape = re.compile(r"https://msdl\.microsoft\.com/download/symbols/"
                       r"([^/]+)/[0-9A-F]{8}[0-9a-f]+/\1$")
    for row in ROWS:
        match = shape.match(row["url"])
        assert match and match.group(1) == row["name"], row
        assert re.match(r"^[0-9a-f]{64}$", row["sha256"]), row


def test_generated_pages_are_up_to_date():
    changed, stale = builder.outdated(*builder.build(ROWS))
    assert not changed and not stale, (
        "run python3 tools/build_msdl_index.py", sorted(changed)[:5], stale[:5])


def test_following_the_guide_reaches_every_entry():
    pages = {}
    for row in ROWS:
        prefix = row["name"][:2]
        if prefix not in pages:
            folder = REPO / "msdl-links" / "by_name"
            text = (folder / (prefix + ".md")).read_text(encoding="utf-8")
            for part in re.findall(r"^## \[(\S+)\]", text, re.M):
                text += (folder / part).read_text(encoding="utf-8")
            pages[prefix] = text
        assert "## %s\n" % row["name"] in pages[prefix], row
        assert row["url"] in pages[prefix] and row["sha256"] in pages[prefix], row


def test_pages_stay_small_enough_for_fetch_tools():
    for path in (REPO / "msdl-links").rglob("*.md"):
        # not st_size: a Windows checkout may add a CR to every line
        assert len(path.read_text(encoding="utf-8").encode("utf-8")) < 40000, path


def test_figures_and_links_in_the_guide_are_true():
    text = (REPO / "msdl-links/README.md").read_text(encoding="utf-8")
    assert "{:,} file names".format(len({r["name"] for r in ROWS})) in text
    assert "{:,} entries".format(len(ROWS)) in text
    versions = {}
    for row in ROWS:
        versions.setdefault(row["sha256"], set()).add(row["package_version"])
    assert "In %d cases" % sum(len(v) > 1 for v in versions.values()) in text
    conflicts = {r["name"] for r in ROWS if r["hash_conflict"]}
    assert len(conflicts) == 4 and all("`%s`" % n in text for n in conflicts), conflicts
    for target in re.findall(r"\]\((?!https?:)([^)#]+)\)", text):
        assert (REPO / "msdl-links" / target).exists(), target


def test_lookup_is_forgiving_about_the_name():
    exact = msdl.find(ROWS, "explorerframe.dll", "win7")
    assert len(exact) == 3 and {r["os"] for r in exact} == {"win7"}
    for query in ("ExplorerFrame.dll", "explorerframe", "C:\\Windows\\System32\\ExplorerFrame.dll"):
        assert msdl.find(ROWS, query, "win7") == exact, query
    assert {"themeui.dll", "themecpl.dll"} <= {r["name"] for r in msdl.find(ROWS, "theme*")}


def test_cli_json_and_exit_codes():
    code, out, _err = _run("uxtheme.dll", "--json")
    assert code == 0
    assert [r["os"] for r in json.loads(out)["results"]] == ["win7", "win8", "win81"]

    code, _out, err = _run("explorer.exe", "--os", "win81")
    assert code == 3
    assert "may still exist in Windows" in err and "win7, win8" in err, err

    code, out, _err = _run("uxteme.dll", "--json")
    assert code == 3 and "uxtheme.dll" in json.loads(out)["not_found"][0]["similar"]


def test_pdb_recipe_in_the_guide_runs():
    text = (REPO / "msdl-links/README.md").read_text(encoding="utf-8")
    code = re.search(r"<<'PY'\n(.*?)\nPY\n", text, re.S).group(1)
    with tempfile.TemporaryDirectory() as tmp:
        sample = os.path.join(tmp, "sample.dll")
        with open(sample, "wb") as f:
            f.write(build_pe(pdb_name="sample.pdb", age=1))
        done = subprocess.run([sys.executable, "-", sample], input=code, text=True,
                              capture_output=True, cwd=str(REPO), timeout=60)
    assert re.match(r"^https://msdl\.microsoft\.com/download/symbols/sample\.pdb/"
                    r"[0-9A-F]{32}1/sample\.pdb$", done.stdout.strip()), done
