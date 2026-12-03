"""AC3.4 (critical): capacity factor vs age, k-fold CV grouped by reactor."""

import numpy as np
import pandas as pd
import pytest

from src import stats_cf


def synthetic(age_slope, n_reactors=60, n_years=20, seed=0):
    rng = np.random.default_rng(seed)
    rows = []
    for r in range(n_reactors):
        start = rng.integers(1970, 2000)
        effect = rng.normal(0, 0.03)
        for year in range(2005, 2005 + n_years):
            age = year - start
            cf = 0.85 + age_slope * age + effect + rng.normal(0, 0.02)
            rows.append({"reactor": f"R{r}", "year": year, "age": age, "cf": cf})
    return pd.DataFrame(rows)


def test_grouped_splits_never_share_a_reactor():
    df = synthetic(-0.003)
    splits = list(stats_cf.cv_splits(df, n_splits=5))
    assert len(splits) == 5
    for train_idx, test_idx in splits:
        train_r = set(df.iloc[train_idx]["reactor"])
        test_r = set(df.iloc[test_idx]["reactor"])
        assert train_r.isdisjoint(test_r)
    all_test = np.concatenate([t for _, t in splits])
    assert sorted(all_test) == list(range(len(df)))


def test_detects_negative_age_effect():
    res = stats_cf.fit_cf_age(synthetic(-0.003), n_splits=5, seed=42)
    lo, hi = res.age_ci95
    assert lo < -0.003 < hi
    assert hi < 0
    assert res.effect_significant
    assert res.cv_r2 > res.cv_r2_baseline
    assert res.n_reactors == 60
    assert res.n_obs == 1200


def test_no_effect_is_reported_as_not_significant():
    res = stats_cf.fit_cf_age(synthetic(0.0, seed=1), n_splits=5, seed=42)
    lo, hi = res.age_ci95
    assert lo < 0 < hi
    assert not res.effect_significant


def test_reproducible_with_seed():
    df = synthetic(-0.002)
    a = stats_cf.fit_cf_age(df, n_splits=5, seed=7)
    b = stats_cf.fit_cf_age(df, n_splits=5, seed=7)
    assert a == b


def test_ac3_5_age_effect_feeds_extended_cf():
    sig = stats_cf.fit_cf_age(synthetic(-0.003), n_splits=5, seed=42)
    delta = stats_cf.cf_delta(sig, age_from=40, age_to=50)
    assert delta == pytest.approx(sig.age_coef * 10)
    flat = stats_cf.fit_cf_age(synthetic(0.0, seed=1), n_splits=5, seed=42)
    assert stats_cf.cf_delta(flat, age_from=40, age_to=50) == 0.0


def test_as_dict_is_json_ready():
    res = stats_cf.fit_cf_age(synthetic(-0.003), n_splits=5, seed=42)
    d = res.as_dict()
    for k in ["cv_r2", "cv_r2_baseline", "age_coef", "age_ci95", "effect_significant"]:
        assert k in d


def test_cf_validity_cap_is_physical():
    assert stats_cf.CF_MAX <= 1.05


def test_sensitivity_reports_alternative_caps():
    df = synthetic(-0.003)
    out = stats_cf.cap_sensitivity(df, caps=(1.0, 1.03, 1.05), n_splits=5, seed=42)
    assert list(out["cf_cap"]) == [1.0, 1.03, 1.05]
    for col in ["n_obs", "age_coef", "ci_low", "ci_high", "cv_r2", "cv_r2_baseline", "significant"]:
        assert col in out.columns
