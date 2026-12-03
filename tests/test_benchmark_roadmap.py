"""AC5.2, AC5.3: peer benchmark and roadmap."""

import pytest

from src import data_processing as dp
from src import levers


@pytest.fixture(scope="module")
def bench():
    return levers.peer_benchmark(dp.load_gem()).set_index("country")


def test_ac5_2_countries_and_columns(bench):
    assert set(bench.index) == {"France", "United States", "Belgium", "Germany"}
    for col in [
        "n_operating",
        "capacity_gw",
        "median_age",
        "share_capacity_40plus",
        "lto_status",
        "retired_since_2011",
        "closure_co2_mt_per_yr",
        "source_key",
    ]:
        assert col in bench.columns


def test_benchmark_numbers_from_gem(bench):
    assert bench.loc["France", "n_operating"] == 57
    assert bench.loc["France", "capacity_gw"] == pytest.approx(65.69, rel=0.005)
    assert bench.loc["Germany", "n_operating"] == 0
    assert bench.loc["Germany", "retired_since_2011"] > 0
    assert bench.loc["Germany", "closure_co2_mt_per_yr"] > 0
    assert 0 <= bench.loc["United States", "share_capacity_40plus"] <= 1


def test_ac5_3_roadmap():
    rm = levers.roadmap()
    assert {"phase", "action", "start", "end"} <= set(rm.columns)
    assert set(rm["phase"]) == {"short_term_2026_2035", "mid_term_2035_2050"}
    short = rm[rm["phase"] == "short_term_2026_2035"]
    mid = rm[rm["phase"] == "mid_term_2035_2050"]
    assert short["start"].min() >= 2026 and short["end"].max() <= 2035
    assert mid["start"].min() >= 2035 and mid["end"].max() <= 2050
    assert len(rm) >= 6
