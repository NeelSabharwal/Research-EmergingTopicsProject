"""EDF decarbonisation levers, emissions targets, and fleet comparisons."""

from dataclasses import replace
from math import ceil

import numpy as np
import pandas as pd

from . import config, model
from . import data_processing as dp
from .fleet import HOURS_PER_YEAR, KW_PER_MW

_T_PER_MT = 10**6
_MWH_PER_TWH = 10**6
_MW_PER_GW = 10**3
_EUR_PER_BN = 10**9
# Numerically, g/kWh is also t/GWh.
_MWH_PER_GWH = 10**3

_TARGET_ASSUMPTIONS = (
    "france_energy_sector_emissions_mt_2024",
    "france_energy_sector_target_mt_2030",
    "france_energy_sector_target_mt_2050",
)
_SHORT_END = int("grid_intensity_steps_2035".rsplit("_", 1)[-1])
_LEVER_END = int("grid_intensity_steps_2040".rsplit("_", 1)[-1])
_TARGET_YEARS = tuple(int(key.rsplit("_", 1)[-1]) for key in _TARGET_ASSUMPTIONS)
_MID_END = _TARGET_YEARS[-1]
# AC5.2 uses the post-Fukushima closure cohort, including closures in 2011.
_CLOSURE_START = 2011


def _source(assumption):
    return config.A[assumption].source_key


def _edf_units(units):
    if units is None:
        units = dp.edf_subset(dp.load_gem())
    if isinstance(units, pd.DataFrame):
        rows = units[["unit_id", "capacity_mw", "start_year"]].itertuples(index=False, name=None)
        return tuple(model.Unit(unit_id, capacity, int(year)) for unit_id, capacity, year in rows)
    return tuple(units)


def _fleet_annual(units, scenario, params, end):
    columns = ["cost_eur", "total_emissions_t", "cf_priced_t", "lto_capex_eur"]
    years = pd.RangeIndex(config.REF_YEAR, end + 1, name="year")
    totals = pd.DataFrame(0.0, index=years, columns=columns)
    for unit in units:
        timeline = model.unit_timeline(unit, scenario, params).set_index("year")
        totals += timeline.loc[years, columns]
    return totals


def _avoided_mt(annual_mwh, intensities):
    return annual_mwh * sum(intensities) / _MWH_PER_GWH / _T_PER_MT


def _grid_path(years):
    mix = config.counterfactuals()[config.DEFAULT_COUNTERFACTUAL]
    return [mix.intensity_at(year) for year in years]


def _lto_comparison(units, params, annual_a):
    annual_c = _fleet_annual(units, "C", params, _LEVER_END)
    avoided = (annual_c["total_emissions_t"] - annual_a["total_emissions_t"]).sum() / _T_PER_MT
    cost = (annual_a["cost_eur"] - annual_c["cost_eur"]).sum() / _EUR_PER_BN
    comparisons = [f"{params.counterfactual.name}: {avoided:.2f}"]
    for name, mix in config.counterfactuals().items():
        if name == params.counterfactual.name:
            continue
        alternative = replace(params, counterfactual=mix)
        alt_a = _fleet_annual(units, "A", alternative, _LEVER_END)
        alt_c = _fleet_annual(units, "C", alternative, _LEVER_END)
        alt_mt = (alt_c["total_emissions_t"] - alt_a["total_emissions_t"]).sum() / _T_PER_MT
        comparisons.append(f"{name}: {alt_mt:.2f}")
    return avoided, cost, ", ".join(comparisons)


def epr2_schedule(delay_years: float = 0) -> list[int]:
    """Return rounded commissioning years with at least one year between units."""
    first = config.get("epr2_first_commissioning_year") + delay_years
    interval = config.get("epr2_unit_interval_years")
    schedule = []
    for i in range(int(config.get("epr2_units"))):
        year = round(first + i * interval)
        schedule.append(max(year, schedule[-1] + 1) if schedule else year)
    return schedule


def _epr2_online_units(years, schedule, life):
    age = np.asarray(years) - np.asarray(schedule)[:, None]
    return ((age >= 0) & (age < life)).sum(axis=0)


def _epr2_financing_cost(params, schedule):
    if not schedule:
        return 0.0
    overnight_per_unit = (
        config.get("epr2_programme_cost_2025_bn_eur2025") * _EUR_PER_BN / len(schedule)
    )
    financed_capex = overnight_per_unit * (1 + model.idc_factor(params.wacc, params.build_years))
    horizon = (config.REF_YEAR, _LEVER_END)
    return sum(
        model.annuity_payments(
            financed_capex, params.wacc, params.newbuild_life, commissioning_year, horizon
        ).sum()
        for commissioning_year in schedule
    )


def _lto_financing_cost(capex_by_year, rate):
    life = int(config.get("lto_extension_years"))
    # LTO capex is spent at the review, so there is no construction interest.
    annual_payment_factor = rate / -np.expm1(-life * np.log1p(rate)) if rate else 1 / life
    payments = np.minimum(_LEVER_END - capex_by_year.index.to_numpy() + 1, life)
    return (capex_by_year * payments).sum() * annual_payment_factor


def levers_table(edf_grid, units=None) -> pd.DataFrame:
    """Return avoided Mt and real EUR bn through the lever horizon.

    The scenario grid supplies horizon totals. Rebuild annual results from the
    requested units and central assumptions to use undiscounted in-window flows.
    EPR2 timing is expressed as avoided cost net of new-build cost.
    """
    units = _edf_units(units)
    get = config.get
    start = config.REF_YEAR
    years = range(start, _LEVER_END + 1)
    params = config.default_params()
    annual_a = _fleet_annual(units, "A", params, _LEVER_END)
    lto_mt, lto_bn, comparisons = _lto_comparison(units, params, annual_a)

    uprate_mw = get("uprate_potential_mw_edf")
    uprate_years = range(max(start, int(get("uprate_online_year"))), _LEVER_END + 1)
    uprate_mwh = uprate_mw * get("cf_ref_edf") * HOURS_PER_YEAR
    on_time = epr2_schedule()
    late = epr2_schedule(get("epr2_delay_years_scenario"))
    extra_online = _epr2_online_units(years, on_time, params.newbuild_life) - _epr2_online_units(
        years, late, params.newbuild_life
    )
    extra_mwh = extra_online * get("epr2_unit_capacity_mw") * params.cf_new * HOURS_PER_YEAR
    epr2_avoided_mt = extra_mwh @ _grid_path(years) / _MWH_PER_GWH / _T_PER_MT
    newbuild_lcoe = model.lcoe(
        capex_per_kw=params.newbuild_overnight_per_kw * params.overrun,
        fixed_om_per_kw_yr=params.nuclear_fixed_om_per_kw_yr,
        var_om_per_mwh=params.nuclear_var_om_per_mwh,
        fuel_per_mwh=params.nuclear_fuel_per_mwh,
        wacc=params.wacc,
        life_years=params.newbuild_life,
        cf=params.cf_new,
        build_years=params.build_years,
    )

    modulated_twh = get("flex_curtailment_twh_per_yr")
    modulated_mwh = modulated_twh * _MWH_PER_TWH
    avoided_curtailment_twh = modulated_twh * get("flex_avoided_res_curtail_share")
    ppa_mwh = get("ppa_industry_twh_per_yr") * _MWH_PER_TWH
    ppa_displaced = [intensity - get("ef_nuclear_g") for intensity in _grid_path(years)]
    cheaper = replace(params, wacc=params.wacc - get("taxonomy_wacc_reduction"))
    epr2_saving = _epr2_financing_cost(params, on_time) - _epr2_financing_cost(cheaper, on_time)
    lto_capex = annual_a["lto_capex_eur"]
    lto_saving = _lto_financing_cost(lto_capex, params.wacc) - _lto_financing_cost(
        lto_capex, cheaper.wacc
    )

    rows = [
        (
            "Extend EDF fleet to 60 (LTO)",
            lto_mt,
            lto_bn,
            "model",
            "lto_capex_per_kw",
            f"Undiscounted A minus C cost. Positive = net cost. "
            f"C minus A emissions (Mt) by counterfactual: {comparisons}.",
        ),
        (
            "Power uprates",
            _avoided_mt(uprate_mwh, _grid_path(uprate_years)),
            get("uprate_capex_per_kw") * uprate_mw * KW_PER_MW / _EUR_PER_BN,
            "estimate",
            "uprate_potential_mw_edf",
            "Retrofit capex and displaced EU STEPS generation from the uprate online year.",
        ),
        (
            "EPR2 on time vs late",
            epr2_avoided_mt,
            (newbuild_lcoe - get("cost_grid_per_mwh")) * extra_mwh.sum() / _EUR_PER_BN,
            "estimate",
            "epr2_delay_years_scenario",
            "Avoided EU STEPS replacement power, net of new-build cost, using the "
            "difference in generation between on-time and delayed unit schedules. "
            "Positive = net cost (EPR2 power dearer than grid purchases).",
        ),
        (
            "Flexible operation with renewables",
            0.0,
            get("flex_cost_eur_per_mwh") * modulated_mwh * len(years) / _EUR_PER_BN,
            "estimate",
            "flex_curtailment_twh_per_yr",
            f"Renewables integration enabler. Nuclear modulation avoids "
            f"{avoided_curtailment_twh:g} TWh/year of renewable curtailment. "
            "Wear cost covers modulation.",
        ),
        (
            "Long-term PPAs with industry",
            _avoided_mt(ppa_mwh, ppa_displaced),
            (get("cfd_reference_price_eur_per_mwh") - get("ppa_price_eur_per_mwh"))
            * ppa_mwh
            * len(years)
            / _EUR_PER_BN,
            "estimate",
            "ppa_industry_twh_per_yr",
            "CO2 savings are attributable only if the contracts enable industrial "
            "electrification that would otherwise draw EU-grid power. "
            "Savings use EU STEPS intensity less nuclear intensity. "
            "Forgone revenue is a positive cost.",
        ),
        (
            "CfD / ARENH-successor pricing",
            0.0,
            -epr2_saving / _EUR_PER_BN,
            "estimate",
            "taxonomy_wacc_reduction",
            "EPR2 financing proxy for revenue certainty, including construction interest "
            "in each unit's annuity payments from its scheduled commissioning year. "
            "Negative = saving. No direct emissions credit.",
        ),
        (
            "EU taxonomy / state-loan financing",
            0.0,
            -lto_saving / _EUR_PER_BN,
            "estimate",
            "taxonomy_wacc_reduction",
            "Applies the same rate reduction to EDF LTO capex at each review, "
            "annualised over the extension life. Negative = saving. No direct emissions credit.",
        ),
    ]
    return pd.DataFrame(
        [(lever, mt, eur, basis, _source(key), note) for lever, mt, eur, basis, key, note in rows],
        columns=["lever", "mt_co2_2026_2040", "eur_bn_2026_2040", "basis", "source_key", "note"],
    )


def emissions_gap(edf_grid, units=None) -> pd.DataFrame:
    """Add incremental direct replacement emissions to the SNBC-scaled French power path.

    Replacement power uses the EU interconnected mix without modelling its location.
    The gap is a carbon-price sensitivity and does not estimate a territorial inventory.
    """
    units = _edf_units(units)
    params = config.default_params()
    annual = {scenario: _fleet_annual(units, scenario, params, _MID_END) for scenario in "ABC"}
    baseline_mt = config.get("france_power_emissions_mt")
    energy_targets = [config.get(key) for key in _TARGET_ASSUMPTIONS]
    frames = []
    for scenario, timeline in annual.items():
        target = baseline_mt * np.interp(timeline.index, _TARGET_YEARS, energy_targets)
        target /= energy_targets[0]
        emissions = target + timeline["cf_priced_t"] / _T_PER_MT
        gap = emissions - target
        gap_cost = gap.clip(lower=0) * config.get("carbon_price_flat_100") * _T_PER_MT / _EUR_PER_BN
        frames.append(
            pd.DataFrame(
                {
                    "scenario": scenario,
                    "year": timeline.index,
                    "emissions_mt": emissions,
                    "target_mt": target,
                    "gap_mt": gap,
                    "gap_cost_eur_bn": gap_cost,
                    "basis": "direct_incremental_replacement",
                    "note": (
                        "Replacement emissions use the EU interconnected mix without modelling "
                        "location. The gap measures incremental replacement emissions against "
                        "the SNBC-scaled French power path for a carbon-price sensitivity. "
                        "It does not estimate a territorial inventory."
                    ),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def peer_benchmark(gem_df) -> pd.DataFrame:
    """Compare operating fleets and estimate the emissions associated with closures."""
    get = config.get
    statuses = {
        "France": ("900 MW VD4 generic approval; 1300 MW generic review cleared", "p_lto_fail"),
        "United States": (
            f"{get('us_slr_reactors_80y'):g} reactors licensed to operate for 80 years",
            "us_slr_reactors_80y",
        ),
        "Belgium": (
            f"Doel 4 and Tihange 3 extended by {get('belgium_lto_years'):g} years",
            "belgium_lto_years",
        ),
        "Germany": (
            f"Phase-out completed in {get('germany_phaseout_year'):g}",
            "germany_phaseout_year",
        ),
    }
    rows = []
    for country, (status, key) in statuses.items():
        fleet = gem_df.loc[gem_df["country"].eq(country)]
        operating = dp.add_age(dp.operating(fleet))
        retired = fleet.loc[
            fleet["status"].eq("retired") & fleet["retirement_year"].ge(_CLOSURE_START)
        ]
        if country == "Germany":
            closure_key = "germany_closure_extra_co2_mt_per_yr"
            closure_mt = get(closure_key)
            closure_basis = "published estimate"
        else:
            closure_key = "ef_gas_ccgt_direct_g"
            annual_mwh = (
                retired["capacity_mw"].sum() * get("global_capacity_factor") * HOURS_PER_YEAR
            )
            closure_mt = _avoided_mt(annual_mwh, [get(closure_key)])
            closure_basis = "estimate"
        rows.append(
            {
                "country": country,
                "n_operating": len(operating),
                "capacity_gw": operating["capacity_mw"].sum() / _MW_PER_GW,
                "median_age": float(operating["age"].dropna().astype(float).median()),
                "share_capacity_40plus": dp.share_capacity_aged(operating),
                "retired_since_2011": len(retired),
                "lto_status": status,
                "closure_co2_mt_per_yr": closure_mt,
                "closure_basis": closure_basis,
                "source_key": _source(closure_key if country == "Germany" else key),
            }
        )
    return pd.DataFrame(rows)


def roadmap() -> pd.DataFrame:
    """Return recommended actions and milestones for both EDF planning phases."""
    start = config.REF_YEAR
    get = config.get
    first_epr2 = int(get("epr2_first_commissioning_year"))
    first_concrete = first_epr2 - ceil(get("build_years"))
    uprate_online = int(get("uprate_online_year"))
    short = [
        (
            "Complete 900 MW VD4 reviews",
            start,
            _SHORT_END,
            "Units cleared",
            "vd4_cost_per_reactor_900_meur2022",
        ),
        (
            "Deliver power uprates",
            start,
            uprate_online,
            "Additional MW online",
            "uprate_online_year",
        ),
        (
            "Agree CfD or successor contract",
            start,
            _SHORT_END,
            "Contract agreed",
            "cfd_reference_price_eur_per_mwh",
        ),
        (
            "Sign industrial PPAs",
            start,
            _SHORT_END,
            "TWh/year contracted",
            "ppa_industry_twh_per_yr",
        ),
        (
            "Pour first EPR2 concrete",
            first_concrete,
            first_concrete,
            "First concrete poured",
            "build_years",
        ),
    ]
    mid = [
        (
            "Commission EPR2 units",
            first_epr2,
            _MID_END,
            "Units commissioned",
            "epr2_first_commissioning_year",
        ),
        (
            "Extend eligible 1300 MW units to 60",
            _SHORT_END,
            _MID_END,
            "Units approved for LTO",
            "lto_extension_years",
        ),
        (
            "Stage the replacement wave",
            _SHORT_END,
            _MID_END,
            "Replacement MW committed",
            "newbuild_life_years",
        ),
    ]
    rows = []
    for phase, actions in (
        (f"short_term_{start}_{_SHORT_END}", short),
        (f"mid_term_{_SHORT_END}_{_MID_END}", mid),
    ):
        rows.extend(
            (phase, action, begin, end, kpi, _source(key))
            for action, begin, end, kpi, key in actions
        )
    return pd.DataFrame(rows, columns=["phase", "action", "start", "end", "kpi", "source_key"])
