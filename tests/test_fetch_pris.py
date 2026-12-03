"""AC1.6: capacity-factor adapter writes a cached CSV; tests never use the network."""

from pathlib import Path

import pandas as pd
import pytest

from src import config, fetch_pris, stats_cf
from src import data_processing as dp

ROOT = Path(__file__).resolve().parents[1]
EIA_DIR = ROOT / "data/raw/eia"
CACHE_COLUMNS = [
    "reactor",
    "gem_unit_id",
    "year",
    "start_year",
    "age",
    "capacity_mw_net",
    "generation_mwh",
    "cf",
    "source",
]


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    import requests

    def boom(*a, **k):
        raise AssertionError("network must not be used in tests")

    monkeypatch.setattr(requests, "get", boom)
    monkeypatch.setattr(requests.Session, "get", boom)


def test_parse_pris_manual_export_fixture():
    df = fetch_pris.parse_pris_export(ROOT / "tests/fixtures/pris_export_sample.csv")
    assert list(df.columns[:3]) == ["reactor", "year", "cf"]
    assert len(df) == 4  # "n/a" row dropped
    assert df["cf"].between(0, 1).all()
    assert df.loc[df["year"] == 2021, "cf"].iloc[0] == pytest.approx(0.712)


@pytest.mark.parametrize("year", [2003, 2011, 2012, 2025])
def test_parse_eia_file_old_and_new_formats(year):
    df = fetch_pris.parse_eia_file(fetch_pris.eia_path(EIA_DIR, year), year)
    assert {"plant", "unit", "year", "capacity_mw_net", "generation_mwh"} <= set(df.columns)
    assert 90 <= len(df) <= 110
    assert (df["year"] == year).all()
    assert df["capacity_mw_net"].between(400, 1500).all()
    assert df["generation_mwh"].sum() > 7.0e8  # US nuclear ~ 0.75-0.8 PWh / yr


def test_build_cf_cache_from_committed_files():
    df, report = fetch_pris.build_cf_cache(EIA_DIR, dp.load_gem())
    assert list(df.columns) == CACHE_COLUMNS
    assert df["year"].between(2003, 2025).all()
    assert df["reactor"].nunique() >= 90
    assert len(df) >= 1800
    assert report["match_rate"] >= 0.9
    assert (df["age"] == df["year"] - df["start_year"]).all()
    assert df["cf"].median() == pytest.approx(0.91, abs=0.04)
    assert (df["source"] == "eia").all()


def test_committed_cache_is_consistent_and_loads():
    cached = pd.read_csv(config.CF_CACHE_PATH)
    assert list(cached.columns) == CACHE_COLUMNS
    df, dropped = stats_cf.load_cf_data(config.CF_CACHE_PATH)
    assert len(df) > 1500 and dropped < 0.05 * len(cached)


def test_download_uses_eia_urls_without_real_network(tmp_path):
    calls = []

    class FakeResponse:
        status_code = 200
        content = b"x"

        def raise_for_status(self):
            pass

    class FakeSession:
        def get(self, url, timeout):
            calls.append(url)
            return FakeResponse()

    paths = fetch_pris.download_eia([2010, 2024], tmp_path, session=FakeSession())
    assert any(u.endswith("usreact10.xls") for u in calls)
    assert any(u.endswith("usreact24.xlsx") for u in calls)
    assert all(p.exists() for p in paths)
