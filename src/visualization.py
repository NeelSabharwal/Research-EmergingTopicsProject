"""Publication figures for the fleet, scenario and uncertainty results."""

from pathlib import Path

import matplotlib
import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from matplotlib.figure import Figure

matplotlib.use("Agg")

PALETTE = [
    "#E69F00",
    "#56B4E9",
    "#009E73",
    "#F0E442",
    "#0072B2",
    "#D55E00",
    "#CC79A7",
    "#000000",
]
SCENARIO_COLOURS = dict(zip("ABC", PALETTE[:3], strict=True))
SCENARIO_LABELS = {"A": "A Extend", "B": "B Replace now", "C": "C Close"}
DRIVER_LABELS = {
    "overrun": "New-build cost overrun",
    "wacc": "WACC",
    "newbuild_overnight_per_kw": "New-build overnight cost",
    "build_years": "New-build construction time",
    "lto_capex_per_kw": "LTO capex",
    "counterfactual": "Replacement mix",
    "carbon_price": "Carbon price",
    "p_lto_review_fail": "LTO refusal probability",
    "cf_extended": "Capacity factor after 40",
}
FIGSIZE = (3.5, 2.6)
FIGSIZE_WIDE = (7.2, 3.0)
DPI = 300

_STYLE = {"font.size": 8, "axes.labelsize": 9, "legend.fontsize": 8}


def _save(figure: Figure, path: str | Path) -> Path:
    try:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        figure.savefig(path, dpi=DPI, bbox_inches="tight")
    finally:
        plt.close(figure)
    return path


@matplotlib.rc_context(_STYLE)
def fan_figure(df: pd.DataFrame) -> Figure:
    """Show cumulative emissions and their central 90% interval by scenario."""
    fig, ax = plt.subplots(figsize=FIGSIZE, layout="constrained")
    for scenario, colour in SCENARIO_COLOURS.items():
        rows = df.loc[df["scenario"] == scenario].sort_values("year")
        if rows.empty:
            continue
        years = rows["year"].to_numpy()
        ax.fill_between(
            years, rows["p5"].to_numpy(), rows["p95"].to_numpy(), color=colour, alpha=0.2
        )
        ax.plot(years, rows["p50"], color=colour, label=SCENARIO_LABELS[scenario])
    ax.set(xlabel="Year", ylabel="Cumulative CO₂ (Mt)", xlim=(2026, 2060))
    ax.set_xticks(range(2026, 2061, 8))
    if ax.lines:
        ax.legend(frameon=False)
    return fig


def plot_fan(fan_df: pd.DataFrame, path: str | Path) -> Path:
    return _save(fan_figure(fan_df), path)


@matplotlib.rc_context(_STYLE)
def tornado_figure(df: pd.DataFrame, base: float) -> Figure:
    """Plot each driver's range relative to the base A − B cost difference."""
    low = df[["low", "high"]].min(axis=1) - base
    high = df[["low", "high"]].max(axis=1) - base
    order = np.argsort((high - low).to_numpy(), kind="stable")
    low = low.to_numpy()[order]
    high = high.to_numpy()[order]
    split = np.clip(0, low, high)
    positions = np.arange(len(order))

    fig, ax = plt.subplots(
        figsize=(FIGSIZE[0], max(FIGSIZE[1], 0.22 * len(order) + 0.7)), layout="constrained"
    )
    ax.barh(positions, split - low, left=low, color=PALETTE[1], label="Favours extension")
    ax.barh(positions, high - split, left=split, color=PALETTE[0], label="Favours replacement")
    ax.axvline(0, color=PALETTE[-1], linewidth=0.8)
    labels = df["driver"].iloc[order].map(lambda d: DRIVER_LABELS.get(d, d.replace("_", " ")))
    ax.set_yticks(positions, labels)
    ax.legend(frameon=False, loc="lower left", fontsize=7)
    ax.set_xlabel("Change in A − B cost (€/MWh)")
    return fig


def plot_tornado(df: pd.DataFrame, base: float, path: str | Path) -> Path:
    return _save(tornado_figure(df, base), path)


@matplotlib.rc_context(_STYLE)
def fleet_age_figure(df: pd.DataFrame) -> Figure:
    """Sum reactor capacity at each age and highlight ages of 40 years or more."""
    capacity_gw = df.groupby("age")["capacity_mw"].sum() / 1_000
    colours = np.where(capacity_gw.index >= 40, PALETTE[0], PALETTE[1])

    fig, ax = plt.subplots(figsize=FIGSIZE, layout="constrained")
    ax.bar(capacity_gw.index, capacity_gw, color=colours)
    ax.set(xlabel="Reactor age (years)", ylabel="Capacity (GW)")
    return fig


def plot_fleet_age(df: pd.DataFrame, path: str | Path) -> Path:
    return _save(fleet_age_figure(df), path)


@matplotlib.rc_context(_STYLE)
def cost_co2_figure(df: pd.DataFrame) -> Figure:
    """Compare scenario costs and emissions within each counterfactual."""
    fig, axes = plt.subplots(1, 2, figsize=FIGSIZE_WIDE, layout="constrained")
    counterfactuals = pd.Index(df["counterfactual"].unique())
    positions = np.arange(len(counterfactuals))
    width = 0.24
    for ax, column, label in zip(
        axes,
        ("cost_per_mwh", "cum_emissions_mt"),
        ("Cost (€/MWh)", "Cumulative CO₂ (Mt)"),
        strict=True,
    ):
        for index, (scenario, colour) in enumerate(SCENARIO_COLOURS.items()):
            rows = df.loc[df["scenario"] == scenario]
            if rows.empty:
                continue
            centres = counterfactuals.get_indexer(rows["counterfactual"])
            ax.bar(
                centres + (index - 1) * width,
                rows[column],
                width,
                color=colour,
                label=SCENARIO_LABELS[scenario],
            )
        ax.set_xticks(positions, counterfactuals.str.replace("_", " "), rotation=25, ha="right")
        ax.set(xlabel="Counterfactual", ylabel=label)
    if axes[0].containers:
        fig.legend(*axes[0].get_legend_handles_labels(), loc="outside upper center", ncols=3)
    return fig


def plot_cost_co2(df: pd.DataFrame, path: str | Path) -> Path:
    return _save(cost_co2_figure(df), path)


@matplotlib.rc_context(_STYLE)
def cf_age_figure(df: pd.DataFrame, intercept: float, slope: float) -> Figure:
    """Show observed capacity factors and a linear fit supplied in fraction units."""
    fig, ax = plt.subplots(figsize=FIGSIZE, layout="constrained")
    ax.scatter(df["age"], 100 * df["cf"], s=8, alpha=0.25, color=PALETTE[4], linewidths=0)
    if not df["age"].dropna().empty:
        ages = np.array([df["age"].min(), df["age"].max()])
        ax.plot(ages, 100 * (intercept + slope * ages), color=PALETTE[5])
    ax.set(xlabel="Reactor age (years)", ylabel="Capacity factor (%)")
    return fig


def plot_cf_age(df: pd.DataFrame, intercept: float, slope: float, path: str | Path) -> Path:
    return _save(cf_age_figure(df, intercept, slope), path)


@matplotlib.rc_context(_STYLE)
def roadmap_figure(df: pd.DataFrame) -> Figure:
    """Show action intervals in calendar years, with colours assigned by phase."""
    phases, _ = pd.factorize(df["phase"])
    colours = [PALETTE[phase % len(PALETTE)] for phase in phases]
    positions = np.arange(len(df))

    fig, ax = plt.subplots(figsize=FIGSIZE_WIDE, layout="constrained")
    ax.barh(positions, df["end"] - df["start"], left=df["start"], color=colours)
    ax.set_yticks(positions, df["phase"].astype(str) + " · " + df["action"])
    ax.invert_yaxis()
    ax.set_xlabel("Year")
    ax.xaxis.get_major_locator().set_params(integer=True)
    return fig


def plot_roadmap(df: pd.DataFrame, path: str | Path) -> Path:
    return _save(roadmap_figure(df), path)


@matplotlib.rc_context(_STYLE)
def levers_figure(df: pd.DataFrame) -> Figure:
    """Compare the CO₂ and financial impacts of decarbonisation levers."""
    fig, (co2_ax, cost_ax) = plt.subplots(
        1, 2, sharey=True, figsize=FIGSIZE_WIDE, layout="constrained"
    )
    positions = np.arange(len(df))
    co2_ax.barh(positions, df["mt_co2"], color=PALETTE[2])
    cost_ax.barh(positions, df["eur_bn"], color=PALETTE[0])
    co2_ax.set_yticks(positions, df["lever"])
    co2_ax.invert_yaxis()
    co2_ax.set_xlabel("CO₂ impact (Mt)")
    cost_ax.set_xlabel("Financial impact (€ billion)")
    return fig


def plot_levers(df: pd.DataFrame, path: str | Path) -> Path:
    return _save(levers_figure(df), path)
