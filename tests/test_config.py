"""AC1.7: every assumption in config.py resolves to a source key in assumptions_sources.csv."""

import pandas as pd
import pytest

from src import config

REQUIRED = [
    "wacc",
    "usd_to_eur",
    "cf_ref_edf",
    "cf_new",
    "lto_capex_per_kw",
    "lto_extension_years",
    "newbuild_overnight_per_kw",
    "overrun_multiplier",
    "build_years",
    "newbuild_life_years",
    "nuclear_fixed_om_per_kw_yr",
    "nuclear_var_om_per_mwh",
    "nuclear_fuel_per_mwh",
    "p_lto_fail",
    "p_lto_outage",
    "lto_outage_years",
    "ef_nuclear_g",
    "ef_gas_ccgt_g",
    "res_firming_gas_share",
    "cost_gas_ccgt_per_mwh",
    "cost_renewables_storage_per_mwh",
    "cost_grid_per_mwh",
    "carbon_price_flat_50",
    "carbon_price_flat_100",
    "carbon_price_flat_150",
]


def test_every_assumption_resolves_to_a_source_key():
    sources = pd.read_csv(config.ASSUMPTIONS_CSV)
    keys = set(sources["source_key"].dropna())
    assert config.A, "no assumptions loaded"
    for name, a in config.A.items():
        assert a.source_key in keys, name
        assert a.low <= a.value <= a.high, name


def test_required_assumptions_present():
    missing = [n for n in REQUIRED if n not in config.A]
    assert not missing, missing


def test_spec_defaults():
    assert config.get("wacc") == pytest.approx(0.05)
    assert config.A["wacc"].low == pytest.approx(0.03)
    assert config.A["wacc"].high == pytest.approx(0.10)
    assert config.get("ef_nuclear_g") == pytest.approx(12)
    assert config.get("ef_gas_ccgt_g") == pytest.approx(490)
    assert config.get("newbuild_life_years") == 60
    assert config.get("lto_extension_years") == 20
    assert [config.get(f"carbon_price_flat_{p}") for p in (50, 100, 150)] == [50, 100, 150]


def test_run_constants():
    assert config.SEED == 42
    assert config.N_SIMS == 10_000
    assert config.N_SIMS_QUICK == 500
    assert config.REF_YEAR == 2026
    assert config.HORIZON == (2026, 2060)


def test_get_unknown_raises():
    with pytest.raises(KeyError):
        config.get("not_an_assumption")


def test_counterfactuals_and_carbon_cases():
    cfs = config.counterfactuals()
    assert {"gas_ccgt", "renewables_storage", "grid_steps", "grid_aps", "grid_nze"} <= set(cfs)
    assert cfs["gas_ccgt"].intensity_at(2030) == pytest.approx(490)
    nze = cfs["grid_nze"]
    assert nze.intensity_at(2050) <= nze.intensity_at(2030)
    cases = config.carbon_cases()
    assert {"eur50", "eur100", "eur150", "iea_steps", "iea_aps", "iea_nze"} == set(cases)


def test_default_params_builds_model_params():
    from src import model

    p = config.default_params()
    assert isinstance(p, model.Params)
    assert p.wacc == pytest.approx(0.05)
    assert p.counterfactual.name == config.DEFAULT_COUNTERFACTUAL


def test_default_params_maps_risk_channels():
    p = config.default_params()
    assert p.p_lto_review_fail == pytest.approx(config.get("p_lto_fail"))
    assert p.p_lto_outage == pytest.approx(config.get("p_lto_outage"))
    assert p.lto_outage_years == pytest.approx(config.get("lto_outage_years"))
    assert p.overrun == pytest.approx(config.get("overrun_multiplier"))


def test_grid_paths_include_sourced_2035_milestones():
    cfs = config.counterfactuals()
    for scen in ("steps", "aps", "nze"):
        cf = cfs[f"grid_{scen}"]
        for year in (2030, 2035, 2040, 2050):
            assert cf.intensity_at(year) == pytest.approx(
                config.get(f"grid_intensity_{scen}_{year}")
            ), (scen, year)
        assert cf.intensity_at(2025) == pytest.approx(config.get("grid_intensity_eu_2025"))


def test_gas_counterfactual_prices_direct_emissions():
    cfs = config.counterfactuals()
    assert cfs["gas_ccgt"].priced_intensity_at(2030) == pytest.approx(
        config.get("ef_gas_ccgt_direct_g")
    )
    share = config.get("res_firming_gas_share")
    assert cfs["renewables_storage"].priced_intensity_at(2030) == pytest.approx(
        share * config.get("ef_gas_ccgt_direct_g")
    )
