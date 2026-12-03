"""AC6.3 (critical): the README findings match summary.json (docs/methodology.md D16).

The committed README findings block must equal what the formatter produces from the
committed full-run outputs/summary.json, using the shared display precision.
"""

import json
from pathlib import Path

from src import report

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
COMMITTED = json.loads((ROOT / "outputs/summary.json").read_text())


def test_committed_readme_findings_match_committed_summary():
    text = README.read_text(encoding="utf-8")
    start, end = "<!-- findings:start -->", "<!-- findings:end -->"
    assert start in text and end in text
    block = text.split(start)[1].split(end)[0]
    assert block.strip() == report.findings_markdown(COMMITTED).strip()


def test_committed_summary_is_a_full_run():
    assert COMMITTED["run"]["n_sims"] == 10_000
    assert COMMITTED["run"]["seed"] == 42


def test_fmt_rounding_rules():
    assert report.fmt("x_pct", 44.38) == "44"
    assert report.fmt("x_gw", 407.801) == "407.8"
    assert report.fmt("x_units", 424) == "424"


def test_findings_report_llm_accuracy_with_interval_when_scored():
    numbers = dict(COMMITTED["numbers"])
    text = report.findings_markdown(COMMITTED)
    if "llm_accuracy_pct" in numbers:
        assert "LLM" in text and "credible interval" in text
        assert report.fmt("llm_ci_low_pct", numbers["llm_ci_low_pct"]) in text
    else:
        assert "LLM" not in text
