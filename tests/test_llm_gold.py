"""AC4.3: gold set drafted from the source texts, every row with a supporting quote."""

import re
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "data/llm/sources"
GOLD = ROOT / "data/llm/gold.csv"
FIELDS = {
    "project",
    "type",
    "cost_value",
    "currency",
    "cost_year",
    "scope",
    "start_date",
    "end_date",
}


def norm(text):
    return re.sub(r"\s+", " ", str(text)).strip().lower()


@pytest.fixture(scope="module")
def gold():
    return pd.read_csv(GOLD, dtype=str, keep_default_na=False)


def test_gold_columns(gold):
    for col in ["doc_id", "field", "value", "quote", "verified"]:
        assert col in gold.columns


def test_gold_size_and_coverage(gold):
    assert 25 <= len(gold) <= 60
    assert gold["doc_id"].nunique() >= 12
    assert set(gold["field"]) <= FIELDS
    assert set(gold["verified"].str.lower()) <= {"", "yes", "no"}


def test_every_doc_has_a_source_with_url_and_access_date(gold):
    for doc_id in gold["doc_id"].unique():
        path = SOURCES / f"{doc_id}.txt"
        assert path.exists(), doc_id
        head = path.read_text(encoding="utf-8")[:600].lower()
        assert "url:" in head and "accessed:" in head, doc_id


def test_every_quote_appears_in_its_source(gold):
    for row in gold.itertuples():
        text = norm((SOURCES / f"{row.doc_id}.txt").read_text(encoding="utf-8"))
        assert row.quote.strip(), (row.doc_id, row.field)
        assert norm(row.quote) in text, (row.doc_id, row.field)
