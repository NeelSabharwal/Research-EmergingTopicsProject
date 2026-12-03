"""AC5.1, AC5.4: EDF levers table and emissions-gap framing."""

import numpy as np
import pytest

from src import config, levers, model
from src import data_processing as dp


@pytest.fixture(scope="module")
def edf_grid():
    edf = dp.edf_subset(dp.load_gem())
    return model.scenario_grid(
        edf, config.default_params(), config.counterfactuals(), {"eur100": 100.0}
    )


@pytest.fixture(scope="module")
def table(edf_grid):
    return levers.levers_table(edf_grid)


def test_ac5_1_at_least_six_levers(table):
    assert len(table) >= 6
    for col in ["lever", "mt_co2_2026_2040", "eur_bn_2026_2040", "basis", "source_key"]:
        assert col in table.columns
    assert table["lever"].is_unique
    assert set(table["basis"]) <= {"model", "estimate"}
    assert (table["basis"] == "model").any()
    assert np.isfinite(table[["mt_co2_2026_2040", "eur_bn_2026_2040"]].to_numpy()).all()


def test_levers_cover_spec_examples(table):
    text = " ".join(table["lever"]).lower()
    for needle in ["extend", "uprate", "epr2", "flex", "ppa", "cfd"]:
        assert needle in text, needle


def test_estimate_levers_cite_sources(table):
    keys = set(config.A[n].source_key for n in config.A)
    for row in table.itertuples():
        assert row.source_key in keys or row.basis == "model", row.lever


def test_ac5_4_emissions_gap(edf_grid):
    gap = levers.emissions_gap(edf_grid)
    assert set(gap["scenario"]) == {"A", "B", "C"}
    for col in ["year", "emissions_mt", "target_mt", "gap_mt", "gap_cost_eur_bn"]:
        assert col in gap.columns
    np.testing.assert_allclose(gap["gap_mt"], gap["emissions_mt"] - gap["target_mt"])
    tot = gap.groupby("scenario")["emissions_mt"].sum()
    assert tot["C"] >= tot["A"]


def test_flexible_operation_is_an_enabler_without_direct_co2_credit(table):
    row = table[table["lever"].str.contains("Flexible")].iloc[0]
    assert row["mt_co2_2026_2040"] == 0
    assert "enabler" in row["note"].lower()


def test_epr2_timing_cost_is_net_of_new_build_cost(table):
    row = table[table["lever"].str.contains("EPR2")].iloc[0]
    assert "net of" in row["note"].lower()


def test_gap_uses_direct_emissions_and_scaled_residual(edf_grid):
    gap = levers.emissions_gap(edf_grid).set_index(["scenario", "year"])
    # Under A (fleet kept), France's power emissions track the target closely.
    assert abs(gap.loc[("A", 2026), "gap_mt"]) < 10
    # Closing the fleet (C) opens a much larger gap than extending it (A).
    assert gap.loc[("C", 2035), "gap_mt"] > gap.loc[("A", 2035), "gap_mt"] + 5
    assert "basis" in gap.reset_index().columns
    assert set(gap["basis"]) <= {"direct", "direct_incremental_replacement"}


def test_epr2_units_commission_on_a_staggered_schedule():
    sched = levers.epr2_schedule(delay_years=0)
    assert len(sched) == config.get("epr2_units")
    assert sched[0] == config.get("epr2_first_commissioning_year")
    assert all(b > a for a, b in zip(sched, sched[1:], strict=False))


def test_epr2_lever_counts_only_units_online_by_2040(table):
    row = table[table["lever"].str.contains("EPR2")].iloc[0]
    mw = config.get("epr2_unit_capacity_mw")
    max_unit_years = sum(
        max(0, 2041 - y) for y in levers.epr2_schedule(delay_years=0)
    )  # unit-years online 2038-2040 on time
    mwh_cap = max_unit_years * mw * config.get("cf_new") * 8760
    grid_max = max(
        config.counterfactuals()["grid_steps"].intensity_at(y) for y in range(2038, 2041)
    )
    assert row["mt_co2_2026_2040"] <= mwh_cap * grid_max / 1e9 + 1e-9


def test_gap_is_labelled_incremental_replacement_emissions(edf_grid):
    gap = levers.emissions_gap(edf_grid)
    assert set(gap["basis"]) == {"direct_incremental_replacement"}
