"""AC4.5 (critical), AC4.6: accuracy over verified gold rows with a Beta(1,1) credible interval."""

import pandas as pd
import pytest
from scipy import stats

from src import llm_extract as le


def test_field_match_rules():
    assert le.field_matches("cost_value", 100.0, 104.9)
    assert not le.field_matches("cost_value", 100.0, 106.0)
    assert le.field_matches("start_date", "2007", "2008")
    assert le.field_matches("start_date", "2007-05-01", 2006)
    assert not le.field_matches("start_date", "2007", "2009")
    assert le.field_matches("currency", "EUR", " eur ")
    assert not le.field_matches("currency", "EUR", "USD")
    assert le.field_matches("cost_value", None, None)
    assert not le.field_matches("cost_value", 5.0, None)


def gold_and_preds():
    gold = pd.DataFrame(
        [
            {"doc_id": "d1", "field": "cost_value", "value": "10", "verified": "yes"},
            {"doc_id": "d1", "field": "currency", "value": "EUR", "verified": "yes"},
            {"doc_id": "d2", "field": "cost_value", "value": "20", "verified": "yes"},
            {"doc_id": "d2", "field": "start_date", "value": "2010", "verified": "no"},
            {"doc_id": "d3", "field": "cost_value", "value": "30", "verified": ""},
        ]
    )
    preds = [
        {"doc_id": "d1", "cost_value": 10.2, "currency": "EUR"},
        {"doc_id": "d2", "cost_value": 25.0, "start_date": "2010"},
        {"doc_id": "d3", "cost_value": 30.0},
    ]
    return gold, preds


def test_ac4_5_accuracy_only_over_verified_rows_with_beta_interval():
    gold, preds = gold_and_preds()
    acc = le.score(preds, gold)
    assert acc.n == 3  # only verified == "yes"
    assert acc.k == 2
    post = stats.beta(1 + 2, 1 + 1)
    assert acc.mean == pytest.approx(post.mean())
    assert acc.ci95[0] == pytest.approx(post.ppf(0.025))
    assert acc.ci95[1] == pytest.approx(post.ppf(0.975))
    assert acc.raw_accuracy == pytest.approx(2 / 3)


def test_missing_prediction_counts_as_wrong():
    gold, _ = gold_and_preds()
    acc = le.score([], gold)
    assert acc.k == 0 and acc.n == 3


def test_no_verified_rows_gives_prior_and_flag():
    gold, preds = gold_and_preds()
    gold["verified"] = "no"
    acc = le.score(preds, gold)
    assert acc.n == 0
    assert acc.ci95 == pytest.approx((0.025, 0.975))
    assert acc.as_dict()["n_verified"] == 0


def test_ac4_6_cross_check_column_never_overwrites_defaults():
    assumptions = pd.DataFrame(
        [{"name": "lto_capex_per_kw", "value": 1000.0}, {"name": "wacc", "value": 0.05}]
    )
    extracted = pd.DataFrame([{"name": "lto_capex_per_kw", "llm_value": 1200.0}])
    out = le.cross_check(assumptions, extracted)
    assert list(out["value"]) == [1000.0, 0.05]
    assert out.loc[0, "llm_value"] == 1200.0
    assert pd.isna(out.loc[1, "llm_value"])
    assert list(assumptions.columns) == ["name", "value"]  # input untouched
