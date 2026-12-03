"""AC2.5, AC2.6: carbon-price cases and results at unit / EDF fleet / global ≥40 levels."""

import dataclasses

import pandas as pd
import pytest

from src import model
from tests.test_scenarios import make_params

CFS = {
    "gas_ccgt": model.Counterfactual("gas_ccgt", 490.0, 90.0),
    "grid_test": model.Counterfactual("grid_test", {2026: 100.0, 2060: 10.0}, 80.0),
}
CARBON = {
    "eur50": 50.0,
    "eur100": 100.0,
    "eur150": 150.0,
    "iea_steps": {2030: 140.0, 2050: 250.0},
    "iea_nze": {2030: 140.0, 2050: 250.0},
}
UNITS = pd.DataFrame(
    {
        "unit_id": ["u1", "u2", "u3"],
        "capacity_mw": [900.0, 1300.0, 1450.0],
        "start_year": [1980, 1986, 1999],
    }
)


@pytest.fixture(scope="module")
def grid():
    return model.scenario_grid(UNITS, make_params(), CFS, CARBON)


def test_ac2_5_one_row_per_case(grid):
    assert len(grid) == len(CFS) * len(CARBON) * 3
    assert set(grid["carbon_case"]) == set(CARBON)
    assert set(grid["counterfactual"]) == set(CFS)
    for col in ["scenario", "npv_cost_eur", "cost_per_mwh", "cum_emissions_t", "discounted_mwh"]:
        assert col in grid.columns


def test_ac2_5_higher_carbon_price_never_lowers_cost(grid):
    for (cf, scen), g in grid.groupby(["counterfactual", "scenario"]):
        flat = g.set_index("carbon_case").loc[["eur50", "eur100", "eur150"], "npv_cost_eur"]
        assert flat.is_monotonic_increasing, (cf, scen)


def test_carbon_price_does_not_change_emissions_or_mwh(grid):
    for _, g in grid.groupby(["counterfactual", "scenario"]):
        assert g["cum_emissions_t"].nunique() == 1
        assert g["discounted_mwh"].round(3).nunique() == 1


def test_fleet_totals_equal_sum_of_units():
    p = make_params()
    per_unit = model.evaluate_fleet(UNITS, p)
    g = model.scenario_grid(UNITS, p, {"gas_ccgt": p.counterfactual}, {"zero": 0.0})
    for scen in "ABC":
        row = g[g["scenario"] == scen].iloc[0]
        sub = per_unit[per_unit["scenario"] == scen]
        assert row["npv_cost_eur"] == pytest.approx(sub["npv_cost_eur"].sum())
        assert row["cum_emissions_t"] == pytest.approx(sub["cum_emissions_t"].sum())
        assert row["cost_per_mwh"] == pytest.approx(
            sub["npv_cost_eur"].sum() / sub["discounted_mwh"].sum()
        )


def test_ac2_6_three_levels():
    levels = {"unit": UNITS.iloc[:1], "edf_fleet": UNITS, "global_40plus": UNITS.iloc[:2]}
    out = model.results_by_level(levels, make_params(), CFS, {"eur100": 100.0})
    assert set(out["level"]) == {"unit", "edf_fleet", "global_40plus"}
    unit_rows = out[out["level"] == "unit"]
    assert set(unit_rows["unit_id"].dropna()) == {"u1"}


def test_scenario_grid_does_not_mutate_params():
    p = make_params()
    before = dataclasses.asdict(p)
    model.scenario_grid(UNITS, p, CFS, CARBON)
    assert dataclasses.asdict(p) == before
