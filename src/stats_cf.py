"""Capacity-factor regression with reactor-grouped validation and uncertainty."""

from collections.abc import Iterable, Iterator
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from numpy.typing import NDArray
from sklearn.linear_model import LinearRegression
from sklearn.metrics import r2_score
from sklearn.model_selection import GroupKFold

N_BOOT = 1_000
CF_MIN = 0.0
CF_MAX = 1.05  # Allow small differences in the capacity basis across sources.


@dataclass(frozen=True)
class CFResult:
    cv_r2: float
    cv_r2_baseline: float
    age_coef: float
    age_ci95: tuple[float, float]
    effect_significant: bool
    age_se: float
    intercept: float
    n_obs: int
    n_reactors: int
    n_splits: int
    seed: int

    def as_dict(self) -> dict[str, float | tuple[float, float] | bool | int]:
        return asdict(self)


def cv_splits(
    df: pd.DataFrame, n_splits: int = 5
) -> Iterator[tuple[NDArray[np.intp], NDArray[np.intp]]]:
    """Yield positional train and test indices with each reactor in one test fold."""
    return GroupKFold(n_splits=n_splits).split(df, groups=df["reactor"])


def fit_cf_age(df: pd.DataFrame, n_splits: int = 5, seed: int = 42) -> CFResult:
    """Fit CF on age and estimate slope uncertainty by resampling whole reactors."""
    age = df[["age"]].to_numpy(dtype=float)
    cf = df["cf"].to_numpy(dtype=float)
    predictions = np.empty_like(cf)
    baseline = np.empty_like(cf)
    for train_idx, test_idx in cv_splits(df, n_splits):
        train_cf = cf[train_idx]
        model = LinearRegression().fit(age[train_idx], train_cf)
        predictions[test_idx] = model.predict(age[test_idx])
        baseline[test_idx] = train_cf.mean()

    full_model = LinearRegression().fit(age, cf)
    reactor_rows = list(df.groupby("reactor", sort=False, observed=True).indices.values())
    n_reactors = len(reactor_rows)
    rng = np.random.default_rng(seed)
    boot_coefs = np.empty(N_BOOT)
    for i in range(N_BOOT):
        sampled_reactors = rng.integers(n_reactors, size=n_reactors)
        # A reactor drawn multiple times contributes all its rows each time.
        sampled_rows = np.concatenate([reactor_rows[j] for j in sampled_reactors])
        boot_model = LinearRegression().fit(age[sampled_rows], cf[sampled_rows])
        boot_coefs[i] = boot_model.coef_[0]
    lo, hi = (float(bound) for bound in np.percentile(boot_coefs, [2.5, 97.5]))

    return CFResult(
        cv_r2=float(r2_score(cf, predictions)),
        cv_r2_baseline=float(r2_score(cf, baseline)),
        age_coef=float(full_model.coef_[0]),
        age_ci95=(lo, hi),
        effect_significant=lo > 0.0 or hi < 0.0,
        age_se=float(boot_coefs.std(ddof=1)),
        intercept=float(full_model.intercept_),
        n_obs=len(df),
        n_reactors=n_reactors,
        n_splits=int(n_splits),
        seed=int(seed),
    )


def cf_delta(result: CFResult, age_from: float, age_to: float) -> float:
    """Return the estimated change in CF for use in Monte Carlo scenarios."""
    if result.effect_significant:
        return float(result.age_coef * (age_to - age_from))
    return 0.0


def cap_sensitivity(
    df: pd.DataFrame, caps: Iterable[float] = (1.0, 1.03, 1.05), n_splits: int = 5, seed: int = 42
) -> pd.DataFrame:
    """Refit the age regression and grouped validation at each inclusive CF cap."""
    columns = [
        "cf_cap",
        "n_obs",
        "age_coef",
        "ci_low",
        "ci_high",
        "cv_r2",
        "cv_r2_baseline",
        "significant",
    ]
    records = []
    for cap in caps:
        fit = fit_cf_age(df.loc[df["cf"].le(cap)], n_splits=n_splits, seed=seed)
        records.append(
            (
                cap,
                fit.n_obs,
                fit.age_coef,
                *fit.age_ci95,
                fit.cv_r2,
                fit.cv_r2_baseline,
                fit.effect_significant,
            )
        )
    return pd.DataFrame.from_records(records, columns=columns)


def load_cf_data(path: str | Path) -> tuple[pd.DataFrame, int]:
    """Read reactor-year CF observations and count rows outside the valid bounds."""
    raw = pd.read_csv(path)
    df = raw.loc[raw["cf"].between(CF_MIN, CF_MAX)].copy()
    if "age" not in df:
        df["age"] = df["year"] - df["start_year"]
    return df, len(raw) - len(df)
