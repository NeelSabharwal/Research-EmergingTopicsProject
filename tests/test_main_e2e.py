"""AC6.1 (critical), AC6.2: offline end-to-end run, expected outputs, reproducibility."""

import json
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def run_quick(tmp_path_factory):
    import requests

    import main

    def boom(*a, **k):
        raise AssertionError("main.py must run offline")

    mp = pytest.MonkeyPatch()
    mp.setattr(requests, "get", boom)
    mp.setattr(requests, "post", boom)
    mp.setattr(requests.Session, "get", boom)
    mp.setattr(requests.Session, "post", boom)
    t0 = time.perf_counter()
    out = main.main(["--quick", "--seed", "42"])
    elapsed = time.perf_counter() - t0
    assert out == ROOT / "outputs/quick"
    summary = json.loads((out / "summary.json").read_text())
    yield main, summary, elapsed
    mp.undo()


def test_ac6_1_quick_run_under_60s(run_quick):
    _, _, elapsed = run_quick
    assert elapsed < 60


def test_ac6_1_expected_files_written(run_quick):
    main, _, _ = run_quick
    out = ROOT / "outputs/quick"
    for rel in main.EXPECTED_OUTPUTS:
        assert (out / rel).exists(), rel
    assert any(rel.startswith("figures/") for rel in main.EXPECTED_OUTPUTS)
    assert any(rel.startswith("tables/") for rel in main.EXPECTED_OUTPUTS)
    assert "summary.json" in main.EXPECTED_OUTPUTS
    assert "llm_validation.md" in main.EXPECTED_OUTPUTS


def test_summary_records_seed_and_ranges(run_quick):
    _, s, _ = run_quick
    assert s["run"]["seed"] == 42
    assert s["run"]["n_sims"] == 500
    nums = s["numbers"]
    for key in [
        "fleet_operating_units",
        "fleet_operating_gw",
        "fleet_share_cap_40plus_pct",
        "edf_units",
        "edf_gw",
        "mc_cost_diff_p5",
        "mc_cost_diff_p50",
        "mc_cost_diff_p95",
        "mc_co2_diff_p50",
        "mc_prob_extension_cheaper_pct",
        "mc_prob_extension_lower_co2_pct",
        "cf_age_coef_per_decade_pp",
        "cf_cv_r2",
    ]:
        assert key in nums, key
    assert nums["mc_cost_diff_p5"] <= nums["mc_cost_diff_p50"] <= nums["mc_cost_diff_p95"]
    assert nums["fleet_operating_units"] == 424
    assert nums["edf_units"] == 57


def test_co2_reported_against_several_counterfactuals(run_quick):
    _, s, _ = run_quick
    cfs = {row["counterfactual"] for row in s["deterministic"]["edf_fleet"]}
    assert {"gas_ccgt", "renewables_storage", "grid_steps"} <= cfs


def test_llm_section_present(run_quick):
    _, s, _ = run_quick
    assert "llm" in s and "n_verified" in s["llm"]
    assert (ROOT / "outputs/quick/llm_validation.md").exists()


def test_ac6_2_analytical_figures_written(run_quick):
    main, _, _ = run_quick
    figures = [rel for rel in main.EXPECTED_OUTPUTS if rel.startswith("figures/")]
    for rel in figures:
        path = ROOT / "outputs/quick" / rel
        assert path.is_file() and path.stat().st_size > 0, rel


def test_presentation_files_no_longer_generated(run_quick):
    """The deck and report are submitted separately, so no slide or LaTeX output is written."""
    main, _, _ = run_quick
    out = ROOT / "outputs/quick"
    run_marker = (out / "summary.json").stat().st_mtime
    for rel in ["numbers.tex", "slides_rendered.md"]:
        assert rel not in main.EXPECTED_OUTPUTS
        path = out / rel
        assert not path.exists() or path.stat().st_mtime < run_marker, rel


def test_same_seed_reproduces_summary(run_quick):
    main, first, _ = run_quick
    out = main.main(["--quick", "--seed", "42"])
    second = json.loads((out / "summary.json").read_text())
    first = {k: v for k, v in first.items() if k != "generated"}
    second = {k: v for k, v in second.items() if k != "generated"}
    assert first == second


def test_quick_run_does_not_touch_committed_documents(run_quick):
    import subprocess

    changed = subprocess.run(
        ["git", "status", "--porcelain", "docs", "README.md", "outputs/summary.json"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    assert "README.md" not in changed
    assert "outputs/summary.json" not in changed


@pytest.mark.skipif(__import__("os").environ.get("FULL_RUN") != "1", reason="slow: set FULL_RUN=1")
def test_full_run_reproduces_committed_summary(tmp_path):
    import main

    committed = json.loads((ROOT / "outputs/summary.json").read_text())
    t0 = time.perf_counter()
    main.main(["--seed", "42"])
    assert time.perf_counter() - t0 < 120
    fresh = json.loads((ROOT / "outputs/summary.json").read_text())
    drop = lambda d: {k: v for k, v in d.items() if k != "generated"}  # noqa: E731
    assert drop(fresh) == drop(committed)


def test_three_strategy_numbers_published(run_quick):
    _, s, _ = run_quick
    for key in [
        "mc_cost_diff_ac_p50",
        "mc_prob_ext_cheaper_than_close_pct",
        "mc_prob_ext_lower_co2_than_close_pct",
        "mc_prob_a_cheapest_pct",
        "mc_prob_b_cheapest_pct",
        "mc_prob_c_cheapest_pct",
        "mc_prob_a_lowest_co2_pct",
        "wacc_high_pct",
        "det_edf_cost_A_wacc_high_eur_mwh",
        "det_edf_cost_C_wacc_high_eur_mwh",
        "gap_A_2040_mt",
    ]:
        assert key in s["numbers"], key


def test_llm_credible_interval_published(run_quick):
    _, s, _ = run_quick
    n = s["numbers"]
    for key in ["llm_n_scored", "llm_k_correct", "llm_ci_low_pct", "llm_ci_high_pct"]:
        assert key in n, key
    assert 0 <= n["llm_ci_low_pct"] <= n["llm_ci_high_pct"] <= 100
    if n["llm_n_scored"] > 0:
        assert n["llm_ci_low_pct"] <= n["llm_accuracy_pct"] <= n["llm_ci_high_pct"]


def test_llm_accuracy_by_field_sums_to_total(run_quick):
    out, s, _ = run_quick
    llm = s["llm"]
    by_field = llm["by_field"]
    assert sum(v["n"] for v in by_field.values()) == llm["accuracy"]["n"]
    assert sum(v["k"] for v in by_field.values()) == llm["accuracy"]["k"]
    assert llm["n_rejected"] == 1
