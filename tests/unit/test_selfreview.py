"""The self-review protocol: separation, blindness and checkable output.

The claim these tests pin is narrow and honest: the protocol produces files that
*remove* the author's context and that force one question at a time. They do not
claim a model following it finds defects, and they do not claim the separation
is sufficient on its own.
"""
import json
import tempfile
from pathlib import Path

from awt import reviewprompt

REPO = Path(__file__).resolve().parents[2]
FIXTURE = REPO / "tests/fixtures/review-vibecoded.wh.cpp"


def _source():
    return FIXTURE.read_text(encoding="utf-8")


def test_every_lens_has_a_question_and_no_tuple_leak():
    assert set(reviewprompt.LENSES) == {c[0] for c in reviewprompt.CATEGORIES}
    for key, text in reviewprompt.LENSES.items():
        assert isinstance(text, str), key
        assert len(text) > 80, key
        assert "(" not in text[:2], key  # the tuple-leak regression


def test_lens_prompt_removes_author_context():
    prompt = reviewprompt.lens_prompt(_source(), "lifetime", str(FIXTURE))
    assert "You are **not** the author" in prompt
    assert "no memory of what was meant" in prompt
    assert "nothing found under this lens" in prompt
    assert "cannot decide from source" in prompt
    assert "## Lens: Lifetime and unload safety" in prompt
    # the source is present, so the lens can be answered from it alone
    assert "Wh_ModInit" in prompt
    # but not the scan: its findings would bias the lens towards known shapes
    assert "init.shell_work" not in prompt
    assert "Heuristic risk patterns" not in prompt


def test_lens_rejects_unknown_names():
    try:
        reviewprompt.lens_prompt(_source(), "not-a-lens")
    except KeyError as exc:
        assert "unknown lens" in str(exc)
    else:
        raise AssertionError("unknown lens accepted")


def test_verification_excerpt_is_limited_to_cited_regions():
    findings = reviewprompt.scan(_source())
    text = reviewprompt.verification_prompt(_source(), findings)
    assert text
    # the adversarial framing and the answer shape are explicit
    assert "verdict: confirmed | rejected | cannot decide from source" in text
    assert "rewarded for `rejected`" in text
    assert "comments in the excerpt are the author's claims" in text.lower()
    # line numbers are preserved in the excerpt
    assert "    92      CoInitializeEx" in text
    # regions that nothing cites are elided with a gap marker
    assert "// ..." in text
    # a function far from every finding must not be included in full
    assert "LRESULT CALLBACK WndProc" not in text


def test_verification_handles_no_findings():
    clean = "// ==WindhawkMod==\n// @id clean\n// ==/WindhawkMod==\nBOOL Wh_ModInit() { return TRUE; }\n"
    assert reviewprompt.verification_prompt(clean, reviewprompt.scan(clean)) is None


def test_protocol_writes_separate_files_in_order():
    with tempfile.TemporaryDirectory() as td:
        written, findings, plan = reviewprompt.self_review_protocol(
            str(FIXTURE), _source(), td)
        names = sorted(Path(td).iterdir())
        assert len(names) == len(reviewprompt.LENSES) + 3  # packet + verify + README
        readme = (Path(td) / "README.txt").read_text(encoding="utf-8")
        assert "SEPARATE model call" in readme
        assert "must not see the scan" in readme
        assert "00-packet.md" in readme and "99-verification.md" in readme
        packet = (Path(td) / "00-packet.md").read_text(encoding="utf-8")
        assert "### Submission review" in packet
        assert findings
        assert [kind for kind, _ in plan][:2] == ["packet", "lens"]


def test_cli_self_review_and_lens_and_verify():
    with tempfile.TemporaryDirectory() as td:
        assert reviewprompt.main([str(FIXTURE), "--self-review", td,
                                  "--json", str(Path(td) / "scan.json"),
                                  "--quiet"]) == 0
        data = json.loads((Path(td) / "scan.json").read_text(encoding="utf-8"))
        assert data["findings"] and "candidate" in data["limits"]
        out = Path(td) / "lens.md"
        assert reviewprompt.main([str(FIXTURE), "--lens", "ui", "--out", str(out),
                                  "--quiet"]) == 0
        assert "## Lens: UI, DPI and localisation" in out.read_text(encoding="utf-8")
        ver = Path(td) / "verification.md"
        assert reviewprompt.main([str(FIXTURE), "--verify", "--out", str(ver),
                                  "--quiet"]) == 0
        assert "Verification pass" in ver.read_text(encoding="utf-8")


def test_cli_refuses_unknown_lens():
    with tempfile.TemporaryDirectory() as td:
        try:
            reviewprompt.main([str(FIXTURE), "--lens", "nope", "--quiet"])
        except SystemExit as exc:  # argparse error path
            assert exc.code == 2
        else:
            raise AssertionError("unknown lens accepted by the CLI")
