"""AC1.2–AC1.5: GEM loading, age, EDF subset, build time (critical)."""

import pandas as pd
import pytest

from src import data_processing as dp


@pytest.fixture(scope="module")
def gem():
    return dp.load_gem()


@pytest.fixture(scope="module")
def op(gem):
    return dp.add_age(dp.operating(gem), ref_year=2026)


def test_load_gem_one_row_per_unit(gem):
    assert gem["unit_id"].is_unique
    for col in [
        "unit_id",
        "country",
        "project",
        "unit",
        "capacity_mw",
        "status",
        "start_year",
        "construction_start",
        "grid_connection",
        "owner",
        "reactor_type",
    ]:
        assert col in gem.columns, col


def test_ac1_2_operating_units_and_capacity(op):
    assert len(op) == 424
    assert op["capacity_mw"].sum() / 1000 == pytest.approx(407.8, rel=0.005)


def test_ac1_3_age_definition_and_share_aged_40(op):
    assert (op["age"] == 2026 - op["start_year"]).all()
    share = dp.share_capacity_aged(op, min_age=40)
    assert 0.40 <= share <= 0.48


def test_ac1_4_edf_subset(gem):
    edf = dp.edf_subset(gem)
    assert len(edf) == 57
    assert (edf["country"] == "France").all()
    assert edf["owner"].str.contains("Electricité de France", regex=False).all()
    assert (edf["status"] == "operating").all()
    assert edf["capacity_mw"].sum() == pytest.approx(65_690, rel=0.005)


def test_ac1_5_build_time_only_where_both_dates_and_logged():
    df = pd.DataFrame(
        {
            "unit_id": ["a", "b", "c", "d", "e"],
            "construction_start": pd.to_datetime(
                ["2000-01-01", None, "2010-01-01", "1950-01-01", "2005-01-01"]
            ),
            "grid_connection": pd.to_datetime(
                ["2006-01-01", "2001-01-01", "2005-01-01", "1999-01-01", None]
            ),
        }
    )
    out, log = dp.add_build_time(df)
    bt = out.set_index("unit_id")["build_time_years"]
    assert bt["a"] == pytest.approx(6.0, abs=0.01)
    assert pd.isna(bt["b"]) and pd.isna(bt["e"])  # missing a date
    assert pd.isna(bt["c"])  # negative -> dropped
    assert pd.isna(bt["d"])  # > 40 years -> dropped
    assert log.count("build_time_missing_dates") == 2
    assert log.count("build_time_negative") == 1
    assert log.count("build_time_over_40y") == 1


def test_build_time_on_real_data_is_plausible(op):
    out, log = dp.add_build_time(op)
    bt = out["build_time_years"].dropna()
    assert len(bt) > 300
    assert bt.between(0, 40).all()
    assert 4 <= bt.median() <= 10
    assert isinstance(log.as_frame(), pd.DataFrame)
