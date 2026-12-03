"""Annual generation, emissions, and costs for the three reactor scenarios."""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from .config import HORIZON, LTO_END_AGE, LTO_START_AGE

if TYPE_CHECKING:
    from .model import Params, Unit

HOURS_PER_YEAR = 8760
KW_PER_MW = 1000
KWH_PER_MWH = 1000
G_PER_T = 1_000_000

_YEARS = np.arange(HORIZON[0], HORIZON[1] + 1)


@dataclass(frozen=True)
class _TimelineInputs:
    """Draws along the leading axis, with one column per unit for unit-specific LTO events."""

    base: "Params"
    wacc: np.ndarray
    build_delay: np.ndarray
    newbuild_annuity_per_kw: np.ndarray
    cf_extended: np.ndarray
    lto_capex_per_kw: np.ndarray
    p_lto_outage: np.ndarray
    lto_outage_years: np.ndarray
    p_lto_review_fail: np.ndarray
    cf_intensity: float | np.ndarray
    cf_priced_intensity: float | np.ndarray
    cf_cost: float | np.ndarray
    carbon_price: float | np.ndarray


def _timeline_inputs(
    params: "Params",
    draws: Mapping[str, np.ndarray] | None = None,
    *,
    cf_intensity: np.ndarray | None = None,
    cf_priced_intensity: np.ndarray | None = None,
    cf_cost: np.ndarray | None = None,
    carbon_price: np.ndarray | None = None,
) -> _TimelineInputs:
    """Prepare draw columns and yearly paths once for all units in the fleet."""
    # Resolve finance helpers at call time so model can expose unit_timeline.
    from .model import _value_at, crf_array, idc_factor_array

    draws = {} if draws is None else draws

    def column(name: str) -> np.ndarray:
        values = np.atleast_1d(np.asarray(draws.get(name, getattr(params, name)), dtype=float))
        return values[:, None] if values.ndim == 1 else values

    wacc = column("wacc")
    build_years = column("build_years")
    financed_capex = (
        column("newbuild_overnight_per_kw")
        * column("overrun")
        * (1 + idc_factor_array(wacc, build_years))
    )
    return _TimelineInputs(
        base=params,
        wacc=wacc,
        build_delay=np.ceil(build_years),
        newbuild_annuity_per_kw=financed_capex * crf_array(wacc, params.newbuild_life),
        cf_extended=column("cf_extended"),
        lto_capex_per_kw=column("lto_capex_per_kw"),
        p_lto_outage=column("p_lto_outage"),
        lto_outage_years=column("lto_outage_years"),
        p_lto_review_fail=column("p_lto_review_fail"),
        cf_intensity=(
            _value_at(params.counterfactual.intensity_g, _YEARS)
            if cf_intensity is None
            else cf_intensity
        ),
        cf_priced_intensity=(
            _value_at(params.counterfactual._effective_priced_intensity_g, _YEARS)
            if cf_priced_intensity is None
            else cf_priced_intensity
        ),
        cf_cost=_value_at(params.counterfactual.cost_per_mwh, _YEARS)
        if cf_cost is None
        else cf_cost,
        carbon_price=_value_at(params.carbon_price, _YEARS)
        if carbon_price is None
        else carbon_price,
    )


def _unit_timelines(
    unit: "Unit", scenario: str, inputs: _TimelineInputs, *, unit_index: int = 0
) -> dict[str, np.ndarray]:
    """Return annual timeline columns of shape (n_draws, n_years) for one unit."""
    years = _YEARS
    params = inputs.base
    shape = (len(inputs.wacc), len(years))
    capacity_kw = unit.capacity_mw * KW_PER_MW
    demand = np.broadcast_to(unit.capacity_mw * params.cf_ref * HOURS_PER_YEAR, shape)
    retire_at_40 = max(unit.start_year + LTO_START_AGE, HORIZON[0])
    retire_at_60 = unit.start_year + LTO_END_AGE
    extending = scenario == "A" and retire_at_60 > HORIZON[0]
    retire_year = retire_at_60 if extending else retire_at_40

    old_running = years < retire_year
    old_operating_share = np.broadcast_to(old_running.astype(float), shape)
    old_mwh = np.where(old_running, demand, 0.0)
    lto_capex = np.zeros(shape)
    if extending:
        event_column = slice(unit_index, unit_index + 1)
        lto_years = old_running & (years >= retire_at_40)
        outage_years = inputs.lto_outage_years[:, event_column]
        outage_fraction = np.clip(outage_years - (years - retire_at_40), 0, 1)
        lto_mwh = unit.capacity_mw * inputs.cf_extended * HOURS_PER_YEAR
        lto_availability = 1 - inputs.p_lto_outage[:, event_column] * outage_fraction
        # Review refusal removes LTO generation, fixed O&M and capex.
        approval = 1 - inputs.p_lto_review_fail[:, event_column]
        old_operating_share = np.where(lto_years, approval, old_operating_share)
        old_mwh = np.where(
            lto_years, approval * np.minimum(lto_mwh * lto_availability, demand), old_mwh
        )
        lto_capex = np.broadcast_to(
            np.where(years == retire_at_40, approval * inputs.lto_capex_per_kw * capacity_kw, 0.0),
            shape,
        )

    if scenario == "C":
        new_running = np.zeros(shape, dtype=bool)
    elif scenario in ("A", "B"):
        # A keeps the planned replacement date even if the LTO review refuses extension.
        online_year = (
            np.maximum(retire_at_60, HORIZON[0] + inputs.build_delay)
            if extending
            else retire_at_40 + inputs.build_delay
        )
        new_running = np.broadcast_to(
            (years >= online_year) & (years < online_year + params.newbuild_life), shape
        )
    else:
        raise ValueError(f"Unknown reactor scenario {scenario!r}. Expected A, B, or C.")
    new_capex_annuity = np.where(new_running, capacity_kw * inputs.newbuild_annuity_per_kw, 0.0)
    new_available = unit.capacity_mw * params.cf_new * HOURS_PER_YEAR
    new_mwh = np.where(new_running, np.minimum(new_available, demand), 0.0)

    nuclear_mwh = old_mwh + new_mwh
    cf_mwh = demand - nuclear_mwh
    cf_emissions = cf_mwh * inputs.cf_intensity * KWH_PER_MWH / G_PER_T
    cf_priced = cf_mwh * inputs.cf_priced_intensity * KWH_PER_MWH / G_PER_T
    nuclear_emissions = nuclear_mwh * params.nuclear_intensity_g * KWH_PER_MWH / G_PER_T

    fixed_om = capacity_kw * params.nuclear_fixed_om_per_kw_yr
    variable_cost = params.nuclear_var_om_per_mwh + params.nuclear_fuel_per_mwh
    # LTO outages reduce generation while the unit still incurs fixed O&M.
    costs = {
        "old_om_eur": fixed_om * old_operating_share + variable_cost * old_mwh,
        "lto_capex_eur": lto_capex,
        "new_capex_annuity_eur": new_capex_annuity,
        "new_om_eur": fixed_om * new_running + variable_cost * new_mwh,
        "cf_energy_eur": cf_mwh * inputs.cf_cost,
        "carbon_eur": cf_priced * inputs.carbon_price,
    }
    return {
        "demand_mwh": demand,
        "old_mwh": old_mwh,
        "new_mwh": new_mwh,
        "cf_mwh": cf_mwh,
        "cf_emissions_t": cf_emissions,
        "cf_priced_t": cf_priced,
        "nuclear_emissions_t": nuclear_emissions,
        "total_emissions_t": cf_emissions + nuclear_emissions,
        "cost_eur": sum(costs.values()),
        **costs,
    }


def unit_timeline(unit: "Unit", scenario: str, params: "Params") -> pd.DataFrame:
    """Model the unit's annual demand, generation, costs, and emissions."""
    timeline = _unit_timelines(unit, scenario, _timeline_inputs(params))
    return pd.DataFrame({"year": _YEARS, **{name: values[0] for name, values in timeline.items()}})
