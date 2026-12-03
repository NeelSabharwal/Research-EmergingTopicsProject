"""AC3.3 + figure rules: every plot_* writes a 300-dpi PNG with labelled axes."""

import matplotlib

matplotlib.use("Agg")

import numpy as np
import pandas as pd
import pytest
from PIL import Image

from src import visualization as viz


def dpi_of(path):
    with Image.open(path) as im:
        return round(im.info["dpi"][0])


@pytest.fixture
def fan_df():
    rows = []
    for scen, slope in [("A", 0.2), ("B", 0.5), ("C", 1.0)]:
        for i, year in enumerate(range(2026, 2061)):
            p50 = slope * i
            rows.append(dict(scenario=scen, year=year, p5=0.8 * p50, p50=p50, p95=1.2 * p50 + 0.1))
    return pd.DataFrame(rows)


def test_palette_is_colour_blind_safe_okabe_ito():
    assert viz.PALETTE[:3] == ["#E69F00", "#56B4E9", "#009E73"]


def test_fan_chart(tmp_path, fan_df):
    out = viz.plot_fan(fan_df, tmp_path / "fan.png")
    assert out.exists() and dpi_of(out) == 300


def test_tornado(tmp_path):
    df = pd.DataFrame(
        {"driver": ["wacc", "overrun", "build_years"], "low": [-5, -3, -1], "high": [6, 2, 1.5]}
    )
    out = viz.plot_tornado(df, base=0.0, path=tmp_path / "tornado.png")
    assert out.exists() and dpi_of(out) == 300


def test_fleet_age(tmp_path):
    rng = np.random.default_rng(0)
    df = pd.DataFrame({"age": rng.integers(0, 60, 200), "capacity_mw": rng.uniform(500, 1500, 200)})
    out = viz.plot_fleet_age(df, tmp_path / "age.png")
    assert out.exists() and dpi_of(out) == 300


def test_cost_co2_bars(tmp_path):
    df = pd.DataFrame(
        {
            "scenario": ["A", "B", "C"] * 2,
            "counterfactual": ["gas_ccgt"] * 3 + ["grid_steps"] * 3,
            "cost_per_mwh": [60, 70, 80, 55, 65, 50],
            "cum_emissions_mt": [5, 30, 90, 4, 10, 20],
        }
    )
    out = viz.plot_cost_co2(df, tmp_path / "costco2.png")
    assert out.exists() and dpi_of(out) == 300


def test_cf_age(tmp_path):
    rng = np.random.default_rng(1)
    df = pd.DataFrame({"age": rng.uniform(0, 50, 300), "cf": rng.uniform(0.5, 0.95, 300)})
    out = viz.plot_cf_age(df, intercept=0.85, slope=-0.002, path=tmp_path / "cf.png")
    assert out.exists() and dpi_of(out) == 300


def test_axes_are_labelled(tmp_path, fan_df):
    fig = viz.fan_figure(fan_df)
    ax = fig.axes[0]
    assert ax.get_xlabel() and ax.get_ylabel()
    assert "(" in ax.get_ylabel()  # unit in brackets, e.g. "Cumulative CO2 (Mt)"
