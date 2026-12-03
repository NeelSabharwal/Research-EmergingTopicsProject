"""AC1.1: every assumption cites a source documented (URL + access date) in docs/research.md."""

import re
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
CSV = ROOT / "data/raw/assumptions_sources.csv"
RESEARCH = ROOT / "docs/research.md"
COLUMNS = ["name", "value", "low", "high", "unit", "source_key", "page", "notes"]


@pytest.fixture(scope="module")
def sources():
    return pd.read_csv(CSV)


def test_csv_columns_and_unique_names(sources):
    assert list(sources.columns) == COLUMNS
    assert sources["name"].is_unique


def test_values_numeric_and_ordered(sources):
    for col in ["value", "low", "high"]:
        assert pd.api.types.is_numeric_dtype(sources[col]), col
    assert not sources[["value", "low", "high"]].isna().any().any()
    assert (sources["low"] <= sources["value"]).all()
    assert (sources["value"] <= sources["high"]).all()


def test_every_source_key_has_url_and_access_date(sources):
    text = RESEARCH.read_text(encoding="utf-8")
    for key in sources["source_key"].unique():
        assert isinstance(key, str) and key.strip()
        lines = [ln for ln in text.splitlines() if key in ln]
        block = "\n".join(lines)
        idx = text.find(key)
        assert idx >= 0, f"{key} not documented"
        window = text[idx : idx + 800]
        assert re.search(r"https?://", window + block), f"{key} has no URL"
        assert re.search(r"20\d\d-\d\d-\d\d", window + block), f"{key} has no access date"


def test_spec_named_sources_covered(sources):
    keys = " ".join(sources["source_key"]).lower()
    for needle in ["iea", "ipcc", "comptes"]:
        assert needle in keys, needle
