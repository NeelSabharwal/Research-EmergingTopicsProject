"""AC2.3, AC2.4: equal-horizon scenarios A/B/C and bridging emissions (critical).

Conventions (docs/methodology.md D2):
- horizon 2026..2060 inclusive; `retire_year` is the first year the old unit does NOT run;
- `online_year` is the first year the new build runs; construction starts build_years earlier;
- demand per year = capacity_mw * cf_ref * 8760 MWh in every scenario;
- tonnes = MWh * g/kWh / 1000.
"""

import dataclasses

import numpy as np
import pytest

from src import model

HOURS = 8760


def make_params(**overrides):
    base = dict(
        wacc=0.05,
        cf_ref=0.80,
        cf_extended=0.80,
        cf_new=0.80,
        lto_capex_per_kw=1000.0,
        newbuild_overnight_per_kw=7000.0,
        overrun=1.0,
        build_years=10,
        newbuild_life=60,
        nuclear_fixed_om_per_kw_yr=120.0,
        nuclear_var_om_per_mwh=5.0,
        nuclear_fuel_per_mwh=8.0,
        nuclear_intensity_g=12.0,
        p_lto_outage=0.0,
        lto_outage_years=2,
        p_lto_review_fail=0.0,
        counterfactual=model.Counterfactual(name="gas_ccgt", intensity_g=490.0, cost_per_mwh=90.0),
        carbon_price=0.0,
    )
    base.update(overrides)
    return model.Params(**base)


def unit(start_year, capacity_mw=1000.0, unit_id="u"):
    return model.Unit(unit_id=unit_id, capacity_mw=capacity_mw, start_year=start_year)


YEARS = list(range(2026, 2061))


@pytest.mark.parametrize("start_year", [1960, 1970, 1980, 1986, 1990, 2000, 2010, 2020])
@pytest.mark.parametrize("cf_ext", [0.80, 0.70])
def test_ac2_3_equal_horizon_and_equal_mwh(start_year, cf_ext):
    p = make_params(cf_extended=cf_ext, p_lto_outage=0.3)
    u = unit(start_year)
    demand = u.capacity_mw * p.cf_ref * HOURS
    delivered = {}
    for scen in ("A", "B", "C"):
        tl = model.unit_timeline(u, scen, p)
        assert list(tl["year"]) == YEARS
        supplied = tl["old_mwh"] + tl["new_mwh"] + tl["cf_mwh"]
        np.testing.assert_allclose(supplied, demand, rtol=1e-9)
        np.testing.assert_allclose(tl["demand_mwh"], demand, rtol=1e-9)
        assert (tl[["old_mwh", "new_mwh", "cf_mwh"]] >= 0).all().all()
        delivered[scen] = supplied.sum()
    assert delivered["A"] == pytest.approx(delivered["B"])
    assert delivered["B"] == pytest.approx(delivered["C"])


def test_ac2_4_bridging_emissions_gas_10_year_build():
    p = make_params(build_years=10)
    u = unit(1986)  # turns 40 in 2026 -> B retires 2026, new build online 2036
    tl = model.unit_timeline(u, "B", p).set_index("year")
    gap = tl.loc[2026:2035]
    expected_t = 1000 * 0.80 * HOURS * 10 * 490 / 1000
    assert gap["cf_emissions_t"].sum() == pytest.approx(expected_t, rel=1e-9)
    assert (tl.loc[2036:, "cf_mwh"] == 0).all()
    assert (tl.loc[2036:, "new_mwh"] > 0).all()


def test_scenario_a_extends_to_60_then_new_build_online_at_retirement():
    p = make_params()
    tl = model.unit_timeline(unit(1986), "A", p).set_index("year")
    assert (tl.loc[2026:2045, "old_mwh"] > 0).all()
    assert (tl.loc[2046:, "old_mwh"] == 0).all()
    assert (tl.loc[2046:, "new_mwh"] > 0).all()
    assert tl["cf_mwh"].sum() == pytest.approx(0.0)


def test_scenario_c_counterfactual_after_retirement():
    p = make_params()
    tl = model.unit_timeline(unit(2000), "C", p).set_index("year")
    assert (tl.loc[2026:2039, "old_mwh"] > 0).all()  # runs to 40 (retire 2040)
    assert (tl.loc[2040:, "cf_mwh"] > 0).all()
    assert tl["new_mwh"].sum() == 0


def test_units_past_60_have_identical_a_and_b():
    p = make_params()
    u = unit(1962)
    ra, rb = model.evaluate_unit(u, "A", p), model.evaluate_unit(u, "B", p)
    assert ra.npv_cost_eur == pytest.approx(rb.npv_cost_eur)
    assert ra.cum_emissions_t == pytest.approx(rb.cum_emissions_t)


def test_lto_failure_outage_is_covered_by_counterfactual():
    p = make_params(p_lto_outage=1.0, lto_outage_years=2)
    tl = model.unit_timeline(unit(1986), "A", p).set_index("year")
    demand = 1000 * 0.80 * HOURS
    assert tl.loc[2026:2027, "cf_mwh"].tolist() == pytest.approx([demand, demand])
    assert (tl.loc[2028:2045, "cf_mwh"] == 0).all()


def test_expected_value_outage_with_partial_probability():
    p = make_params(p_lto_outage=0.25, lto_outage_years=2)
    tl = model.unit_timeline(unit(1986), "A", p).set_index("year")
    demand = 1000 * 0.80 * HOURS
    assert tl.loc[2026, "cf_mwh"] == pytest.approx(0.25 * demand)


def test_nuclear_emissions_use_lifecycle_intensity():
    p = make_params()
    tl = model.unit_timeline(unit(1986), "A", p)
    nuc_mwh = (tl["old_mwh"] + tl["new_mwh"]).sum()
    assert tl["nuclear_emissions_t"].sum() == pytest.approx(nuc_mwh * 12 / 1000)


def test_result_cost_per_mwh_is_npv_over_discounted_mwh():
    p = make_params()
    r = model.evaluate_unit(unit(1986), "B", p)
    assert r.cost_per_mwh == pytest.approx(r.npv_cost_eur / r.discounted_mwh)
    assert r.cum_emissions_t == pytest.approx(r.timeline["total_emissions_t"].sum())


def test_discounted_mwh_equal_across_scenarios():
    p = make_params(cf_extended=0.7, p_lto_outage=0.2)
    rs = [model.evaluate_unit(unit(1985), s, p) for s in ("A", "B", "C")]
    assert rs[0].discounted_mwh == pytest.approx(rs[1].discounted_mwh)
    assert rs[1].discounted_mwh == pytest.approx(rs[2].discounted_mwh)


def test_longer_build_raises_b_emissions_with_gas():
    short = model.evaluate_unit(unit(1986), "B", make_params(build_years=6))
    long = model.evaluate_unit(unit(1986), "B", make_params(build_years=14))
    assert long.cum_emissions_t > short.cum_emissions_t


def test_overrun_raises_newbuild_cost():
    base = model.evaluate_unit(unit(1986), "B", make_params(overrun=1.0))
    over = model.evaluate_unit(unit(1986), "B", make_params(overrun=2.0))
    assert over.npv_cost_eur > base.npv_cost_eur


def test_new_build_capex_counted_only_as_annuities_inside_horizon():
    # Two A cases differ only in new-build cost; new build online 2046 → 15 annuities counted.
    p1, p2 = (
        make_params(newbuild_overnight_per_kw=7000.0),
        make_params(newbuild_overnight_per_kw=8000.0),
    )
    d = (
        model.evaluate_unit(unit(1986), "A", p2).npv_cost_eur
        - model.evaluate_unit(unit(1986), "A", p1).npv_cost_eur
    )
    # +1000 EUR/kW x 1000 MW (= 1e6 kW)
    capex_delta = 1000.0 * 1000 * 1000 * (1 + model.idc_factor(0.05, 10))
    ann = capex_delta * model.crf(0.05, 60)
    expected = sum(ann / 1.05 ** (y - 2026 + 1) for y in range(2046, 2061))
    assert d == pytest.approx(expected, rel=1e-6)


def test_year_varying_counterfactual_intensity():
    cf = model.Counterfactual(
        name="grid_test", intensity_g={2026: 100.0, 2060: 0.0}, cost_per_mwh=80.0
    )
    assert cf.intensity_at(2026) == pytest.approx(100.0)
    assert cf.intensity_at(2043) == pytest.approx(50.0)
    assert cf.intensity_at(2060) == pytest.approx(0.0)


def test_params_is_frozen_dataclass():
    p = make_params()
    assert dataclasses.is_dataclass(p)
    with pytest.raises(dataclasses.FrozenInstanceError):
        p.wacc = 0.1  # type: ignore[misc]


def test_fractional_outage_duration_reduces_first_lto_year():
    p = make_params(p_lto_outage=1.0, lto_outage_years=0.5)
    tl = model.unit_timeline(unit(1986), "A", p).set_index("year")
    demand = 1000 * 0.80 * HOURS
    assert tl.loc[2026, "cf_mwh"] == pytest.approx(0.5 * demand)
    assert tl.loc[2027, "cf_mwh"] == pytest.approx(0.0)


def test_fractional_outage_spills_into_second_year():
    p = make_params(p_lto_outage=0.5, lto_outage_years=1.5)
    tl = model.unit_timeline(unit(1986), "A", p).set_index("year")
    demand = 1000 * 0.80 * HOURS
    assert tl.loc[2026, "cf_mwh"] == pytest.approx(0.5 * demand)
    assert tl.loc[2027, "cf_mwh"] == pytest.approx(0.25 * demand)


def test_review_failure_retires_unit_at_lto_start_without_lto_capex():
    p = make_params(p_lto_review_fail=1.0)
    tl = model.unit_timeline(unit(1990), "A", p).set_index("year")
    demand = 1000 * 0.80 * HOURS
    assert (tl.loc[2026:2029, "old_mwh"] == demand).all()
    # refused at 40 (2030): counterfactual until the planned new build at 60 (2050)
    np.testing.assert_allclose(tl.loc[2030:2049, "cf_mwh"], demand)
    assert (tl.loc[2050:, "new_mwh"] > 0).all()
    assert tl["lto_capex_eur"].sum() == 0


def test_review_failure_expected_value_is_a_blend():
    u = unit(1990)
    ok = model.evaluate_unit(u, "A", make_params(p_lto_review_fail=0.0))
    bad = model.evaluate_unit(u, "A", make_params(p_lto_review_fail=1.0))
    mix = model.evaluate_unit(u, "A", make_params(p_lto_review_fail=0.25))
    assert mix.npv_cost_eur == pytest.approx(0.75 * ok.npv_cost_eur + 0.25 * bad.npv_cost_eur)
    assert mix.cum_emissions_t == pytest.approx(
        0.75 * ok.cum_emissions_t + 0.25 * bad.cum_emissions_t
    )


# --- M1 adversarial review fixes -------------------------------------------------


def test_a_new_build_cannot_start_before_decision_year():
    # Unit turns 60 in 2030; a 10-year build decided in 2026 is online in 2036 at the earliest.
    p = make_params(build_years=10)
    tl = model.unit_timeline(unit(1970), "A", p).set_index("year")
    demand = 1000 * 0.80 * HOURS
    assert (tl.loc[2026:2029, "old_mwh"] > 0).all()
    np.testing.assert_allclose(tl.loc[2030:2035, "cf_mwh"], demand)
    assert (tl.loc[2030:2035, "new_mwh"] == 0).all()
    assert (tl.loc[2036:, "new_mwh"] > 0).all()


def test_a_unaffected_when_build_fits_before_age_60():
    p = make_params(build_years=10)
    tl = model.unit_timeline(unit(1986), "A", p).set_index("year")
    assert (tl.loc[2046:, "new_mwh"] > 0).all()
    assert tl["cf_mwh"].sum() == pytest.approx(0.0)


def test_carbon_priced_on_direct_not_lifecycle_emissions():
    gas = model.Counterfactual("gas_ccgt", 490.0, 90.0, priced_intensity_g=370.0)
    p = make_params(counterfactual=gas, carbon_price=100.0)
    tl = model.unit_timeline(unit(1960), "C", p).set_index("year")  # all counterfactual
    mwh = tl.loc[2030, "cf_mwh"]
    assert tl.loc[2030, "cf_emissions_t"] / mwh == pytest.approx(0.490)
    assert tl.loc[2030, "carbon_eur"] / mwh == pytest.approx(37.0)


def test_priced_intensity_defaults_to_reported_intensity():
    cf = model.Counterfactual("grid", 50.0, 80.0)
    assert cf.priced_intensity_at(2030) == pytest.approx(50.0)
