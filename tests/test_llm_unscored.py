"""M7 review: the offline pipeline must still run, and the README findings and LLM validation
report must still render, when there is no extraction cache or no verified gold row."""

import json
import shutil
from pathlib import Path

import pandas as pd
import pytest
import requests

import main
from src import llm_extract, report

ROOT = Path(__file__).resolve().parents[1]
LLM_DIR = ROOT / "data/llm"


def _offline(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("main.py must run offline")

    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setattr(requests, "post", boom)


@pytest.mark.parametrize("case", ["no_cache", "zero_verified"])
def test_quick_run_without_score_renders_everything(case, tmp_path, monkeypatch):
    _offline(monkeypatch)
    gold = pd.read_csv(LLM_DIR / "gold.csv", dtype=str, keep_default_na=False)
    if case == "zero_verified":
        gold["verified"] = "no"
        shutil.copy(LLM_DIR / "extractions.json", tmp_path / "extractions.json")
    gold.to_csv(tmp_path / "gold.csv", index=False)
    monkeypatch.setattr(llm_extract, "DEFAULT_CACHE_PATH", tmp_path / "extractions.json")
    out = main.main(["--quick", "--seed", "42"])
    summary = json.loads((out / "summary.json").read_text())
    numbers = summary["numbers"]
    assert numbers["llm_accuracy_pct"] is None
    assert summary["llm"]["disputed"]["k"] is None and summary["llm"]["disputed"]["ci95"] is None
    # No prior-only interval may be shown as a result.
    assert numbers["llm_ci_low_pct"] is None and numbers["llm_ci_high_pct"] is None
    assert "llm_accuracy_pct" in numbers
    assert report.fmt("llm_accuracy_pct", numbers["llm_accuracy_pct"]) == "not scored"
    assert "accuracy is not scored" in report.findings_markdown(summary)
    assert (out / "llm_validation.md").is_file()


def test_llm_provenance_and_cost_field_published():
    committed = json.loads((ROOT / "outputs/summary.json").read_text())
    llm = committed["llm"]
    assert llm["serving_models"] == {"qwen2.5:7b": llm["n_records"]}
    n = committed["numbers"]
    for key in [
        "llm_n_records",
        "llm_n_rejected",
        "llm_cost_k",
        "llm_cost_n",
        "llm_k_excl_end_date",
        "llm_n_excl_end_date",
        "llm_accuracy_excl_end_date_pct",
    ]:
        assert key in n, key
    by_field = llm["by_field"]
    assert n["llm_cost_k"] == by_field["cost_value"]["k"]
    assert n["llm_n_excl_end_date"] == llm["accuracy"]["n"] - by_field["end_date"]["n"]
    text = report.findings_markdown(committed)
    assert "qwen2.5:7b" in text


def test_findings_name_mixed_models():
    committed = json.loads((ROOT / "outputs/summary.json").read_text())
    mixed = json.loads(json.dumps(committed))
    mixed["llm"]["serving_models"] = {"qwen2.5:7b": 10, "llama3.1:8b": 5}
    text = report.findings_markdown(mixed)
    assert "qwen2.5:7b" in text and "llama3.1:8b" in text
