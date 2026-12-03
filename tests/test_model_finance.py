"""AC2.1, AC2.2: LCOE, capital recovery, interest during construction (critical)."""

import numpy as np
import pytest

from src import model


def test_crf_known_value():
    assert model.crf(0.05, 60) == pytest.approx(0.0528281845, rel=1e-9)


def test_crf_zero_rate_is_straight_line():
    assert model.crf(0.0, 40) == pytest.approx(1 / 40)


def test_ac2_1_lcoe_matches_hand_computed_case():
    # Hand computation (see docs/methodology.md D2):
    # crf(5%, 60y) = 0.0528282; annual capex = 6000 * crf = 316.969 EUR/kW-yr
    # MWh per kW-yr = 8.76 * 0.90 = 7.884
    # LCOE = (316.969 + 120) / 7.884 + 10 (variable O&M) + 2 (fuel) = 67.4248 EUR/MWh
    value = model.lcoe(
        capex_per_kw=6000,
        fixed_om_per_kw_yr=120,
        var_om_per_mwh=10,
        fuel_per_mwh=2,
        wacc=0.05,
        life_years=60,
        cf=0.90,
    )
    assert value == pytest.approx(67.4248, rel=0.001)


def test_lcoe_includes_idc_when_build_time_given():
    base = model.lcoe(6000, 120, 10, 2, 0.05, 60, 0.9)
    with_idc = model.lcoe(6000, 120, 10, 2, 0.05, 60, 0.9, build_years=8)
    assert with_idc > base


def test_ac2_2_idc_zero_at_zero_wacc():
    assert model.idc_factor(0.0, 10) == pytest.approx(0.0, abs=1e-12)


def test_ac2_2_idc_monotonic_in_wacc():
    vals = [model.idc_factor(w, 8) for w in np.linspace(0.0, 0.10, 11)]
    assert all(b > a for a, b in zip(vals, vals[1:], strict=False))


def test_ac2_2_idc_monotonic_in_build_time():
    vals = [model.idc_factor(0.05, y) for y in range(1, 16)]
    assert all(b > a for a, b in zip(vals, vals[1:], strict=False))


def test_idc_scurve_below_upfront_spend_bound():
    # S-curve spend must accrue less interest than spending everything at the start.
    w, years = 0.07, 10
    assert 0 < model.idc_factor(w, years) < (1 + w) ** years - 1


def test_scurve_weights_sum_to_one_and_peak_mid_build():
    weights = model.scurve_weights(10)
    assert len(weights) == 10
    assert sum(weights) == pytest.approx(1.0)
    assert np.argmax(weights) in (4, 5)


def test_annuity_payments_clipped_to_horizon():
    s = model.annuity_payments(capex=1000.0, wacc=0.05, life_years=60, first_year=2050)
    assert list(s.index) == list(range(2050, 2061))
    assert s.iloc[0] == pytest.approx(1000.0 * model.crf(0.05, 60))


def test_annuity_payments_before_horizon_start_are_dropped():
    s = model.annuity_payments(capex=1000.0, wacc=0.05, life_years=10, first_year=2020)
    assert list(s.index) == list(range(2026, 2030))


def test_npv_end_of_year_convention():
    flows = {2026: 100.0, 2027: 100.0}
    assert model.npv(flows, wacc=0.05, base_year=2026) == pytest.approx(100 / 1.05 + 100 / 1.05**2)
