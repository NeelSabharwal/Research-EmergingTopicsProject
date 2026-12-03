"""AC3.1 (critical), AC3.2, AC3.5: Monte Carlo reproducibility, ranges, CF from regression."""

import time

import numpy as np
import pandas as pd
import pytest

from src import config, model, stats_cf, uncertainty

UNITS = pd.DataFrame(
    {
        "unit_id": ["u1", "u2", "u3", "u4"],
        "capacity_mw": [900.0, 1300.0, 1450.0, 1600.0],
        "start_year": [1979, 1986, 1999, 2019],
    }
)


def cf_result(significant, coef=-0.003):
    return stats_cf.CFResult(
        cv_r2=0.1,
        cv_r2_baseline=0.0,
        age_coef=coef if significant else 0.0001,
        age_ci95=(coef - 0.001, coef + 0.001) if significant else (-0.001, 0.0012),
        effect_significant=significant,
        age_se=0.0005,
        intercept=0.9,
        n_obs=100,
        n_reactors=10,
        n_splits=5,
        seed=42,
    )


@pytest.fixture(scope="module")
def mc():
    return uncertainty.run_monte_carlo(UNITS, n=300, seed=42, cf_result=cf_result(True))


def test_ac3_1_same_seed_identical():
    a = uncertainty.run_monte_carlo(UNITS, n=200, seed=7, cf_result=cf_result(True))
    b = uncertainty.run_monte_carlo(UNITS, n=200, seed=7, cf_result=cf_result(True))
    pd.testing.assert_frame_equal(a.draws, b.draws)
    pd.testing.assert_frame_equal(a.results, b.results)
    assert a.summary == b.summary


def test_ac3_1_different_seed_different_draws():
    a = uncertainty.draw_params(200, seed=1)
    b = uncertainty.draw_params(200, seed=2)
    assert not a.equals(b)


def test_draws_respect_config_bounds():
    d = uncertainty.draw_params(2000, seed=3)
    for col, name in [
        ("wacc", "wacc"),
        ("newbuild_overnight_per_kw", "newbuild_overnight_per_kw"),
        ("overrun", "overrun_multiplier"),
        ("build_years", "build_years"),
        ("lto_capex_per_kw", "lto_capex_per_kw"),
    ]:
        a = config.A[name]
        assert d[col].between(a.low, a.high).all(), col
    assert set(d["lto_fail"].unique()) <= {0, 1}
    assert set(d["counterfactual"]) <= set(config.counterfactuals())
    assert set(d["carbon_case"]) <= set(config.carbon_cases())


def test_vectorised_draws_match_deterministic_model():
    draws = uncertainty.draw_params(5, seed=11, cf_result=cf_result(True))
    res = uncertainty.evaluate_draws(UNITS, draws).set_index("draw")
    for i in range(5):
        p = uncertainty.params_from_draw(draws.iloc[i])
        g = model.evaluate_fleet(UNITS, p).groupby("scenario").sum(numeric_only=True)
        for s in "ABC":
            assert res.loc[i, f"npv_cost_{s}"] == pytest.approx(g.loc[s, "npv_cost_eur"], rel=1e-6)
            assert res.loc[i, f"co2_t_{s}"] == pytest.approx(g.loc[s, "cum_emissions_t"], rel=1e-6)
            exp = g.loc[s, "npv_cost_eur"] / g.loc[s, "discounted_mwh"]
            assert res.loc[i, f"cost_per_mwh_{s}"] == pytest.approx(exp, rel=1e-6)


def test_ac3_2_summary(mc):
    s = mc.summary
    for key in ["cost_diff_per_mwh", "co2_diff_mt"]:
        assert s[key]["p5"] <= s[key]["p50"] <= s[key]["p95"]
    for key in ["prob_extension_cheaper", "prob_extension_lower_co2"]:
        assert 0.0 <= s[key] <= 1.0
    assert s["seed"] == 42 and s["n_sims"] == 300
    r = mc.results
    assert (r["cost_diff_per_mwh"] == r["cost_per_mwh_A"] - r["cost_per_mwh_B"]).all()
    assert s["prob_extension_cheaper"] == pytest.approx((r["cost_diff_per_mwh"] < 0).mean())


def test_fan_and_tornado_frames(mc):
    fan = mc.fan
    assert set(fan["scenario"]) == {"A", "B", "C"}
    assert fan["year"].min() == 2026 and fan["year"].max() == 2060
    assert (fan["p5"] <= fan["p50"]).all() and (fan["p50"] <= fan["p95"]).all()
    for _, g in fan.groupby("scenario"):
        assert g.sort_values("year")["p50"].is_monotonic_increasing  # cumulative
    tor = mc.tornado
    assert {"driver", "low", "high"} <= set(tor.columns)
    assert len(tor) >= 5


def test_ac3_5_cf_from_regression():
    sig = uncertainty.draw_params(2000, seed=5, cf_result=cf_result(True))
    flat = uncertainty.draw_params(2000, seed=5, cf_result=cf_result(False))
    assert sig["cf_extended"].mean() < config.get("cf_ref_edf")
    assert np.allclose(flat["cf_extended"], config.get("cf_ref_edf"))


def test_quick_run_is_fast():
    t0 = time.perf_counter()
    uncertainty.run_monte_carlo(UNITS, n=config.N_SIMS_QUICK, seed=42, cf_result=cf_result(True))
    assert time.perf_counter() - t0 < 20


# --- M3-M5 adversarial review fixes ---------------------------------------------


def test_lto_events_are_drawn_per_unit():
    ev = uncertainty.draw_unit_events(5000, n_units=40, seed=9)
    assert ev["lto_fail"].shape == (5000, 40)
    per_draw = ev["lto_fail"].sum(axis=1)
    # partial fleet refusals occur (not all-or-nothing)
    assert ((per_draw > 0) & (per_draw < 40)).any()
    assert ev["lto_fail"].mean() == pytest.approx(config.get("p_lto_fail"), abs=0.01)
    again = uncertainty.draw_unit_events(5000, n_units=40, seed=9)
    for k in ev:
        np.testing.assert_array_equal(ev[k], again[k])


def test_per_unit_events_match_deterministic_model_per_unit():
    draws = uncertainty.draw_params(3, seed=4, cf_result=cf_result(True))
    events = uncertainty.draw_unit_events(3, n_units=len(UNITS), seed=4)
    res = uncertainty.evaluate_draws(UNITS, draws, events=events).set_index("draw")
    for i in range(3):
        total_cost, total_mwh = 0.0, 0.0
        for j, u in enumerate(UNITS.itertuples()):
            p = uncertainty.params_from_draw(draws.iloc[i], events=events, unit_index=j)
            r = model.evaluate_unit(model.Unit(u.unit_id, u.capacity_mw, u.start_year), "A", p)
            total_cost += r.npv_cost_eur
            total_mwh += r.discounted_mwh
        assert res.loc[i, "cost_per_mwh_A"] == pytest.approx(total_cost / total_mwh, rel=1e-6)


def test_policy_world_pairs_grid_path_with_its_carbon_path():
    d = uncertainty.draw_params(3000, seed=8)
    assert set(d["world"]) == {"steps", "aps", "nze"}
    assert (d["carbon_case"] == "iea_" + d["world"]).all()
    grid = d["counterfactual"].str.startswith("grid_")
    assert (d.loc[grid, "counterfactual"] == "grid_" + d.loc[grid, "world"]).all()
    assert set(d["counterfactual"].str.replace(r"grid_\w+", "grid", regex=True)) == {
        "gas_ccgt",
        "renewables_storage",
        "grid",
    }


def test_summary_reports_conditional_probabilities(mc):
    cond = mc.summary["conditional"]
    for key in ["by_world", "by_counterfactual"]:
        assert cond[key]
        for v in cond[key].values():
            assert 0 <= v["prob_extension_cheaper"] <= 1
            assert v["n"] > 0


# --- M6 adversarial review: three-strategy results --------------------------------


def test_summary_reports_extension_vs_close_and_cheapest_shares(mc):
    s = mc.summary
    r = mc.results
    assert (r["cost_diff_ac_per_mwh"] == r["cost_per_mwh_A"] - r["cost_per_mwh_C"]).all()
    for key in ["cost_diff_ac_per_mwh", "co2_diff_ac_mt"]:
        assert s[key]["p5"] <= s[key]["p50"] <= s[key]["p95"]
    assert s["prob_extension_cheaper_than_close"] == pytest.approx(
        (r["cost_diff_ac_per_mwh"] < 0).mean()
    )
    assert s["prob_extension_lower_co2_than_close"] == pytest.approx(
        (r["co2_diff_ac_mt"] < 0).mean()
    )
    shares = s["prob_cheapest"]
    assert set(shares) == {"A", "B", "C"}
    assert sum(shares.values()) == pytest.approx(1.0)
    lowest = s["prob_lowest_co2"]
    assert sum(lowest.values()) == pytest.approx(1.0)


def test_tornado_includes_extension_vs_close(mc):
    assert "ac_low" in mc.tornado.columns and "ac_high" in mc.tornado.columns
