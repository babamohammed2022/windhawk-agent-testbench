"""The mechanical answer checker.

The point of these tests is the failure the experiment exposed: an agent
reviewing its own file cites lines from memory of an older revision. The checker
does not judge the finding; it only asks whether the quoted snippet exists and
whether the cited line really points at it.
"""
import json
import tempfile
from pathlib import Path

from awt import reviewprompt

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/review-vibecoded.wh.cpp"


def _source():
    return FIXTURE.read_text(encoding="utf-8")


def _check(answers):
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False,
                                     encoding="utf-8") as handle:
        handle.write(answers)
        path = handle.name
    try:
        return reviewprompt.check_answers(_source(), path)
    finally:
        Path(path).unlink()


def test_correct_citation_passes():
    source = _source()
    line = next(i for i, text in enumerate(source.splitlines(), 1)
                if "std::thread(Worker).detach();" in text)
    result, text = _check("- detached thread at line %d: `std::thread(Worker).detach();`\n"
                          % line)
    assert result["issues"] == [], result["issues"]
    assert result["snippets"] == 1
    assert result["citations"] == 1
    assert "Every quoted snippet was found" in text


def test_wrong_line_number_is_reported():
    result, text = _check("- at line 999: `std::thread(Worker).detach();`\n")
    assert result["issues"]
    assert "cited line 999" in result["issues"][0]


def test_invented_snippet_is_reported():
    result, _text = _check("- `WaitForSingleObject(g_worker, INFINITE);` at line 91\n")
    assert any("not found in source" in issue for issue in result["issues"])


def test_prose_is_not_treated_as_a_snippet():
    result, _text = _check(
        "- The lens found `nothing found under this lens` and `cannot decide "
        "from source` while reading the file.\n")
    assert result["snippets"] == 0
    assert result["issues"] == []


def test_cli_exit_codes():
    with tempfile.TemporaryDirectory() as td:
        good = Path(td) / "good.md"
        source = _source()
        line = next(i for i, text in enumerate(source.splitlines(), 1)
                    if "SetTimer(nullptr, TIMER_ID" in text)
        good.write_text("- line %d `SetTimer(nullptr, TIMER_ID, 1000, nullptr);`\n"
                        % line, encoding="utf-8")
        assert reviewprompt.main([str(FIXTURE), "--check-answers", str(good),
                                  "--quiet"]) == 0
        bad = Path(td) / "bad.md"
        bad.write_text("- line 3 `std::thread(Worker).detach();`\n", encoding="utf-8")
        assert reviewprompt.main([str(FIXTURE), "--check-answers", str(bad),
                                  "--quiet"]) == 1
        payload = Path(td) / "check.json"
        reviewprompt.main([str(FIXTURE), "--check-answers", str(bad), "--quiet",
                          "--json", str(payload)])
        data = json.loads(payload.read_text(encoding="utf-8"))
        assert set(data) == {"snippets", "citations", "issues"}


def test_protocol_readme_documents_the_check():
    with tempfile.TemporaryDirectory() as td:
        reviewprompt.self_review_protocol(str(FIXTURE), _source(), td)
        readme = (Path(td) / "README.txt").read_text(encoding="utf-8")
        assert "--check-answers" in readme
        assert "written from memory" in readme
