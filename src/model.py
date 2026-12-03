"""Reactor finance and equal-horizon scenario evaluation in real euros."""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike

from .config import HORIZON
from .config import REF_YEAR as BASE_YEAR
from .fleet import HOURS_PER_YEAR, KWH_PER_MWH
from .fleet import unit_timeline as unit_timeline

_FULL_LOAD_MWH_PER_KW_YEAR = HOURS_PER_YEAR / KWH_PER_MWH
_SCENARIOS = ("A", "B", "C")
_EMISSIONS_COLUMNS = ["total_emissions_t", "cf_emissions_t", "nuclear_emissions_t"]
_GRID_COLUMNS = (
    "counterfactual",
    "carbon_case",
    "scenario",
    "npv_cost_eur",
    "discounted_mwh",
    "cost_per_mwh",
    "cum_emissions_t",
    "cf_emissions_t",
    "nuclear_emissions_t",
    "n_units",
    "unit_id",
)


def crf(rate: float, years: float) -> float:
    """Return the annual capital recovery factor (1/year) at a fractional annual rate."""
    return float(crf_array(rate, years))


def crf_array(rate: ArrayLike, years: ArrayLike) -> np.ndarray:
    """Return capital recovery factors for broadcastable rates and lifetimes."""
    rate, years = np.broadcast_arrays(np.asarray(rate, dtype=float), np.asarray(years, dtype=float))
    denominator = -np.expm1(-years * np.log1p(rate))
    zero_rate = rate == 0
    return np.where(zero_rate, 1.0, rate) / np.where(zero_rate, years, denominator)


def _construction_lag_edges(build_years: np.ndarray) -> np.ndarray:
    """Return construction period boundaries in years before operation, earliest first."""
    # Anchoring at operation keeps full-year midpoints fixed as the build lengthens.
    # Shorter builds repeat their first boundary, so padding carries zero spend.
    period_count = int(np.ceil(build_years.max(initial=0)))
    return np.minimum(np.arange(period_count, -1, -1, dtype=float), build_years[..., None])


def _scurve_period_weights(lag_edges: np.ndarray, build_years: np.ndarray) -> np.ndarray:
    duration = build_years[..., None]
    progress = np.divide(
        duration - lag_edges, duration, out=np.zeros_like(lag_edges), where=duration > 0
    )
    cumulative_spend = progress**2 * (3 - 2 * progress)
    return np.diff(cumulative_spend, axis=-1)


def scurve_weights(build_years: float) -> np.ndarray:
    """Return unitless spend shares in chronological order for a build measured in years.

    The cumulative spend follows a cubic S-curve over the build. There is one
    share per year, rounded up to include any short opening period. A zero-year
    build is represented by a single lump-sum share.
    """
    if build_years <= 0:
        return np.ones(1)

    duration = np.asarray(build_years, dtype=float)
    return _scurve_period_weights(_construction_lag_edges(duration), duration)


def idc_factor(wacc: float, build_years: float) -> float:
    """Return interest as a share of overnight cost at a fractional annual WACC.

    Spend compounds from the midpoint of each construction period until
    operation. For a fractional build duration in years, the opening period
    is short and all later periods are full years.
    """
    return float(idc_factor_array(wacc, build_years))


def idc_factor_array(wacc: ArrayLike, build_years: ArrayLike) -> np.ndarray:
    """Return construction interest factors for broadcastable rates and durations."""
    duration = np.maximum(np.asarray(build_years, dtype=float), 0.0)
    lag_edges = _construction_lag_edges(duration)
    years_to_operation = (lag_edges[..., :-1] + lag_edges[..., 1:]) / 2
    interest = np.expm1(years_to_operation * np.log1p(np.asarray(wacc, dtype=float))[..., None])
    return np.sum(_scurve_period_weights(lag_edges, duration) * interest, axis=-1)


def lcoe(
    capex_per_kw: float,
    fixed_om_per_kw_yr: float,
    var_om_per_mwh: float,
    fuel_per_mwh: float,
    wacc: float,
    life_years: float,
    cf: float,
    build_years: float = 0,
) -> float:
    """Return levelized cost in EUR/MWh at fractional annual WACC and capacity factor.

    Overnight capital cost (EUR/kW) is increased by construction interest
    before annualization. Fixed O&M is in EUR/kW/year.
    Variable O&M and fuel are in EUR/MWh. Build time and operating life are in years.
    """
    financed_capex = capex_per_kw * (1 + idc_factor(wacc, build_years))
    annual_cost_per_kw = financed_capex * crf(wacc, life_years) + fixed_om_per_kw_yr
    annual_mwh_per_kw = _FULL_LOAD_MWH_PER_KW_YEAR * cf
    return annual_cost_per_kw / annual_mwh_per_kw + var_om_per_mwh + fuel_per_mwh


def annuity_payments(
    capex: float,
    wacc: float,
    life_years: int,
    first_year: int,
    horizon: tuple[int, int] = HORIZON,
) -> pd.Series:
    """Return constant annual payments in the currency of capex, indexed by calendar year.

    Payments start in first_year, accrue at a fractional annual WACC, and are
    retained only in the inclusive horizon during the operating life in years.
    """
    start = max(first_year, horizon[0])
    stop = min(first_year + life_years, horizon[1] + 1)
    payment = capex * crf(wacc, life_years)
    return pd.Series(payment, index=pd.RangeIndex(start, stop), dtype=float)


def npv(flows: dict[int, float] | pd.Series, wacc: float, base_year: int = BASE_YEAR) -> float:
    """Return present value in the units of the flows at the start of base_year.

    Flows are keyed by calendar year and discounted from each year-end at a
    fractional annual WACC.
    """
    cash_flows = pd.Series(flows, dtype=float)
    return float(cash_flows.to_numpy() @ _discount_factors(cash_flows.index, wacc, base_year))


def _discount_factors(
    years: np.ndarray | pd.Index, wacc: ArrayLike, base_year: int = BASE_YEAR
) -> np.ndarray:
    periods = np.asarray(years, dtype=float) - base_year + 1
    return np.exp(-periods * np.log1p(wacc))


YearValue = float | Mapping[int, float] | tuple[tuple[int, float], ...]


def _freeze_year_value(value: YearValue) -> YearValue:
    if isinstance(value, Mapping):
        return tuple(sorted(value.items()))
    return value


def _value_at(value: YearValue, year: int | np.ndarray) -> float | np.ndarray:
    if isinstance(value, tuple):
        years, values = zip(*value, strict=True)
        return np.interp(year, years, values)
    return float(value)


@dataclass(frozen=True)
class Unit:
    """Reactor capacity in MW and first operating year."""

    unit_id: str
    capacity_mw: float
    start_year: int


@dataclass(frozen=True)
class Counterfactual:
    """Replacement power with flat or yearly costs and emissions intensities."""

    name: str
    intensity_g: YearValue
    cost_per_mwh: YearValue
    priced_intensity_g: YearValue | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "intensity_g", _freeze_year_value(self.intensity_g))
        object.__setattr__(self, "cost_per_mwh", _freeze_year_value(self.cost_per_mwh))
        if self.priced_intensity_g is not None:
            object.__setattr__(
                self, "priced_intensity_g", _freeze_year_value(self.priced_intensity_g)
            )

    def intensity_at(self, year: int) -> float:
        """Return reported intensity in g/kWh, holding the endpoints flat."""
        return float(_value_at(self.intensity_g, year))

    @property
    def _effective_priced_intensity_g(self) -> YearValue:
        return self.intensity_g if self.priced_intensity_g is None else self.priced_intensity_g

    def priced_intensity_at(self, year: int) -> float:
        """Return the intensity in g/kWh subject to carbon pricing."""
        return float(_value_at(self._effective_priced_intensity_g, year))

    def cost_at(self, year: int) -> float:
        """Return energy cost in EUR/MWh, holding the endpoints flat."""
        return float(_value_at(self.cost_per_mwh, year))


@dataclass(frozen=True)
class Params:
    """Assumptions shared by all scenarios in an equal-horizon comparison."""

    wacc: float
    cf_ref: float
    cf_extended: float
    cf_new: float
    lto_capex_per_kw: float
    newbuild_overnight_per_kw: float
    overrun: float
    build_years: float
    newbuild_life: int
    nuclear_fixed_om_per_kw_yr: float
    nuclear_var_om_per_mwh: float
    nuclear_fuel_per_mwh: float
    nuclear_intensity_g: float
    p_lto_outage: float
    lto_outage_years: float
    p_lto_review_fail: float
    counterfactual: Counterfactual
    carbon_price: YearValue

    def __post_init__(self) -> None:
        object.__setattr__(self, "carbon_price", _freeze_year_value(self.carbon_price))


@dataclass(frozen=True)
class UnitResult:
    """Discounted costs and demand, and undiscounted emissions for one scenario."""

    unit_id: str
    scenario: str
    npv_cost_eur: float
    discounted_mwh: float
    cost_per_mwh: float
    cum_emissions_t: float
    timeline: pd.DataFrame = field(compare=False)


def evaluate_unit(unit: Unit, scenario: str, params: Params) -> UnitResult:
    """Evaluate one unit and scenario, with NaN unit cost at zero demand."""
    timeline = unit_timeline(unit, scenario, params)
    annual = timeline.set_index("year")
    npv_cost = npv(annual["cost_eur"], params.wacc)
    discounted_mwh = npv(annual["demand_mwh"], params.wacc)
    return UnitResult(
        unit_id=unit.unit_id,
        scenario=scenario,
        npv_cost_eur=npv_cost,
        discounted_mwh=discounted_mwh,
        cost_per_mwh=npv_cost / discounted_mwh if discounted_mwh else float("nan"),
        cum_emissions_t=float(annual["total_emissions_t"].sum()),
        timeline=timeline,
    )


def _iter_units(units: Iterable[Unit] | pd.DataFrame) -> Iterator[Unit]:
    if not isinstance(units, pd.DataFrame):
        yield from units
        return

    rows = units[["unit_id", "capacity_mw", "start_year"]].itertuples(index=False, name=None)
    for unit_id, capacity_mw, start_year in rows:
        yield Unit(unit_id, capacity_mw, int(start_year))


def evaluate_fleet(
    units: Iterable[Unit] | pd.DataFrame,
    params: Params,
    scenarios: Iterable[str] = _SCENARIOS,
) -> pd.DataFrame:
    """Return one summary row per unit and scenario in input order."""
    scenarios = tuple(scenarios)
    columns = [
        "unit_id",
        "scenario",
        "npv_cost_eur",
        "discounted_mwh",
        "cost_per_mwh",
        "cum_emissions_t",
    ]
    results = (
        evaluate_unit(unit, scenario, params)
        for unit in _iter_units(units)
        for scenario in scenarios
    )
    return pd.DataFrame.from_records(
        (tuple(getattr(result, column) for column in columns) for result in results),
        columns=columns,
    )


def _scenario_metrics(
    units: tuple[Unit, ...],
    scenario: str,
    unpriced_params: Params,
    prices: np.ndarray,
    discounts: np.ndarray,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Get NPV by unit and price case, and discounted demand and emissions by unit."""
    costs = np.empty((len(units), len(prices)))
    demand = np.empty(len(units))
    emissions = np.empty((len(units), len(_EMISSIONS_COLUMNS)))
    for i, unit in enumerate(units):
        timeline = unit_timeline(unit, scenario, unpriced_params)
        # Price counterfactual tonnes in each year before discounting the cash flow.
        carbon_cost = prices * timeline["cf_priced_t"].to_numpy()
        annual_cost = timeline["cost_eur"].to_numpy() + carbon_cost
        costs[i] = annual_cost @ discounts
        demand[i] = timeline["demand_mwh"].to_numpy() @ discounts
        emissions[i] = timeline[_EMISSIONS_COLUMNS].to_numpy().sum(axis=0)
    return costs, demand, emissions


def _grid_metrics(cost: float, demand: float, emissions: np.ndarray, n_units: int) -> tuple:
    cost_per_mwh = cost / demand if demand else np.nan
    return cost, demand, cost_per_mwh, *emissions, n_units


def _grid_rows(
    units: tuple[Unit, ...],
    base_params: Params,
    counterfactuals: Mapping[str, Counterfactual],
    carbon_cases: Mapping[str, float | Mapping[int, float]],
    scenarios: Iterable[str],
    include_units: bool,
) -> Iterator[tuple]:
    scenarios = tuple(scenarios)
    if not carbon_cases or not counterfactuals or not scenarios:
        return

    years = np.arange(HORIZON[0], HORIZON[1] + 1)
    discounts = _discount_factors(years, base_params.wacc)
    prices = np.empty((len(carbon_cases), len(years)))
    for i, price in enumerate(carbon_cases.values()):
        prices[i] = _value_at(_freeze_year_value(price), years)

    for name, counterfactual in counterfactuals.items():
        unpriced_params = replace(base_params, counterfactual=counterfactual, carbon_price=0.0)
        for scenario in scenarios:
            costs, demand, emissions = _scenario_metrics(
                units, scenario, unpriced_params, prices, discounts
            )
            total_demand = demand.sum()
            total_emissions = emissions.sum(axis=0)
            for case, unit_costs in zip(carbon_cases, costs.T, strict=True):
                key = (name, case, scenario)
                totals = _grid_metrics(unit_costs.sum(), total_demand, total_emissions, len(units))
                yield (*key, *totals, np.nan)
                if include_units:
                    for unit, cost, mwh, emitted in zip(
                        units, unit_costs, demand, emissions, strict=True
                    ):
                        yield (*key, *_grid_metrics(cost, mwh, emitted, 1), unit.unit_id)


def scenario_grid(
    units: Iterable[Unit] | pd.DataFrame,
    base_params: Params,
    counterfactuals: Mapping[str, Counterfactual],
    carbon_cases: Mapping[str, float | Mapping[int, float]],
    scenarios: Iterable[str] = _SCENARIOS,
) -> pd.DataFrame:
    """Return fleet totals for each counterfactual, carbon price case, and scenario."""
    rows = _grid_rows(
        tuple(_iter_units(units)),
        base_params,
        counterfactuals,
        carbon_cases,
        scenarios,
        include_units=False,
    )
    return pd.DataFrame.from_records(rows, columns=_GRID_COLUMNS).drop(columns="unit_id")


def results_by_level(
    levels: Mapping[str, pd.DataFrame],
    base_params: Params,
    counterfactuals: Mapping[str, Counterfactual],
    carbon_cases: Mapping[str, float | Mapping[int, float]],
) -> pd.DataFrame:
    """Return each level's totals and individual rows for the level named 'unit'."""
    frames = []
    for level, units in levels.items():
        rows = _grid_rows(
            tuple(_iter_units(units)),
            base_params,
            counterfactuals,
            carbon_cases,
            _SCENARIOS,
            include_units=level == "unit",
        )
        frames.append(pd.DataFrame.from_records(rows, columns=_GRID_COLUMNS).assign(level=level))
    if not frames:
        return pd.DataFrame(columns=(*_GRID_COLUMNS, "level"))
    return pd.concat(frames, ignore_index=True)
