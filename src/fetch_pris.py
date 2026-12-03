"""Build the US reactor-year capacity-factor cache from EIA generation workbooks.

For manual PRIS data, open PRIS Analytics at https://pris-stats.iaea.org,
select the reactor-level annual load-factor data, and choose the reactors and
years to export. Save the table as CSV with Reactor, Year, and Load Factor (%)
columns, then run `python -m src.fetch_pris --pris-export PATH`. PRIS terms may
restrict redistribution of the export or the resulting CSV.
"""

import argparse
import json
import re
from calendar import isleap
from collections.abc import Iterable
from pathlib import Path

import pandas as pd
import requests

from . import config, data_processing

EIA_URL = "https://www.eia.gov/nuclear/generation/archive/xls/usreact{yy}.{ext}"
EIA_YEARS = range(2003, 2026)

_EIA_COLUMNS = ["plant", "unit", "year", "capacity_mw_net", "generation_mwh"]
_CACHE_COLUMNS = [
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
_ROMAN_UNITS = {"i": "1", "ii": "2", "iii": "3", "iv": "4", "v": "5", "vi": "6"}
_PLANT_WORDS = set("nuclear generating station plant power unit facility sta".split())
# EIA's legacy sheets omit the unit number for some plants. Columbia is unit 2.
_LEGACY_UNIT_NUMBERS = {"Columbia Generating Sta.": "2"}

# Normalized EIA plant names with a different spelling or official name in GEM.
_PLANT_OVERRIDES = {
    "braidwood generation": "braidwood",
    "d c cook": "donald c cook",
    "duane arnold energy center": "duane arnold",
    "ginna": "robert emmett ginna",
    "harris": "shearon harris",
    "harris nc": "shearon harris",
    "james fitzpatrick": "james a fitzpatrick",
    "lasalle county": "lasalle",
    "nine mile point clean energy center": "nine mile point",
    "ppl susquehanna": "susquehanna",
    "pseg hope creek": "hope creek",
    "pseg salem": "salem",
    "r e ginna": "robert emmett ginna",
    "south texas project": "south texas",
    "summer": "virgil c summer",
    "talenenergy susquehanna": "susquehanna",
    "v c summer": "virgil c summer",
    "vogtle": "alvin w vogtle",
}
# EIA and GEM use different unit designations at Columbia.
_UNIT_OVERRIDES = {("columbia", "2"): "1"}


def _eia_extensions(year: int) -> tuple[str, str]:
    return ("xls", "xlsx") if year <= 2011 else ("xlsx", "xls")


def eia_path(directory: str | Path, year: int) -> Path:
    """Return the local workbook path, allowing the alternate extension."""
    preferred, alternate = (
        Path(directory) / f"usreact{year % 100:02d}.{ext}" for ext in _eia_extensions(year)
    )
    return alternate if not preferred.is_file() and alternate.is_file() else preferred


def download_eia(
    years: Iterable[int], dest: str | Path, session: requests.Session | None = None
) -> list[Path]:
    """Download annual EIA workbooks, trying the alternate extension on HTTP 404."""
    if session is None:
        with requests.Session() as client:
            return download_eia(years, dest, session=client)

    directory = Path(dest)
    directory.mkdir(parents=True, exist_ok=True)
    paths = []
    for year in years:
        yy = f"{year % 100:02d}"
        preferred, alternate = _eia_extensions(year)
        ext = preferred
        response = session.get(EIA_URL.format(yy=yy, ext=ext), timeout=30)
        if response.status_code == 404:
            ext = alternate
            response = session.get(EIA_URL.format(yy=yy, ext=ext), timeout=30)
        response.raise_for_status()
        path = directory / f"usreact{yy}.{ext}"
        path.write_bytes(response.content)
        paths.append(path)
    return paths


def _unit_number(label: object) -> str:
    text = re.sub(r"^unit[\s#-]*", "", str(label).strip().lower())
    if re.fullmatch(r"\d+(?:\.0+)?", text):
        return str(int(text.split(".")[0]))
    return _ROMAN_UNITS.get(text, text)


def _legacy_rows(data: pd.DataFrame, headers: dict[str, int]) -> pd.DataFrame:
    labels = data[headers["stateoflocation"]].astype("string").str.strip()
    # Legacy detail sheets use uppercase state and national subtotal labels.
    footer = labels.str.startswith("Source:", na=False) | labels.eq("R=Revised")
    reactors = labels.notna() & ~labels.str.isupper() & ~footer
    names = labels[reactors].str.extract(r"^(.+?)\s+(\d+|[IVX]+)$", flags=re.IGNORECASE)
    plant = names[0].fillna(labels[reactors])
    return pd.DataFrame(
        {
            "plant": plant,
            "unit": names[1].fillna(plant.map(_LEGACY_UNIT_NUMBERS)).fillna("1"),
            "plant_id": pd.NA,
            "capacity_mw_net": data.loc[reactors, headers["capacity"]],
            "capacity_basis": "legacy_capacity",
            "generation_mwh": data.loc[reactors, headers["yeartodate"]],
        }
    )


def _structured_rows(data: pd.DataFrame, headers: dict[str, int]) -> pd.DataFrame:
    plant_ids = pd.to_numeric(data[headers["plantid"]], errors="coerce")
    reactors = data.loc[plant_ids.notna()]
    capacity_header = "summer" if "summer" in headers else "netcapacitymwe"
    capacity = headers.get(capacity_header)
    capacity_basis = "summer_capacity" if capacity_header == "summer" else "net_capacity"
    return pd.DataFrame(
        {
            "plant": reactors[headers["plantname"]],
            "unit": reactors[headers["unitid"]],
            "plant_id": plant_ids.loc[reactors.index],
            "capacity_mw_net": reactors[capacity] if capacity is not None else pd.NA,
            "capacity_basis": capacity_basis if capacity is not None else pd.NA,
            "generation_mwh": reactors[headers["yeartodate"]],
        }
    )


def _read_eia_rows(path: str | Path) -> pd.DataFrame:
    with pd.ExcelFile(path, engine="calamine") as workbook:
        for sheet in workbook.sheet_names:
            data = pd.read_excel(workbook, sheet_name=sheet, header=None)
            for row, labels in data.iterrows():
                headers = {
                    re.sub(r"[^a-z0-9]", "", str(label).lower()): col
                    for col, label in labels.items()
                    if pd.notna(label)
                }
                if "yeartodate" not in headers:
                    continue
                if {"plantid", "plantname", "unitid"} <= headers.keys():
                    return _structured_rows(data.iloc[row + 1 :], headers)
                if {"stateoflocation", "capacity"} <= headers.keys():
                    # The next row completes the multiline header.
                    return _legacy_rows(data.iloc[row + 2 :], headers)
    raise ValueError(f"No EIA reactor detail table in {path}")


def _clean_eia_rows(path: str | Path) -> pd.DataFrame:
    rows = _read_eia_rows(path)
    rows["capacity_mw_net"] = pd.to_numeric(rows["capacity_mw_net"], errors="coerce")
    rows["generation_mwh"] = pd.to_numeric(rows["generation_mwh"], errors="coerce")
    if rows.empty or rows[["unit", "generation_mwh"]].isna().any().any():
        raise ValueError(f"Missing EIA reactor data in {path}")
    rows["unit"] = rows["unit"].map(_unit_number)
    rows["plant"] = rows["plant"].astype("string").str.strip()
    return rows


def _parse_eia(path: str | Path, year: int) -> pd.DataFrame:
    rows = _clean_eia_rows(path)
    rows["capacity_mw_net"] = rows["capacity_mw_net"].where(rows["capacity_mw_net"] > 0)
    rows["capacity_year"] = year
    missing_capacity = rows["capacity_mw_net"].isna()
    rows.loc[missing_capacity, "capacity_year"] = pd.NA
    rows.loc[missing_capacity, "capacity_basis"] = pd.NA
    missing_plant = rows["plant"].isna()
    # The 2012 workbook has no capacity column. Some later sheets omit names
    # or capacities for retiring units. Use the latest earlier EIA record with
    # the same plant ID and unit, preserving the current year's generation.
    # The 2011 release is the oldest workbook with plant IDs.
    for prior_year in range(year - 1, 2010, -1):
        if not (missing_capacity | missing_plant).any():
            break
        prior_path = eia_path(Path(path).parent, prior_year)
        if not prior_path.is_file():
            continue
        prior = _clean_eia_rows(prior_path).set_index(["plant_id", "unit"])
        if not prior.index.is_unique:
            raise ValueError(f"Duplicate EIA plant ID and unit in {prior_path}")
        keys = pd.MultiIndex.from_frame(rows[["plant_id", "unit"]])
        capacity = prior["capacity_mw_net"].reindex(keys).set_axis(rows.index)
        found_capacity = missing_capacity & capacity.gt(0)
        rows.loc[found_capacity, "capacity_mw_net"] = capacity[found_capacity]
        rows.loc[found_capacity, "capacity_basis"] = (
            prior["capacity_basis"].reindex(keys).set_axis(rows.index)[found_capacity]
        )
        rows.loc[found_capacity, "capacity_year"] = prior_year
        plant = prior["plant"].reindex(keys).set_axis(rows.index)
        rows.loc[missing_plant, "plant"] = plant[missing_plant]
        missing_capacity = rows["capacity_mw_net"].isna()
        missing_plant = rows["plant"].isna()

    if (missing_capacity | missing_plant).any():
        missing = rows.loc[missing_capacity | missing_plant, ["plant", "plant_id", "unit"]]
        raise ValueError(f"Missing EIA reactor name or net capacity in {path}: {missing.values!r}")
    # Some EIA plant labels already end with the unit number.
    rows["plant"] = [
        re.sub(rf"\s+{re.escape(unit)}$", "", plant)
        for plant, unit in zip(rows["plant"], rows["unit"], strict=True)
    ]
    if rows.duplicated(["plant", "unit"]).any():
        raise ValueError(f"Duplicate EIA reactor in {path}")
    rows["year"] = year
    rows["capacity_year"] = rows["capacity_year"].astype(int)
    return rows


def parse_eia_file(path: str | Path, year: int) -> pd.DataFrame:
    """Read one annual workbook, using earlier workbooks in its directory for gaps."""
    return _parse_eia(path, year)[_EIA_COLUMNS].reset_index(drop=True)


def parse_pris_export(path: str | Path) -> pd.DataFrame:
    """Convert load-factor percentages in a manual PRIS CSV export to fractions."""
    rows = pd.read_csv(path, encoding="utf-8-sig").rename(
        columns={"Reactor": "reactor", "Year": "year", "Load Factor (%)": "cf"}
    )
    rows["year"] = pd.to_numeric(rows["year"], errors="coerce")
    rows["cf"] = pd.to_numeric(rows["cf"], errors="coerce") / 100
    rows = rows.dropna(subset=["reactor", "year", "cf"])
    rows = rows.loc[rows["year"].mod(1).eq(0)].copy()
    rows["year"] = rows["year"].astype(int)
    columns = ["reactor", "year", "cf"]
    return rows[columns + [col for col in rows if col not in columns]].reset_index(drop=True)


def _plant_key(label: str) -> str:
    words = re.findall(r"[a-z0-9]+", label.lower())
    return " ".join(word for word in words if word not in _PLANT_WORDS)


def _match_eia(eia: pd.DataFrame, gem_df: pd.DataFrame) -> pd.DataFrame:
    gem = gem_df.loc[
        gem_df["country"].eq("United States"), ["project", "unit", "unit_id", "start_year"]
    ].dropna(subset=["project", "unit_id", "start_year"])
    gem = gem.rename(columns={"unit_id": "gem_unit_id"})
    gem["plant_key"] = gem["project"].map(_plant_key)
    gem["unit_key"] = gem["unit"].map(_unit_number).replace({"--": "1"})
    # No input name may fan out to multiple GEM units.
    eia["plant_key"] = eia["plant"].map(_plant_key).replace(_PLANT_OVERRIDES)
    eia["unit_key"] = [
        _UNIT_OVERRIDES.get((plant, unit), unit)
        for plant, unit in zip(eia["plant_key"], eia["unit"], strict=True)
    ]
    match_keys = ["plant_key", "unit_key"]
    candidates = gem.merge(eia[match_keys].drop_duplicates(), on=match_keys)
    return eia.merge(
        candidates[match_keys + ["gem_unit_id", "start_year"]],
        on=match_keys,
        how="left",
        validate="many_to_one",
    )


def build_cf_cache(eia_dir: str | Path, gem_df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Build the sorted EIA cache and report matching coverage and cache capacity sources."""
    eia = pd.concat(
        [_parse_eia(eia_path(eia_dir, year), year) for year in EIA_YEARS],
        ignore_index=True,
    )
    eia["reactor"] = eia["plant"] + " " + eia["unit"]
    rows = _match_eia(eia, gem_df)
    found = rows["gem_unit_id"].notna()
    unmatched = rows.loc[~found].drop_duplicates(["plant_key", "unit_key"], keep="last")
    cache = rows.loc[found].copy()
    if cache.duplicated(["gem_unit_id", "year"]).any():
        raise ValueError("Multiple EIA rows match the same GEM unit and year")

    # Use a single EIA label per physical reactor for reactor-grouped validation.
    labels = cache.drop_duplicates("gem_unit_id", keep="last").set_index("gem_unit_id")["reactor"]
    if labels.duplicated().any():
        raise ValueError("An EIA reactor label refers to multiple GEM unit IDs")
    cache["reactor"] = cache["gem_unit_id"].map(labels)
    cache["start_year"] = cache["start_year"].astype(int)
    cache["age"] = cache["year"] - cache["start_year"]
    hours = (365 + cache["year"].map(isleap).astype(int)) * 24
    cache["cf"] = cache["generation_mwh"] / (cache["capacity_mw_net"] * hours)
    cache["source"] = "eia"

    matched_count = len(labels)
    reactor_count = matched_count + len(unmatched)
    borrowed = rows.loc[
        rows["year"].ne(rows["capacity_year"]), ["reactor", "year", "capacity_year"]
    ].sort_values(["year", "reactor"])
    carried_forward = int(cache["year"].ne(cache["capacity_year"]).sum())
    report = {
        "match_rate": matched_count / reactor_count,
        "matched_reactors": matched_count,
        "total_reactors": reactor_count,
        "unmatched": sorted(unmatched["reactor"].tolist()),
        "matched_reactor_years": len(cache),
        "total_reactor_years": len(rows),
        "capacity_basis_counts": cache["capacity_basis"].value_counts().sort_index().to_dict(),
        "capacity_provenance_counts": {
            "same_year": len(cache) - carried_forward,
            "carried_forward": carried_forward,
        },
        "capacity_carry_forward": borrowed.to_dict("records"),
    }
    return cache[_CACHE_COLUMNS].sort_values(["reactor", "year"]).reset_index(drop=True), report


def main(argv: list[str] | None = None) -> None:
    """Rebuild the EIA cache or convert a local PRIS Analytics export."""
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--download", action="store_true", help="Download EIA workbooks first")
    mode.add_argument("--pris-export", type=Path, help="Convert a local PRIS Analytics CSV")
    args = parser.parse_args(argv)
    if args.pris_export is not None:
        parse_pris_export(args.pris_export).to_csv(
            config.DATA_RAW / "cf_reactor_year_pris.csv", index=False
        )
        return

    eia_dir = config.DATA_RAW / "eia"
    if args.download:
        download_eia(EIA_YEARS, eia_dir)
    cache, report = build_cf_cache(eia_dir, data_processing.load_gem())
    cache.to_csv(config.CF_CACHE_PATH, index=False)
    report_json = json.dumps(report, indent=2)
    config.CF_CACHE_PATH.with_name("cf_reactor_year_report.json").write_text(
        report_json + "\n", encoding="utf-8"
    )
    print(report_json)


if __name__ == "__main__":
    main()
