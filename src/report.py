"""Format published numbers and regenerate the README findings block from the summary."""

from pathlib import Path

_SUFFIX_DECIMALS = {
    "_pct": 0,
    "_gw": 1,
    "_mt": 1,
    "_eur_mwh": 1,
    "_bn": 1,
    "_years": 1,
    "_p5": 1,
    "_p50": 1,
    "_p95": 1,
    "_pp": 2,
    "_r2": 3,
    "_units": 0,
    "_n": 0,
    "_reactors": 0,
    "_obs": 0,
}
_INTEGER_KEYS = {"seed", "n_sims"}
_FINDINGS_START = "<!-- findings:start -->"
_FINDINGS_END = "<!-- findings:end -->"


def fmt(key: str, value: float | int | None) -> str:
    """Apply the shared display precision without digit grouping."""
    if value is None:
        return "not scored" if key.startswith("llm_") else "N/A"
    if isinstance(value, int):
        return str(value)
    if key in _INTEGER_KEYS:
        return f"{value:.0f}"
    decimals = next(
        (places for suffix, places in _SUFFIX_DECIMALS.items() if key.endswith(suffix)), 2
    )
    return f"{value:.{decimals}f}"


def findings_markdown(summary: dict) -> str:
    """Build the README's headline findings using the same display precision."""

    def number(key: str) -> str:
        return fmt(key, summary["numbers"][key])

    def percentiles(metric: str) -> str:
        return " / ".join(number(f"mc_{metric}_{p}") for p in ("p5", "p50", "p95"))

    run = summary["run"]
    start, end = run["horizon"]
    return (
        f"- The global fleet has {number('fleet_operating_units')} operating reactors "
        f"and {number('fleet_operating_gw')} GW of capacity. "
        "Reactors aged 40 or more account for "
        f"{number('fleet_share_cap_40plus_pct')}% of capacity.\n"
        f"- EDF operates {number('edf_units')} reactors with {number('edf_gw')} GW of capacity. "
        f"The median age is {number('edf_median_age_years')} years.\n"
        f"- Over {start}–{end}, EDF's extension cost difference is "
        f"{percentiles('cost_diff')} €/MWh (A−B, P5 / P50 / P95). "
        f"Extension is cheaper in about {number('mc_prob_extension_cheaper_pct')}% of draws.\n"
        f"- Extension's cumulative CO₂ difference is {percentiles('co2_diff')} Mt "
        f"(A−B, P5 / P50 / P95). Emissions are lower with extension in "
        f"{number('mc_prob_extension_lower_co2_pct')}% of draws "
        f"(seed {fmt('seed', run['seed'])}, "
        f"{fmt('n_sims', run['n_sims'])} draws for both comparisons).\n"
        f"- Compared with closure, extension's cost difference is "
        f"{percentiles('cost_diff_ac')} €/MWh (A−C, P5 / P50 / P95). "
        f"Extension is cheaper in {number('mc_prob_ext_cheaper_than_close_pct')}% of draws "
        f"and has lower emissions in {number('mc_prob_ext_lower_co2_than_close_pct')}% of draws.\n"
        f"- EDF's deterministic A−B emissions difference is "
        f"{number('det_edf_co2_diff_gas_ccgt_mt')} Mt with gas CCGT, "
        f"{number('det_edf_co2_diff_renewables_storage_mt')} Mt with renewables and storage, "
        f"and {number('det_edf_co2_diff_grid_steps_mt')} Mt with grid STEPS.\n"
        f"- In the US capacity-factor data, the estimated age slope is "
        f"{number('cf_age_coef_per_decade_pp')} percentage points per decade "
        f"(95% interval {number('cf_age_ci_low_per_decade_pp')} to "
        f"{number('cf_age_ci_high_per_decade_pp')}).\n"
    ) + _llm_finding(summary, number)


def format_serving_models(serving_models: dict[str, int]) -> str:
    """List the reported serving models with their valid record counts."""
    models = [
        f"{model} ({count} {'record' if count == 1 else 'records'})"
        for model, count in sorted(serving_models.items(), key=lambda item: (-item[1], item[0]))
    ]
    if len(models) <= 2:
        return " and ".join(models)
    return ", ".join(models[:-1]) + f", and {models[-1]}"


def _disputed_sentence(numbers: dict, number) -> str:
    if numbers.get("llm_k_if_disputed_changed") is None:
        return ""
    return (
        f" With the {number('llm_n_disputed')} disputed gold label(s) changed, "
        f"{number('llm_k_if_disputed_changed')} of {number('llm_n_scored')} match (95% credible "
        f"interval {number('llm_ci_low_if_disputed_changed_pct')}–"
        f"{number('llm_ci_high_if_disputed_changed_pct')}%)."
    )


def _llm_finding(summary: dict, number) -> str:
    numbers = summary["numbers"]
    llm = summary["llm"]
    models = format_serving_models(llm["serving_models"])
    provenance = f" Cached valid records were served by {models}." if models else ""
    if numbers["llm_accuracy_pct"] is None:
        reason = (
            "there is no extraction cache"
            if llm["status"] == "pending"
            else ("there are no verified gold rows")
        )
        return f"- LLM overall field-match accuracy is not scored because {reason}.{provenance}\n"
    return (
        f"- LLM overall field-match accuracy against the existing gold labels was "
        f"{number('llm_accuracy_pct')}% "
        f"({number('llm_k_correct')} of {number('llm_n_scored')} verified gold fields matched, "
        f"95% credible interval {number('llm_ci_low_pct')}–{number('llm_ci_high_pct')}%)."
        f"{provenance} Numeric cost values matched {number('llm_cost_k')} of "
        f"{number('llm_cost_n')} verified gold values.{_disputed_sentence(numbers, number)} "
        "The gold labels were drafted and cross-checked with AI assistance (Claude), then "
        "manually reviewed and confirmed by the project team against the sources and "
        "extraction definitions. Extracted values never replace cited inputs.\n"
    )


def update_readme(readme_path: Path, summary: dict) -> None:
    """Replace the findings block when both markers are present."""
    if not readme_path.is_file():
        return
    with readme_path.open(encoding="utf-8", newline="") as handle:
        original = handle.read()
    before, start, rest = original.partition(_FINDINGS_START)
    _, end, after = rest.partition(_FINDINGS_END)
    if start and end:
        newline = "\r\n" if "\r\n" in original else "\n"
        findings = findings_markdown(summary).strip().replace("\n", newline)
        updated = before + start + newline + findings + newline + end + after
        if updated != original:
            with readme_path.open("w", encoding="utf-8", newline="") as handle:
                handle.write(updated)
