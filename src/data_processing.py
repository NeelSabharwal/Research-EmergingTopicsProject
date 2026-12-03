"""Load GEM reactor data and compute fleet statistics."""

from pathlib import Path

import pandas as pd

from .config import GEM_PATH as DEFAULT_GEM_PATH
from .config import REF_YEAR

AGED_MIN_YEARS = 40
MAX_BUILD_TIME_YEARS = 40
DAYS_PER_YEAR = 365.25

_GEM_COLUMN_NAMES = {
    "GEM unit ID": "unit_id",
    "Country/Area": "country",
    "Project Name": "project",
    "Unit Name": "unit",
}
_GEM_DATE_COLUMNS = {
    "Construction Start Date": "construction_start",
    "First Grid Connection": "grid_connection",
    "Commercial Operation Date": "commercial_operation",
}


def load_gem(path: str | Path = DEFAULT_GEM_PATH) -> pd.DataFrame:
    """Read all reactor units from the GEM workbook and normalize their columns."""
    date_dtypes = dict.fromkeys(_GEM_DATE_COLUMNS, "string")
    df = pd.read_excel(path, sheet_name="Data", dtype=date_dtypes, engine="calamine")
    df = df.rename(columns=_GEM_COLUMN_NAMES | _GEM_DATE_COLUMNS)
    df.columns = df.columns.str.lower().str.replace(r"[^a-z0-9]+", "_", regex=True).str.strip("_")

    for column in ("start_year", "retirement_year"):
        df[column] = pd.to_numeric(df[column], errors="coerce").astype("Int64")
    for column in _GEM_DATE_COLUMNS.values():
        df[column] = pd.to_datetime(df[column], format="ISO8601", errors="coerce")

    return df


def operating(df: pd.DataFrame) -> pd.DataFrame:
    """Return a copy of the units with operating status."""
    return df.loc[df["status"].eq("operating")].copy()


def add_age(df: pd.DataFrame, ref_year: int = REF_YEAR) -> pd.DataFrame:
    """Return a copy with age in years at the given reference year."""
    return df.assign(age=ref_year - df["start_year"])


def edf_subset(df: pd.DataFrame) -> pd.DataFrame:
    """Return operating French units whose owner includes Electricité de France."""
    units = operating(df)
    edf_owned = (
        units["owner"].astype("string").str.contains("Electricité de France", regex=False, na=False)
    )
    return units.loc[units["country"].eq("France") & edf_owned].copy()


def share_capacity_aged(df: pd.DataFrame, min_age: int = AGED_MIN_YEARS) -> float:
    """Return the share of total capacity at or above min_age, or NaN for zero capacity."""
    total_capacity = df["capacity_mw"].sum()
    if total_capacity == 0:
        return float("nan")

    aged_capacity = df.loc[df["age"].ge(min_age), "capacity_mw"].sum()
    return float(aged_capacity / total_capacity)


class DataQualityLog:
    """Collect data quality issues by code and reactor unit."""

    def __init__(self) -> None:
        self._entries: list[tuple[str, str, str]] = []

    def add(self, code: str, unit_id: str, detail: str = "") -> None:
        """Record one issue."""
        self._entries.append((code, unit_id, detail))

    def count(self, code: str) -> int:
        """Return the number of issues with the given code."""
        return sum(entry_code == code for entry_code, _, _ in self._entries)

    def as_frame(self) -> pd.DataFrame:
        """Return the recorded issues as a DataFrame."""
        return pd.DataFrame(self._entries, columns=["code", "unit_id", "detail"])


def add_build_time(df: pd.DataFrame) -> tuple[pd.DataFrame, DataQualityLog]:
    """Return a copy with build times in years and a log of excluded values."""
    elapsed = df["grid_connection"] - df["construction_start"]
    years = elapsed.dt.days / DAYS_PER_YEAR
    missing = years.isna()
    negative = years.lt(0)
    over_limit = years.gt(MAX_BUILD_TIME_YEARS)

    log = DataQualityLog()
    for code, mask in (
        ("build_time_missing_dates", missing),
        ("build_time_negative", negative),
        ("build_time_over_40y", over_limit),
    ):
        for unit_id in df.loc[mask, "unit_id"]:
            log.add(code, unit_id)

    return df.assign(build_time_years=years.mask(missing | negative | over_limit)), log
