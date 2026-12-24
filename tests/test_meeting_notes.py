import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from meeting_notes import parse_notes, render

SAMPLE = Path(__file__).parent.parent / "examples" / "sample_notes.md"


def test_sample_end_to_end():
    parsed = parse_notes(SAMPLE.read_text(encoding="utf-8"))
    assert parsed["title"] == "Weekly product sync (sample, fictional)"
    assert len(parsed["decisions"]) == 1
    assert len(parsed["actions"]) == 3
    assert parsed["actions"][0]["owner"] == "Priya"
    assert parsed["actions"][0]["due"] == "2026-12-12"
    assert parsed["actions"][1]["owner"] == "sam"
    assert parsed["actions"][2]["owner"] is None
    assert len(parsed["questions"]) == 1
    assert parsed["notes"] == ["Revenue was flat this week"]
    out = render(parsed)
    assert "- [ ]" in out and "## Decisions" in out


def test_nothing_dropped():
    parsed = parse_notes("random line\nanother one\n")
    assert parsed["notes"] == ["random line", "another one"]


if __name__ == "__main__":
    test_sample_end_to_end()
    test_nothing_dropped()
    print("all tests passed")


def test_v2_features():
    from meeting_notes import action_priority, health_score, risk_flags
    parsed = parse_notes(SAMPLE.read_text(encoding="utf-8"))
    assert 0 <= health_score(parsed) <= 100
    assert any("No owner" in f for f in risk_flags(parsed))
    assert action_priority({"task": "urgent fix", "owner": "sam", "due": None}) == "High"
    out = render(parsed)
    assert "Meeting health score" in out
    assert "Follow-up email draft" in out
    assert "Risk flags" in out
