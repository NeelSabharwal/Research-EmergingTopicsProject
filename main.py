"""Reproduce the reactor-extension analysis from local data and cached extractions."""

import argparse
import json
import math
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pandas as pd

from src import config, levers, llm_extract, model, report, stats_cf, uncertainty, visualization
from src import data_processing as dp

EXPECTED_OUTPUTS = [
    "tables/fleet_summary.csv",
    "tables/data_quality.csv",
    "tables/cf_regression.csv",
    "tables/cf_cap_sensitivity.csv",
    "tables/scenario_grid.csv",
    "tables/results_by_unit.csv",
    "tables/lcoe.csv",
    "tables/mc_summary.csv",
    "tables/mc_draws.csv",
    "tables/levers.csv",
    "tables/benchmark.csv",
    "tables/roadmap.csv",
    "tables/emissions_gap.csv",
    "tables/assumptions.csv",
    "figures/fleet_age.png",
    "figures/cf_age.png",
    "figures/cost_co2.png",
    "figures/fan_co2.png",
    "figures/tornado.png",
    "figures/levers.png",
    "figures/roadmap.png",
    "summary.json",
    "llm_validation.md",
]

_CENTRAL_CARBON_CASE = "eur100"
_PLOT_COUNTERFACTUALS = ("gas_ccgt", "renewables_storage", "grid_steps", "grid_nze")
_MW_PER_GW = 1_000
_TONNES_PER_MT = 1_000_000
_PP_PER_DECADE = 100 * 10

# These cached sources quote costs on the same project and scale as the cited rows.
# The two range extracts use their lower bounds, per the extraction prompt.
_LLM_COST_ROWS = {
    "epr2_edf_2025": ("epr2_programme_cost_2025_bn_eur2020", "EUR", 2020),
    "hinkley_wnn_2024": ("hpc_cost_latest_bn_gbp2015", "GBP", 2015),
    "belgium_lto_wnn_2023": ("belgium_lto_capex_bn_eur", "EUR", None),
    "vogtle_eia_2024": ("vogtle34_cost_final_bn_usd", "USD", None),
}


def _write_tables(out: Path, **tables: pd.DataFrame) -> None:
    for name, frame in tables.items():
        frame.to_csv(out / "tables" / f"{name}.csv", index=False)


def _fleet_facts(units: pd.DataFrame) -> dict:
    return {
        "units": len(units),
        "gw": units["capacity_mw"].sum() / _MW_PER_GW,
        "median_age_years": units["age"].median(),
        "share_cap_40plus_pct": 100 * dp.share_capacity_aged(units, config.LTO_START_AGE),
        "build_time_median_years": units["build_time_years"].median(),
    }


def _fleet_analysis(out: Path, gem: pd.DataFrame) -> tuple[dict, dict, dict]:
    operating, quality = dp.add_build_time(dp.add_age(dp.operating(gem)))
    aged = operating.loc[operating["age"].ge(config.LTO_START_AGE)]
    edf = dp.edf_subset(operating)
    for unit_id in operating.loc[operating["age"].ge(config.LTO_END_AGE), "unit_id"]:
        quality.add("at_or_above_lto_end_age", unit_id, "A and B use the same timeline")
    quality_rows = quality.as_frame()

    facts = {
        "operating": _fleet_facts(operating),
        "edf_fleet": _fleet_facts(edf),
        "global_40plus": _fleet_facts(aged),
    }
    _write_tables(
        out,
        fleet_summary=pd.DataFrame.from_dict(facts, orient="index")
        .rename_axis("fleet")
        .reset_index(),
        data_quality=quality_rows,
    )
    visualization.plot_fleet_age(operating, out / "figures/fleet_age.png")
    levels = {"unit": edf, "edf_fleet": edf, "global_40plus": aged}
    numbers = {
        "fleet_operating_units": facts["operating"]["units"],
        "fleet_operating_gw": facts["operating"]["gw"],
        "fleet_share_cap_40plus_pct": facts["operating"]["share_cap_40plus_pct"],
        "fleet_40plus_gw": facts["global_40plus"]["gw"],
        "fleet_40plus_units": facts["global_40plus"]["units"],
        "edf_units": facts["edf_fleet"]["units"],
        "edf_gw": facts["edf_fleet"]["gw"],
        "edf_median_age_years": facts["edf_fleet"]["median_age_years"],
        "edf_share_40plus_pct": facts["edf_fleet"]["share_cap_40plus_pct"],
        "build_time_median_years": facts["operating"]["build_time_median_years"],
    }
    return levels, numbers, quality_rows["code"].value_counts().to_dict()


def _regression(out: Path, seed: int) -> tuple[stats_cf.CFResult, int]:
    cf, excluded = stats_cf.load_cf_data(config.CF_CACHE_PATH)
    fit = stats_cf.fit_cf_age(cf, seed=seed)
    low, high = fit.age_ci95
    fields = fit.as_dict()
    del fields["age_ci95"]
    _write_tables(
        out,
        cf_regression=pd.DataFrame(
            [{**fields, "age_ci95_low": low, "age_ci95_high": high, "cf_cap": stats_cf.CF_MAX}]
        ),
        cf_cap_sensitivity=stats_cf.cap_sensitivity(cf, seed=seed),
    )
    visualization.plot_cf_age(cf, fit.intercept, fit.age_coef, out / "figures/cf_age.png")
    return fit, excluded


def _lcoe_table(params: model.Params) -> pd.DataFrame:
    note = (
        "The LTO and new-build LCOEs use different operating lifetimes and are not comparable "
        f"without the equal-horizon {config.HORIZON[0]}–{config.HORIZON[1]} scenario analysis."
    )
    costs = []
    for technology, capex, life, cf, build in (
        ("lto", params.lto_capex_per_kw, int(config.get("lto_extension_years")), params.cf_ref, 0),
        (
            "newbuild",
            params.newbuild_overnight_per_kw * params.overrun,
            params.newbuild_life,
            params.cf_new,
            params.build_years,
        ),
    ):
        lcoe = model.lcoe(
            capex,
            params.nuclear_fixed_om_per_kw_yr,
            params.nuclear_var_om_per_mwh,
            params.nuclear_fuel_per_mwh,
            params.wacc,
            life,
            cf,
            build_years=build,
        )
        costs.append(
            {"technology": technology, "lifetime_years": life, "lcoe_eur_mwh": lcoe, "note": note}
        )
    return pd.DataFrame(costs)


def _deterministic(out: Path, levels: dict, params: model.Params) -> dict[str, pd.DataFrame]:
    grid = model.results_by_level(levels, params, config.counterfactuals(), config.carbon_cases())
    unit_rows = grid["level"].eq("unit") & grid["unit_id"].notna()
    under_defaults = grid["counterfactual"].eq(config.DEFAULT_COUNTERFACTUAL) & grid[
        "carbon_case"
    ].eq(_CENTRAL_CARBON_CASE)
    _write_tables(out, scenario_grid=grid, results_by_unit=grid.loc[unit_rows & under_defaults])

    fleets = {level: grid.loc[grid["level"].eq(level)] for level in ("edf_fleet", "global_40plus")}
    edf_grid = fleets["edf_fleet"]
    plot_rows = edf_grid.loc[
        edf_grid["carbon_case"].eq(_CENTRAL_CARBON_CASE)
        & edf_grid["counterfactual"].isin(_PLOT_COUNTERFACTUALS)
    ]
    visualization.plot_cost_co2(
        plot_rows.assign(cum_emissions_mt=plot_rows["cum_emissions_t"] / _TONNES_PER_MT),
        out / "figures/cost_co2.png",
    )
    return fleets


def _deterministic_numbers(fleets: dict[str, pd.DataFrame]) -> dict:
    numbers = {}
    for level, tag in (("edf_fleet", "edf"), ("global_40plus", "global40")):
        grid = fleets[level]
        central = grid.loc[grid["carbon_case"].eq(_CENTRAL_CARBON_CASE)]
        for mix, rows in central.groupby("counterfactual", sort=False):
            by_scenario = rows.set_index("scenario")
            co2_mt = by_scenario["cum_emissions_t"] / _TONNES_PER_MT
            numbers[f"det_{tag}_co2_diff_{mix}_mt"] = co2_mt.at["A"] - co2_mt.at["B"]
            if level == "edf_fleet":
                for scenario in by_scenario.index:
                    numbers[f"det_edf_cost_{scenario}_{mix}_eur_mwh"] = by_scenario.at[
                        scenario, "cost_per_mwh"
                    ]
                    numbers[f"det_edf_co2_{scenario}_{mix}_mt"] = co2_mt.at[scenario]
    return numbers


def _wacc_high_numbers(edf: pd.DataFrame, params: model.Params) -> dict:
    wacc_high = config.A["wacc"].high
    grid = model.scenario_grid(
        edf,
        replace(params, wacc=wacc_high),
        {"grid_steps": config.counterfactuals()["grid_steps"]},
        {_CENTRAL_CARBON_CASE: params.carbon_price},
    )
    return {
        "wacc_high_pct": 100 * wacc_high,
        **{
            f"det_edf_cost_{row.scenario}_wacc_high_eur_mwh": row.cost_per_mwh
            for row in grid.itertuples(index=False)
        },
    }


def _monte_carlo(
    out: Path, edf: pd.DataFrame, n: int, seed: int, fit: stats_cf.CFResult
) -> uncertainty.MCResult:
    mc = uncertainty.run_monte_carlo(edf, n, seed, fit)
    draws = mc.draws
    if (events := getattr(mc, "events", None)) is not None:
        # Per-reactor runs retain legacy fleet-wide event columns in mc.draws.
        draws = draws.drop(columns=list(events), errors="ignore").assign(
            sampled_lto_outages=events["lto_outage"].sum(axis=1),
            sampled_lto_refusals=events["lto_fail"].sum(axis=1),
        )
    _write_tables(
        out,
        mc_summary=pd.json_normalize(mc.summary),
        mc_draws=draws.merge(mc.results, left_index=True, right_on="draw", validate="one_to_one"),
    )
    visualization.plot_fan(mc.fan, out / "figures/fan_co2.png")
    # MC tornado values are already changes relative to the base case.
    visualization.plot_tornado(mc.tornado, 0.0, out / "figures/tornado.png")
    return mc


def _mc_numbers(summary: dict) -> dict:
    nze = summary["conditional"]["by_world"]["nze"]["prob_extension_lower_co2_than_close"]
    numbers = {
        "mc_prob_extension_cheaper_pct": 100 * summary["prob_extension_cheaper"],
        "mc_prob_extension_lower_co2_pct": 100 * summary["prob_extension_lower_co2"],
        "mc_prob_ext_cheaper_than_close_pct": 100 * summary["prob_extension_cheaper_than_close"],
        "mc_prob_ext_lower_co2_than_close_pct": 100
        * summary["prob_extension_lower_co2_than_close"],
        "mc_prob_ext_lower_co2_than_close_nze_pct": 100 * nze if nze is not None else None,
        "mc_cost_A_p50_eur_mwh": summary["cost_per_mwh_A"]["p50"],
        "mc_cost_B_p50_eur_mwh": summary["cost_per_mwh_B"]["p50"],
    }
    for p in ("p5", "p50", "p95"):
        numbers[f"mc_cost_diff_{p}"] = summary["cost_diff_per_mwh"][p]
        numbers[f"mc_co2_diff_{p}"] = summary["co2_diff_mt"][p]
        numbers[f"mc_cost_diff_ac_{p}"] = summary["cost_diff_ac_per_mwh"][p]
        numbers[f"mc_co2_diff_ac_{p}"] = summary["co2_diff_ac_mt"][p]
    for metric in ("cheapest", "lowest_co2"):
        for scenario, share in summary[f"prob_{metric}"].items():
            numbers[f"mc_prob_{scenario.lower()}_{metric}_pct"] = 100 * share
    return numbers


def _consultant_tables(
    out: Path, gem: pd.DataFrame, edf: pd.DataFrame, edf_grid: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    lever_rows = levers.levers_table(edf_grid, units=edf)
    benchmark = levers.peer_benchmark(gem)
    roadmap = levers.roadmap()
    gap = levers.emissions_gap(edf_grid, units=edf)
    _write_tables(
        out,
        levers=lever_rows,
        benchmark=benchmark,
        roadmap=roadmap,
        emissions_gap=gap,
    )
    visualization.plot_levers(
        lever_rows.rename(columns={"mt_co2_2026_2040": "mt_co2", "eur_bn_2026_2040": "eur_bn"}),
        out / "figures/levers.png",
    )
    visualization.plot_roadmap(roadmap, out / "figures/roadmap.png")
    return lever_rows, benchmark, gap


def _llm_analysis(out: Path) -> dict:
    cache_path = llm_extract.DEFAULT_CACHE_PATH
    gold = pd.read_csv(cache_path.with_name("gold.csv"), dtype=str)
    verified = gold["verified"].str.strip().str.casefold().eq("yes")
    available = cache_path.is_file()
    cache = llm_extract.load_extractions(cache_path) if available else {}
    records = cache.get("records", [])
    default_model = cache.get("model") or "unknown"
    serving_models = Counter(record.get("serving_model") or default_model for record in records)
    accuracy = llm_extract.score(records, gold if available else gold.iloc[:0])
    # Sensitivity: score again with disputed gold labels replaced (gold.csv is not edited).
    disputed_path = cache_path.with_name("disputed_labels.csv")
    disputed = (
        pd.read_csv(disputed_path, dtype=str)
        if disputed_path.is_file()
        else pd.DataFrame(columns=["doc_id", "field", "alternative_value"])
    )
    alt_gold = gold.copy()
    for row in disputed.itertuples():
        mask = (alt_gold["doc_id"] == row.doc_id) & (alt_gold["field"] == row.field)
        alt_gold.loc[mask, "value"] = row.alternative_value
    alt = llm_extract.score(records, alt_gold if available else gold.iloc[:0])
    extracted = {}
    for record in records:
        target = _LLM_COST_ROWS.get(record["doc_id"])
        if target is None:
            continue
        name, currency, cost_year = target
        if record["currency"] == currency and (
            cost_year is None or record["cost_year"] == cost_year
        ):
            extracted[name] = record["cost_value"]
    _write_tables(
        out,
        assumptions=llm_extract.cross_check(
            pd.read_csv(config.ASSUMPTIONS_CSV),
            pd.DataFrame(extracted.items(), columns=["name", "llm_value"]),
        ),
    )
    by_document = {record["doc_id"]: record for record in records} if available else {}
    by_field: dict[str, dict[str, int]] = {}
    for doc_id, field, value in gold.loc[verified, ["doc_id", "field", "value"]].itertuples(
        index=False, name=None
    ):
        if not available:
            break
        record = by_document.get(doc_id, {})
        hit = field in record and llm_extract.field_matches(
            field, None if pd.isna(value) else value, record[field]
        )
        counts = by_field.setdefault(field, {"k": 0, "n": 0})
        counts["k"] += int(hit)
        counts["n"] += 1
    status = "scored" if accuracy.n else "insufficient_verified_data"
    return {
        "status": status if available else "pending",
        "n_gold_rows": len(gold),
        "n_verified": int(verified.sum()),
        "n_rejected": int(gold["verified"].str.strip().str.casefold().eq("no").sum()),
        "by_field": by_field,
        # A disputed-label score exists only when labels are disputed and fields are scored.
        "disputed": (
            {"n": len(disputed), "k": alt.k, "ci95": list(alt.ci95)}
            if len(disputed) and accuracy.n
            else {"n": len(disputed), "k": None, "ci95": None}
        ),
        "n_records": len(records),
        "n_invalid": len(cache.get("invalid", [])),
        "serving_models": dict(serving_models),
        "accuracy": accuracy.as_dict(),
    }


_FIRST_SCORING = pd.read_csv(config.ROOT / "data/llm/scoring_history.csv", dtype=str).iloc[0]


def _llm_numbers(llm: dict) -> dict:
    accuracy = llm["accuracy"]
    k, n = accuracy["k"], accuracy["n"]
    low, high = accuracy["ci95"]
    by_field = llm["by_field"]
    zero_counts = {"k": 0, "n": 0}
    cost = by_field.get("cost_value", zero_counts)
    end_date = by_field.get("end_date", zero_counts)
    k_excl_end_date = k - end_date["k"]
    n_excl_end_date = n - end_date["n"]
    raw = accuracy["raw_accuracy"]
    has_disputed = bool(n) and llm["disputed"]["n"] > 0
    return {
        "llm_accuracy_pct": 100 * raw if raw is not None else None,
        "llm_scored": int(bool(n)),
        # First scoring, before the blind end_date re-check (data/llm/scoring_history.csv).
        "llm_first_k": int(_FIRST_SCORING["k"]),
        "llm_first_n": int(_FIRST_SCORING["n"]),
        "llm_n_disputed": llm["disputed"]["n"],
        "llm_has_disputed": int(has_disputed),
        # Sensitivity only exists when something is scored and a label is disputed.
        "llm_k_if_disputed_changed": llm["disputed"]["k"] if has_disputed else None,
        "llm_ci_low_if_disputed_changed_pct": (
            100 * llm["disputed"]["ci95"][0] if has_disputed else None
        ),
        "llm_ci_high_if_disputed_changed_pct": (
            100 * llm["disputed"]["ci95"][1] if has_disputed else None
        ),
        "llm_n_scored": n,
        "llm_k_correct": k,
        # With nothing scored the interval is the prior alone, so it is not published.
        "llm_ci_low_pct": 100 * low if n else None,
        "llm_ci_high_pct": 100 * high if n else None,
        "llm_n_valid": llm["n_records"],
        "llm_n_verified": llm["n_verified"],
        "llm_n_records": llm["n_records"] + llm["n_invalid"],
        "llm_n_rejected": llm["n_rejected"],
        "llm_cost_k": cost["k"],
        "llm_cost_n": cost["n"],
        "llm_k_excl_end_date": k_excl_end_date,
        "llm_n_excl_end_date": n_excl_end_date,
        "llm_accuracy_excl_end_date_pct": (
            100 * (k_excl_end_date / n_excl_end_date) if n_excl_end_date else None
        ),
    }


def _by_field_table(llm: dict) -> str:
    if not llm["by_field"]:
        return ""
    rows = "".join(
        f"| {field} | {v['k']} | {v['n']} |\n" for field, v in sorted(llm["by_field"].items())
    )
    return (
        f"Rows rejected by the review (`verified=no`, not scored): {llm['n_rejected']}.\n\n"
        "| Field | Matches | Scored |\n|---|---:|---:|\n" + rows + "\n"
    )


def _llm_validation(llm: dict) -> str:
    accuracy = llm["accuracy"]
    low, high = accuracy["ci95"]
    raw = accuracy["raw_accuracy"]
    measured = (
        f"{raw:.1%} ({accuracy['k']} matches across {accuracy['n']} scored fields)"
        if raw is not None
        else "not scored (zero scored fields)"
    )
    models = report.format_serving_models(llm["serving_models"])
    provenance = (
        f"- Cached valid records were served by {models}.\n"
        if models
        else "- No serving model was recorded.\n"
    )
    pending = ""
    if llm["status"] == "pending":
        pending = (
            "No cached extractions. To create them with local Ollama, run "
            "`python -m src.llm_extract --refresh`, then rerun the analysis.\n\n"
        )
    return (
        "# LLM extraction validation\n\n"
        "The extraction prompt asks for one schema-validated record per source document. "
        "The offline analysis reads cached records and reports cached validation failures. "
        "The assumptions table shows selected extracted values alongside cited inputs. "
        "The model always uses the cited inputs.\n\n"
        "Accuracy is scored by document and field on verified gold rows only. The gold labels "
        "were initially drafted and cross-checked with AI assistance: Claude drafted each label "
        "from the source text, and a separate Claude session checked it against its quote and "
        "source without seeing the extractions. The project team then manually reviewed and "
        "confirmed the labels against the sources and extraction definitions. A cost must "
        f"be within {llm_extract.COST_REL_TOLERANCE:.0%} of the gold value. "
        f"Dates and cost years must be within {llm_extract.YEAR_TOLERANCE} year. Text must match "
        "after case and whitespace normalization. Blank gold values match explicit null values. "
        "Missing records or fields count as misses.\n\n"
        f"**Status** {llm['status']}.\n\n" + pending + f"- Gold rows: {llm['n_gold_rows']}\n"
        f"- Gold rows verified yes (AI cross-check, confirmed by the project team): "
        f"{llm['n_verified']}\n"
        f"- Cached records: {llm['n_records']} valid, {llm['n_invalid']} invalid\n"
        f"{provenance}"
        f"- Overall field-match accuracy: {measured}\n"
        f"- Beta(1,1) update: mean {accuracy['mean']:.1%}, "
        f"95% credible interval {low:.1%}–{high:.1%}."
        + (" With zero scored fields this is the prior interval." if not accuracy["n"] else "")
        + "\n\n"
        + _by_field_table(llm)
        + f"The first scoring ({_FIRST_SCORING['k']} of {_FIRST_SCORING['n']}) used end dates "
        "that marked the end of extended operation, not the prompt's programme or "
        "construction end; those gold rows were corrected blind to the model's answers "
        "(`data/llm/scoring_history.csv`).\n\n"
        + (
            f"Disputed gold labels (`data/llm/disputed_labels.csv`): {llm['disputed']['n']}. "
            f"With them changed, {llm['disputed']['k']} of {accuracy['n']} fields match. "
            "The project team reviewed each disputed label and kept the current value with its "
            "ambiguity disclosed; the alternative score is reported as a sensitivity.\n\n"
            if llm["disputed"]["n"] and accuracy["n"]
            else ""
        )
        + "The automated tests check that the published scores recompute from the committed "
        "gold set and extraction cache, and that every gold quote appears in its source "
        "extract. They do not check the original publications; that was the project team's "
        "manual review. To re-check a label, open `data/llm/gold.csv` and the matching "
        "document extract in `data/llm/sources/`, and compare the quoted evidence with the "
        "field value and its currency, price year, scope, or dates as applicable.\n"
    )


def _json_values(value):
    """Round float values for publication and encode missing measurements as JSON null."""
    if isinstance(value, dict):
        return {key: _json_values(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_json_values(item) for item in value]
    if isinstance(value, float):
        return float(f"{value:.6g}") if math.isfinite(value) else None
    return value


def _write_reports(out: Path, summary: dict, quick: bool) -> None:
    validation = _llm_validation(summary["llm"])
    artifacts = {
        out / "summary.json": json.dumps(summary, indent=2, sort_keys=True, allow_nan=False) + "\n",
        out / "llm_validation.md": validation,
    }
    if not quick:
        artifacts[config.ROOT / "docs/llm_validation.md"] = validation
    for path, content in artifacts.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    if not quick:
        report.update_readme(config.ROOT / "README.md", summary)


def main(argv: list[str] | None = None) -> Path:
    """Run the offline pipeline and return the directory containing its outputs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=config.SEED, help="Random seed")
    parser.add_argument("--n-sims", type=int, default=config.N_SIMS, help="Monte Carlo draw count")
    parser.add_argument(
        "--quick", action="store_true", help="Use the quick draw count and output dir"
    )
    args = parser.parse_args(argv)
    n = config.N_SIMS_QUICK if args.quick else args.n_sims
    if n < 1:
        parser.error("--n-sims must be positive")
    if args.seed < 0:
        parser.error("--seed must be nonnegative")
    out = config.OUTPUTS / "quick" if args.quick else config.OUTPUTS
    (out / "tables").mkdir(parents=True, exist_ok=True)

    gem = dp.load_gem(config.GEM_PATH)
    levels, numbers, quality = _fleet_analysis(out, gem)
    edf = levels["edf_fleet"]
    fit, quality["cf_rows_outside_valid_range"] = _regression(out, args.seed)
    params = config.default_params(carbon_case=_CENTRAL_CARBON_CASE)
    fleets = _deterministic(out, levels, params)
    lcoe = _lcoe_table(params)
    _write_tables(out, lcoe=lcoe)
    mc = _monte_carlo(out, edf, n, args.seed, fit)
    lever_rows, benchmark, gap = _consultant_tables(out, gem, edf, fleets["edf_fleet"])
    llm = _llm_analysis(out)

    low, high = fit.age_ci95
    numbers.update(
        _deterministic_numbers(fleets)
        | _wacc_high_numbers(edf, params)
        | _mc_numbers(mc.summary)
        | _llm_numbers(llm)
        | {
            f"lcoe_{row.technology}_{row.lifetime_years}y_eur_mwh": row.lcoe_eur_mwh
            for row in lcoe.itertuples(index=False)
        }
        | {
            "cf_age_coef_per_decade_pp": fit.age_coef * _PP_PER_DECADE,
            "cf_age_ci_low_per_decade_pp": low * _PP_PER_DECADE,
            "cf_age_ci_high_per_decade_pp": high * _PP_PER_DECADE,
            "cf_cv_r2": fit.cv_r2,
            "cf_cv_r2_baseline": fit.cv_r2_baseline,
            "cf_n_reactors": fit.n_reactors,
            "cf_n_obs": fit.n_obs,
            # Simple sum of lever estimates before accounting for potential overlap.
            "levers_total_mt": lever_rows["mt_co2_2026_2040"].sum(),
            "wacc_pct": 100 * params.wacc,
            "seed": args.seed,
            "n_sims": n,
        }
    )
    gap_a = gap.loc[gap["scenario"].eq("A")].set_index("year")["gap_mt"]
    for year in (2040, 2050):
        numbers[f"gap_A_{year}_mt"] = gap_a.at[year]
    for i, row in enumerate(lever_rows.itertuples(), start=1):
        numbers[f"lever{i}_mt"] = row.mt_co2_2026_2040
        numbers[f"lever{i}_bn"] = row.eur_bn_2026_2040
    summary = _json_values(
        {
            "run": {"seed": args.seed, "n_sims": n, "quick": args.quick, "horizon": config.HORIZON},
            "numbers": numbers,
            "deterministic": {level: grid.to_dict("records") for level, grid in fleets.items()},
            "monte_carlo": mc.summary,
            "cf_regression": fit.as_dict(),
            "llm": llm,
            "levers": lever_rows.to_dict("records"),
            "benchmark": benchmark.to_dict("records"),
            "data_quality": quality,
        }
    )
    _write_reports(out, summary, args.quick)
    return out


if __name__ == "__main__":
    main()
