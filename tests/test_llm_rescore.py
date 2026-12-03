"""Q4 (option b): end_date gold rows re-checked blind to the extractions. The first scoring
is kept as a recorded measurement and reported alongside the corrected score."""

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUMMARY = json.loads((ROOT / "outputs/summary.json").read_text())
VALIDATION = (ROOT / "docs/llm_validation.md").read_text(encoding="utf-8")
README = (ROOT / "README.md").read_text(encoding="utf-8")


def test_scoring_history_is_recorded_and_published():
    rows = list(csv.DictReader((ROOT / "data/llm/scoring_history.csv").open()))
    first = rows[0]
    assert (int(first["k"]), int(first["n"])) == (34, 51)
    assert first["gold_commit"] == "46bc767"
    n = SUMMARY["numbers"]
    assert (n["llm_first_k"], n["llm_first_n"]) == (34, 51)
    assert n["llm_k_correct"] != n["llm_first_k"]


def test_documents_explain_the_first_scoring_once():
    assert "34 of 51" in VALIDATION and "blind" in VALIDATION


def test_stale_end_date_caveat_removed():
    assert "while the prompt asks for the programme end" not in README
    assert "excl_end_date" not in README


def test_readme_authors():
    assert "Neel SABHARWAL, Pollux GRONIER, Saty VIARD LAROQUE, Eliott BEGHIN" in README
    assert "NAME 1" not in README


def test_published_score_recomputes_from_committed_gold_and_cache():
    import pandas as pd

    from src import llm_extract

    cache = llm_extract.load_extractions(ROOT / "data/llm/extractions.json")
    gold = pd.read_csv(ROOT / "data/llm/gold.csv", dtype=str)
    acc = llm_extract.score(cache["records"], gold)
    n = SUMMARY["numbers"]
    assert (acc.k, acc.n) == (n["llm_k_correct"], n["llm_n_scored"])
    assert abs(100 * acc.ci95[0] - n["llm_ci_low_pct"]) < 1e-3
    assert abs(100 * acc.ci95[1] - n["llm_ci_high_pct"]) < 1e-3


def test_disputed_label_sensitivity_is_published_and_disclosed():
    import pandas as pd

    from src import llm_extract

    cache = llm_extract.load_extractions(ROOT / "data/llm/extractions.json")
    gold = pd.read_csv(ROOT / "data/llm/gold.csv", dtype=str)
    disputed = pd.read_csv(ROOT / "data/llm/disputed_labels.csv", dtype=str)
    for row in disputed.itertuples():
        mask = (gold.doc_id == row.doc_id) & (gold.field == row.field)
        assert mask.sum() == 1
        gold.loc[mask, "value"] = row.alternative_value
    acc = llm_extract.score(cache["records"], gold)
    n = SUMMARY["numbers"]
    assert (n["llm_k_if_disputed_changed"], n["llm_n_disputed"]) == (acc.k, len(disputed))
    assert abs(100 * acc.ci95[0] - n["llm_ci_low_if_disputed_changed_pct"]) < 1e-3
    for text in (VALIDATION, README):
        assert "disputed" in text


def test_no_disputed_labels_means_no_sensitivity(tmp_path, monkeypatch):
    import shutil

    import requests

    import main
    from src import llm_extract, report

    def boom(*a, **k):
        raise AssertionError("offline")

    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setattr(requests, "post", boom)
    for name in ("gold.csv", "extractions.json"):
        shutil.copy(ROOT / "data/llm" / name, tmp_path / name)
    monkeypatch.setattr(llm_extract, "DEFAULT_CACHE_PATH", tmp_path / "extractions.json")
    out = main.main(["--quick", "--seed", "42"])
    summary = json.loads((out / "summary.json").read_text())
    n = summary["numbers"]
    assert n["llm_n_disputed"] == 0
    assert n["llm_k_if_disputed_changed"] is None
    assert "disputed" not in report.findings_markdown(summary)
    assert "disputed" not in (out / "llm_validation.md").read_text(encoding="utf-8")
    assert n["llm_has_disputed"] == 0
    assert summary["llm"]["disputed"] == {"n": 0, "k": None, "ci95": None}
