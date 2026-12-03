"""Review provenance: documents describe the AI-assisted drafting and the team's manual review,
and no longer carry the superseded pending-review wording."""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DOCS = [
    "README.md",
    "docs/methodology.md",
    "docs/llm_validation.md",
    "docs/research.md",
    "data/llm/gold.csv",
    "data/llm/disputed_labels.csv",
    "data/raw/assumptions_sources.csv",
    "main.py",
    "src/report.py",
]
STALE = [
    "not by people",
    "not by a human team",
    "independent Claude review, not",
    "Team to confirm",
    "flagged in QUESTIONS",
    "Pending blind re-check",
    "the planner should confirm",
]


def test_no_superseded_review_wording():
    for name in DOCS:
        text = (ROOT / name).read_text(encoding="utf-8")
        for phrase in STALE:
            assert phrase not in text, (name, phrase)


def test_published_documents_describe_both_review_steps():
    for name in ("README.md", "docs/llm_validation.md", "docs/methodology.md"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "AI assistance" in text, name
        assert "project team" in text, name


def test_gold_keeps_ai_history_and_records_team_confirmation():
    gold = pd.read_csv(ROOT / "data/llm/gold.csv", dtype=str, keep_default_na=False)
    assert gold["checked_by"].str.startswith("claude-review").all()
    assert gold["team_review"].str.startswith("confirmed by the project team").all()
