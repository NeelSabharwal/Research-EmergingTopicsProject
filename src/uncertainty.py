"""Reproducible Monte Carlo analysis and one-at-a-time fleet sensitivities."""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd

from . import config, model
from .fleet import _YEARS, _timeline_inputs, _TimelineInputs, _unit_timelines

if TYPE_CHECKING:
    from .stats_cf import CFResult

_TRIANGULAR = {
    "wacc": "wacc",
    "newbuild_overnight_per_kw": "newbuild_overnight_per_kw",
    "overrun": "overrun_multiplier",
    "build_years": "build_years",
    "lto_capex_per_kw": "lto_capex_per_kw",
}
_LTO_EVENT_COLUMNS = {
    "p_lto_outage": "lto_outage",
    "lto_outage_years": "lto_outage_years",
    "p_lto_review_fail": "lto_fail",
}
_DRAW_COLUMNS = {
    **{name: name for name in _TRIANGULAR},
    "cf_extended": "cf_extended",
}
_WORLDS = ("steps", "aps", "nze")
_COUNTERFACTUAL_KINDS = ("gas_ccgt", "renewables_storage", "grid")
_SCENARIOS = ("A", "B", "C")
_EXTENSION_COMPARISONS = {
    "prob_extension_cheaper": "cost_diff_per_mwh",
    "prob_extension_lower_co2": "co2_diff_mt",
    "prob_extension_cheaper_than_close": "cost_diff_ac_per_mwh",
    "prob_extension_lower_co2_than_close": "co2_diff_ac_mt",
}
_PERCENTILES = (5, 50, 95)
_PERCENTILE_KEYS = tuple(f"p{p}" for p in _PERCENTILES)
_MID_LTO_YEARS = (config.LTO_END_AGE - config.LTO_START_AGE) / 2
_TONNES_PER_MT = 1_000_000
_CF_SENSITIVITY = 0.05


@dataclass(frozen=True)
class MCResult:
    """Monte Carlo inputs, fleet totals, percentile summaries, and chart data."""

    draws: pd.DataFrame
    results: pd.DataFrame
    summary: dict
    fan: pd.DataFrame
    tornado: pd.DataFrame
    events: dict[str, np.ndarray] | None = None


def _triangular(rng: np.random.Generator, name: str, size: int | tuple[int, int]) -> np.ndarray:
    assumption = config.A[name]
    if assumption.low == assumption.high:
        return np.full(size, assumption.value)
    return rng.triangular(assumption.low, assumption.value, assumption.high, size=size)


def _sample_lto_events(
    rng: np.random.Generator, size: int | tuple[int, int]
) -> dict[str, np.ndarray]:
    return {
        "lto_outage": rng.binomial(1, config.get("p_lto_outage"), size=size),
        "lto_outage_years": _triangular(rng, "lto_outage_years", size),
        "lto_fail": rng.binomial(1, config.get("p_lto_fail"), size=size),
    }


def draw_unit_events(n: int, n_units: int, seed: int) -> dict[str, np.ndarray]:
    """Sample independent LTO events with rows for draws and columns for units."""
    rng = np.random.default_rng([seed, 1])
    return _sample_lto_events(rng, (n, n_units))


def draw_params(
    n: int, seed: int = config.SEED, cf_result: "CFResult | None" = None
) -> pd.DataFrame:
    """Sample the configured uncertainties with a single seeded generator."""
    rng = np.random.default_rng(seed)

    columns = {name: _triangular(rng, assumption, n) for name, assumption in _TRIANGULAR.items()}
    # Keep the legacy fleet-wide event columns and the existing RNG sequence.
    columns.update(_sample_lto_events(rng, n))
    cf_ref = config.get("cf_ref_edf")
    if cf_result is not None and cf_result.effect_significant:
        slopes = rng.normal(cf_result.age_coef, cf_result.age_se, size=n)
        columns["cf_extended"] = np.clip(cf_ref + slopes * _MID_LTO_YEARS, 0, cf_ref)
    else:
        columns["cf_extended"] = np.full(n, cf_ref)
    # The mc_world_weights_equal assumption assigns equal weight to all policy worlds.
    world = rng.choice(_WORLDS, size=n)
    kind = rng.choice(_COUNTERFACTUAL_KINDS, size=n)
    columns["world"] = world
    columns["carbon_case"] = np.char.add("iea_", world)
    columns["counterfactual"] = np.where(kind == "grid", np.char.add("grid_", world), kind)
    return pd.DataFrame(columns)


def params_from_draw(
    row: pd.Series, events: Mapping[str, np.ndarray] | None = None, unit_index: int | None = None
) -> model.Params:
    """Build parameters for one draw, using its original row index for per-unit events."""
    base = config.default_params(counterfactual=row.counterfactual, carbon_case=row.carbon_case)
    values = {name: float(row[column]) for name, column in _DRAW_COLUMNS.items()}
    if events is None:
        values.update({name: float(row[column]) for name, column in _LTO_EVENT_COLUMNS.items()})
    else:
        if unit_index is None:
            raise ValueError("Per-unit events require a unit index.")
        values.update(
            {
                name: float(events[column][row.name, unit_index])
                for name, column in _LTO_EVENT_COLUMNS.items()
            }
        )
    return replace(base, **values)


def _draw_paths(names: pd.Series, paths: Mapping[str, model.YearValue]) -> np.ndarray:
    """Interpolate each selected path once and align it with the original draw order."""
    cases, draw_indices = np.unique(names.to_numpy(dtype=str), return_inverse=True)
    by_case = np.empty((len(cases), len(_YEARS)))
    for i, case in enumerate(cases):
        by_case[i] = model._value_at(model._freeze_year_value(paths[case]), _YEARS)
    return by_case[draw_indices]


def _fleet_metrics(
    units: tuple[model.Unit, ...],
    scenario: str,
    inputs: _TimelineInputs,
    discounts: np.ndarray,
    *,
    per_unit_events: bool = False,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return discounted fleet costs and demand, and undiscounted annual tonnes per draw."""
    annual_cost = np.zeros_like(discounts)
    annual_demand = np.zeros_like(discounts)
    annual_co2 = np.zeros_like(discounts)
    for j, unit in enumerate(units):
        timeline = _unit_timelines(unit, scenario, inputs, unit_index=j if per_unit_events else 0)
        annual_cost += timeline["cost_eur"]
        annual_demand += timeline["demand_mwh"]
        annual_co2 += timeline["total_emissions_t"]
    return (
        np.sum(annual_cost * discounts, axis=1),
        np.sum(annual_demand * discounts, axis=1),
        annual_co2,
    )


def _cost_per_mwh(cost: np.ndarray, mwh: np.ndarray) -> np.ndarray:
    return np.divide(cost, mwh, out=np.full_like(cost, np.nan), where=mwh != 0)


def _evaluate_draws(
    units: tuple[model.Unit, ...],
    draws: pd.DataFrame,
    events: Mapping[str, np.ndarray] | None = None,
) -> tuple[pd.DataFrame, dict[str, np.ndarray]]:
    counterfactuals = config.counterfactuals()
    draw_values = {name: draws[column].to_numpy() for name, column in _DRAW_COLUMNS.items()}
    if events is None:
        draw_values.update(
            {name: draws[column].to_numpy() for name, column in _LTO_EVENT_COLUMNS.items()}
        )
    else:
        expected_shape = (len(draws), len(units))
        for name, column in _LTO_EVENT_COLUMNS.items():
            if events[column].shape != expected_shape:
                raise ValueError(f"{column} must have shape {expected_shape}.")
            draw_values[name] = events[column]
    inputs = _timeline_inputs(
        config.default_params(),
        draw_values,
        cf_intensity=_draw_paths(
            draws["counterfactual"], {name: cf.intensity_g for name, cf in counterfactuals.items()}
        ),
        cf_priced_intensity=_draw_paths(
            draws["counterfactual"],
            {name: cf._effective_priced_intensity_g for name, cf in counterfactuals.items()},
        ),
        cf_cost=_draw_paths(
            draws["counterfactual"], {name: cf.cost_per_mwh for name, cf in counterfactuals.items()}
        ),
        carbon_price=_draw_paths(draws["carbon_case"], config.carbon_cases()),
    )
    discounts = model._discount_factors(_YEARS, inputs.wacc)
    columns = {"draw": draws.index.to_numpy()}
    annual_co2 = {}
    for scenario in _SCENARIOS:
        cost, mwh, emissions = _fleet_metrics(
            units, scenario, inputs, discounts, per_unit_events=events is not None
        )
        columns[f"npv_cost_{scenario}"] = cost
        columns[f"discounted_mwh_{scenario}"] = mwh
        columns[f"cost_per_mwh_{scenario}"] = _cost_per_mwh(cost, mwh)
        columns[f"co2_t_{scenario}"] = emissions.sum(axis=1)
        annual_co2[scenario] = emissions
    columns["cost_diff_per_mwh"] = columns["cost_per_mwh_A"] - columns["cost_per_mwh_B"]
    columns["co2_diff_mt"] = (columns["co2_t_A"] - columns["co2_t_B"]) / _TONNES_PER_MT
    columns["cost_diff_ac_per_mwh"] = columns["cost_per_mwh_A"] - columns["cost_per_mwh_C"]
    columns["co2_diff_ac_mt"] = (columns["co2_t_A"] - columns["co2_t_C"]) / _TONNES_PER_MT
    return pd.DataFrame(columns), annual_co2


def evaluate_draws(
    units_df: pd.DataFrame, draws: pd.DataFrame, events: Mapping[str, np.ndarray] | None = None
) -> pd.DataFrame:
    """Evaluate fleet results with event arrays aligned to draw rows and unit order."""
    results, _ = _evaluate_draws(tuple(model._iter_units(units_df)), draws, events)
    return results


def _percentiles(values: pd.Series) -> dict[str, float | None]:
    bounds = np.percentile(values.to_numpy(), _PERCENTILES)
    return {
        key: float(value) if np.isfinite(value) else None
        for key, value in zip(_PERCENTILE_KEYS, bounds, strict=True)
    }


def _extension_probabilities(results: pd.DataFrame) -> dict[str, float | None]:
    return {
        key: float((results[metric] < 0).mean()) if len(results) else None
        for key, metric in _EXTENSION_COMPARISONS.items()
    }


def _minimum_shares(results: pd.DataFrame, metric: str) -> dict[str, float]:
    columns = [f"{metric}_{scenario}" for scenario in _SCENARIOS]
    # idxmin breaks ties in column order (A, B, C).
    winners = results[columns].dropna(how="all").idxmin(axis=1).value_counts()
    return {
        scenario: float(winners.get(column, 0) / len(results))
        for scenario, column in zip(_SCENARIOS, columns, strict=True)
    }


def _conditional_summary(
    results: pd.DataFrame, labels: pd.Series, categories: tuple[str, ...]
) -> dict:
    groups = {}
    for category in categories:
        group = results.loc[labels.eq(category).to_numpy()]
        p50 = group["cost_diff_per_mwh"].median()
        groups[category] = {
            "n": len(group),
            **_extension_probabilities(group),
            "cost_diff_p50": float(p50) if np.isfinite(p50) else None,
        }
    return groups


def _summary(results: pd.DataFrame, seed: int, n_units: int, draws: pd.DataFrame) -> dict:
    summary = {"seed": int(seed), "n_sims": len(results), "n_units": n_units}
    for metric in _EXTENSION_COMPARISONS.values():
        values = results[metric]
        mean = values.mean()
        summary[metric] = {
            **_percentiles(values),
            "mean": float(mean) if np.isfinite(mean) else None,
        }
    summary.update(_extension_probabilities(results))
    summary["prob_cheapest"] = _minimum_shares(results, "cost_per_mwh")
    summary["prob_lowest_co2"] = _minimum_shares(results, "co2_t")
    for scenario in _SCENARIOS:
        cost = results[f"cost_per_mwh_{scenario}"]
        co2_mt = results[f"co2_t_{scenario}"] / _TONNES_PER_MT
        summary[f"cost_per_mwh_{scenario}"] = _percentiles(cost)
        summary[f"co2_mt_{scenario}"] = _percentiles(co2_mt)
    mixes = draws["counterfactual"]
    kinds = mixes.mask(mixes.str.startswith("grid_"), "grid")
    summary["conditional"] = {
        "by_world": _conditional_summary(results, draws["world"], _WORLDS),
        "by_counterfactual": _conditional_summary(results, kinds, _COUNTERFACTUAL_KINDS),
    }
    return summary


def _fan(annual_co2: dict[str, np.ndarray]) -> pd.DataFrame:
    frames = []
    for scenario, tonnes in annual_co2.items():
        cumulative_mt = np.cumsum(tonnes, axis=1) / _TONNES_PER_MT
        bounds = np.percentile(cumulative_mt, _PERCENTILES, axis=0)
        frames.append(
            pd.DataFrame(
                {
                    "scenario": scenario,
                    "year": _YEARS,
                    **dict(zip(_PERCENTILE_KEYS, bounds, strict=True)),
                }
            )
        )
    return pd.concat(frames, ignore_index=True)


def _deterministic_cost_diffs(
    units: tuple[model.Unit, ...], params: model.Params
) -> tuple[float, float]:
    inputs = _timeline_inputs(params)
    discounts = model._discount_factors(_YEARS, inputs.wacc)
    costs = []
    for scenario in _SCENARIOS:
        cost, mwh, _ = _fleet_metrics(units, scenario, inputs, discounts)
        costs.append(_cost_per_mwh(cost, mwh)[0])
    a, b, c = costs
    return float(a - b), float(a - c)


def _tornado(units: tuple[model.Unit, ...], cf_result: "CFResult | None") -> pd.DataFrame:
    base = config.default_params()
    base_ab, base_ac = _deterministic_cost_diffs(units, base)
    drivers = {
        name: (config.A[assumption].low, config.A[assumption].high)
        for name, assumption in _TRIANGULAR.items()
    }
    if cf_result is None:
        cf_deltas = (-_CF_SENSITIVITY, _CF_SENSITIVITY)
    else:
        cf_deltas = tuple(slope * _MID_LTO_YEARS for slope in cf_result.age_ci95)
    drivers["cf_extended"] = tuple(base.cf_extended + delta for delta in cf_deltas)

    carbon_cases = config.carbon_cases()
    drivers["carbon_price"] = (carbon_cases["eur50"], carbon_cases["eur150"])
    counterfactuals = config.counterfactuals()
    ranked_mixes = sorted(
        counterfactuals.values(),
        key=lambda cf: np.mean(model._value_at(cf.cost_per_mwh, _YEARS)),
    )
    drivers["counterfactual"] = (ranked_mixes[0], ranked_mixes[-1])
    drivers["p_lto_review_fail"] = (0.0, config.A["p_lto_fail"].high)

    rows = []
    for driver, (low, high) in drivers.items():
        ab_low, ac_low = _deterministic_cost_diffs(units, replace(base, **{driver: low}))
        ab_high, ac_high = _deterministic_cost_diffs(units, replace(base, **{driver: high}))
        rows.append(
            {
                "driver": driver,
                "low": ab_low - base_ab,
                "high": ab_high - base_ab,
                "ac_low": ac_low - base_ac,
                "ac_high": ac_high - base_ac,
                "low_value": low.name if isinstance(low, model.Counterfactual) else low,
                "high_value": high.name if isinstance(high, model.Counterfactual) else high,
            }
        )
    frame = pd.DataFrame(rows)
    order = (frame["high"] - frame["low"]).abs().sort_values(ascending=False, kind="stable")
    return frame.loc[order.index].reset_index(drop=True)


def run_monte_carlo(
    units_df: pd.DataFrame, n: int, seed: int = config.SEED, cf_result: "CFResult | None" = None
) -> MCResult:
    """Draw assumptions and return the fleet results, cumulative fan, and sensitivity data."""
    if n <= 0:
        raise ValueError("Monte Carlo requires at least one draw.")
    units = tuple(model._iter_units(units_df))
    draws = draw_params(n, seed, cf_result)
    events = draw_unit_events(n, len(units), seed)
    results, annual_co2 = _evaluate_draws(units, draws, events)
    return MCResult(
        draws=draws,
        results=results,
        summary=_summary(results, seed, len(units), draws),
        fan=_fan(annual_co2),
        tornado=_tornado(units, cf_result),
        events=events,
    )
