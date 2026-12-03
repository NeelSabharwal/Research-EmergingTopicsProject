"""Sourced model assumptions and shared settings for offline runs."""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from pathlib import Path
from statistics import mean
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from . import model

ROOT = Path(__file__).resolve().parents[1]
DATA_RAW = ROOT / "data" / "raw"
ASSUMPTIONS_CSV = DATA_RAW / "assumptions_sources.csv"
GEM_PATH = DATA_RAW / "Global-Nuclear-Power-Tracker-August-2026.xlsx"
CF_CACHE_PATH = DATA_RAW / "cf_reactor_year.csv"
OUTPUTS = ROOT / "outputs"
FIGURES = OUTPUTS / "figures"
TABLES = OUTPUTS / "tables"
SUMMARY_JSON = OUTPUTS / "summary.json"

SEED = 42
N_SIMS = 10_000
N_SIMS_QUICK = 500
REF_YEAR = 2026
HORIZON = (REF_YEAR, 2060)
DEFAULT_COUNTERFACTUAL = "grid_steps"

_IEA_SCENARIOS = ("steps", "aps", "nze")


@dataclass(frozen=True)
class Assumption:
    name: str
    value: float
    low: float
    high: float
    unit: str
    source_key: str
    page: str
    notes: str


def _read_assumptions() -> dict[str, Assumption]:
    assumptions = {}
    with ASSUMPTIONS_CSV.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            name = row["name"]
            assumptions[name] = Assumption(
                name=name,
                value=float(row["value"]),
                low=float(row["low"]),
                high=float(row["high"]),
                unit=row["unit"],
                source_key=row["source_key"],
                page=row["page"],
                notes=row["notes"],
            )
    return assumptions


A: dict[str, Assumption] = _read_assumptions()


def get(name: str) -> float:
    """Return the central value of a named assumption."""
    return A[name].value


# Design life fixed by docs/methodology.md §1; see the lto_extension_years row notes.
LTO_START_AGE = 40
LTO_END_AGE = LTO_START_AGE + int(get("lto_extension_years"))


def _projection_values(prefix: str) -> dict[int, float]:
    pattern = re.compile(rf"{prefix}_(\d{{4}})")
    return {
        int(match[1]): assumption.value
        for name, assumption in A.items()
        if (match := pattern.fullmatch(name)) and int(match[1]) >= 2030
    }


def counterfactuals() -> dict[str, model.Counterfactual]:
    """Build replacement power options with reported and priced emissions intensities."""
    from .model import Counterfactual

    gas_intensity = get("ef_gas_ccgt_g")
    gas_direct_intensity = get("ef_gas_ccgt_direct_g")
    gas_share = get("res_firming_gas_share")
    renewables_intensity = mean((get("ef_wind_onshore_g"), get("ef_solar_pv_g")))
    firmed_intensity = (1 - gas_share) * renewables_intensity + gas_share * gas_intensity
    mixes = {
        "gas_ccgt": Counterfactual(
            "gas_ccgt",
            gas_intensity,
            get("cost_gas_ccgt_per_mwh"),
            priced_intensity_g=gas_direct_intensity,
        ),
        "renewables_storage": Counterfactual(
            "renewables_storage",
            firmed_intensity,
            get("cost_renewables_storage_per_mwh"),
            priced_intensity_g=gas_share * gas_direct_intensity,
        ),
    }
    baseline = {2025: get("grid_intensity_eu_2025")}
    grid_cost = get("cost_grid_per_mwh")
    for scenario in _IEA_SCENARIOS:
        name = f"grid_{scenario}"
        # Grid projections already measure direct CO2.
        projections = _projection_values(f"grid_intensity_{scenario}")
        mixes[name] = Counterfactual(name, baseline | projections, grid_cost)
    return mixes


def carbon_cases() -> dict[str, float | dict[int, float]]:
    """Build flat and IEA carbon price cases in euros per tonne."""
    cases: dict[str, float | dict[int, float]] = {
        "eur50": get("carbon_price_flat_50"),
        "eur100": get("carbon_price_flat_100"),
        "eur150": get("carbon_price_flat_150"),
    }
    baseline = {2025: get("eua_price_2025_eur_per_t")}
    for scenario in _IEA_SCENARIOS:
        cases[f"iea_{scenario}"] = baseline | _projection_values(f"carbon_price_{scenario}")
    return cases


def default_params(
    counterfactual: str = DEFAULT_COUNTERFACTUAL, carbon_case: str = "eur100"
) -> model.Params:
    """Build a scenario comparison from the central sourced assumptions."""
    from .model import Params

    cf_ref = get("cf_ref_edf")
    return Params(
        wacc=get("wacc"),
        cf_ref=cf_ref,
        cf_extended=cf_ref,
        cf_new=get("cf_new"),
        lto_capex_per_kw=get("lto_capex_per_kw"),
        newbuild_overnight_per_kw=get("newbuild_overnight_per_kw"),
        overrun=get("overrun_multiplier"),
        build_years=get("build_years"),
        newbuild_life=int(get("newbuild_life_years")),
        nuclear_fixed_om_per_kw_yr=get("nuclear_fixed_om_per_kw_yr"),
        nuclear_var_om_per_mwh=get("nuclear_var_om_per_mwh"),
        nuclear_fuel_per_mwh=get("nuclear_fuel_per_mwh"),
        nuclear_intensity_g=get("ef_nuclear_g"),
        p_lto_outage=get("p_lto_outage"),
        lto_outage_years=get("lto_outage_years"),
        p_lto_review_fail=get("p_lto_fail"),
        counterfactual=counterfactuals()[counterfactual],
        carbon_price=carbon_cases()[carbon_case],
    )
