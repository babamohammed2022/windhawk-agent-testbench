"""The skill packaging must stay honest and self-consistent.

A skill is only useful to an agent if its front matter parses, the commands it
tells the agent to run actually exist, and it never promises more than the
tooling can prove. These checks are structural; they do not claim a model
following the skill would review a mod correctly.
"""
import json
import re
from pathlib import Path

from awt import reviewprompt

REPO = Path(__file__).resolve().parents[2]
SKILLS = sorted((REPO / "skills").glob("*/SKILL.md"))


def test_a_skill_exists_and_has_front_matter():
    assert SKILLS, "no skills/*/SKILL.md found"
    for path in SKILLS:
        text = path.read_text(encoding="utf-8")
        match = re.match(r"^---\n(.*?)\n---\n", text, re.S)
        assert match, path
        fields = dict(re.findall(r"^([a-z_]+):\s*(.+)$", match.group(1), re.M))
        assert fields["name"] == path.parent.name, path
        assert fields["license"]
        description = fields["description"]
        assert 80 <= len(description) <= 1024, (path, len(description))
        assert "Windhawk" in description


def test_skill_commands_exist_and_are_runnable_offline():
    tool = REPO / "awt/reviewprompt.py"
    assert tool.is_file()
    for path in SKILLS:
        text = path.read_text(encoding="utf-8")
        assert "python3 -m awt.reviewprompt" in text, path
        assert "--schema" in text, path
        for ref in re.findall(r"`((?:docs|awt|tests|skills)/[^`]+)`", text):
            assert (REPO / ref).exists(), (path, ref)


def test_skill_keeps_the_no_over_claiming_rules():
    for path in SKILLS:
        raw = path.read_text(encoding="utf-8").lower()
        text = " ".join(raw.split())
        assert "candidate" in text
        assert "clean bill of health" in text
        assert "never" in text
        # a skill must not promise runtime proof
        for forbidden in ("guarantees the mod works", "proves the mod works"):
            assert forbidden not in text


def test_schema_matches_what_the_tool_emits():
    schema = reviewprompt.REPORT_SCHEMA
    assert schema["schema"] == 1
    assert set(schema["finding"]) <= {"id", "category", "severity",
                                      "confidence", "title", "lines",
                                      "occurrences", "why", "fix", "sample"}
    assert schema["invariants"]


def test_json_report_fields_match_the_schema_contract():
    fixture = REPO / "tests/fixtures/review-vibecoded.wh.cpp"
    source = fixture.read_text(encoding="utf-8")
    _prompt, findings, described = reviewprompt.build_prompt(source, str(fixture))
    data = reviewprompt.report("/tmp/packet.md", described, findings)
    for key in ("schema", "mod", "findings", "evidence", "limits", "prompt_path"):
        assert key in data
    assert data["mod"]["id"] == "vibecoded-demo"
    for finding in data["findings"]:
        assert set(reviewprompt.REPORT_SCHEMA["finding"]) <= set(finding)
        assert finding["severity"] in {s[0] for s in reviewprompt.SEVERITIES}
        assert finding["confidence"] in {"observed", "documented", "inferred"}
    json.dumps(data)  # serialisable
    assert "candidate" in data["limits"]


def test_skill_names_the_crash_hang_and_lab_shapes_it_can_use():
    text = " ".join(
        (REPO / "skills/windhawk-mod-review/SKILL.md")
        .read_text(encoding="utf-8").split())
    # the two categories about killing the host have to be reachable from the skill
    assert "explorer.exe" in text
    assert "awt.labprep" in text or "awt/labprep.py" in text
    assert "40 rules" in text
    assert "13 categories" in text


def test_schema_lists_every_rule_category():
    text = reviewprompt.REPORT_SCHEMA["finding"]["category"]
    for category, _title, _lens in reviewprompt.CATEGORIES:
        assert category in text, category
