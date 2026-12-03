# Extend or Replace? A Cost and CO₂ Assessment of 20-Year Life Extension versus New Build for Ageing Nuclear Reactors, with EDF's French Fleet as a Case Study

Course project for *Research & Emerging Topics*. **Role**: sustainability consultant advising EDF's board.

The scientific report and presentation are submitted separately. This repository contains the code, data, documentation and reproducible analytical outputs.

## Research question

A large share of the world's reactors are passing their 40-year design life. Is it better, in cost and in CO₂, to **extend** them by 20 years (long-term operation, LTO) or to **replace** them with new reactors? We compare three strategies per reactor over the same 2026–2060 horizon and the same energy delivered: **A** extend to 60, **B** replace now, **C** close. Emissions from whatever runs while a new reactor is built ("bridging emissions") are counted under several replacement mixes (gas, renewables + storage, EU grid under IEA STEPS/APS/NZE).

## Key findings

Generated from `outputs/summary.json` by `python main.py`; the run's seed and number of draws are stated in the block. Do not edit by hand.

<!-- findings:start -->
- The global fleet has 424 operating reactors and 407.8 GW of capacity. Reactors aged 40 or more account for 44% of capacity.
- EDF operates 57 reactors with 65.7 GW of capacity. The median age is 41.0 years.
- Over 2026–2060, EDF's extension cost difference is -96.2 / -56.4 / -34.8 €/MWh (A−B, P5 / P50 / P95). Extension is cheaper in about 100% of draws.
- Extension's cumulative CO₂ difference is -2505.8 / -277.9 / -92.6 Mt (A−B, P5 / P50 / P95). Emissions are lower with extension in 100% of draws (seed 42, 10000 draws for both comparisons).
- Compared with closure, extension's cost difference is -44.3 / -4.2 / 39.7 €/MWh (A−C, P5 / P50 / P95). Extension is cheaper in 57% of draws and has lower emissions in 91% of draws.
- EDF's deterministic A−B emissions difference is -1754.8 Mt with gas CCGT, -233.3 Mt with renewables and storage, and -243.6 Mt with grid STEPS.
- In the US capacity-factor data, the estimated age slope is 0.88 percentage points per decade (95% interval -0.02 to 1.61).
- LLM overall field-match accuracy against the existing gold labels was 71% (36 of 51 verified gold fields matched, 95% credible interval 57–81%). Cached valid records were served by qwen2.5:7b (15 records). Numeric cost values matched 8 of 10 verified gold values. With the 1 disputed gold label(s) changed, 35 of 51 match (95% credible interval 55–80%). The gold labels were drafted and cross-checked with AI assistance (Claude), then manually reviewed and confirmed by the project team against the sources and extraction definitions. Extracted values never replace cited inputs.
<!-- findings:end -->

## Install

Python ≥ 3.11. Either:

**pixi** (course default)

```bash
pixi install
pixi run run    # python main.py
pixi run test   # pytest
pixi run lint   # ruff
```

**pip / venv**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
python main.py              # full run: 10,000 Monte Carlo draws, < 2 minutes, offline
python main.py --quick      # 500 draws, writes to outputs/quick/ (used by tests)
python main.py --seed 7 --n-sims 20000
```

Outputs: `outputs/figures/*.png` (300 dpi), `outputs/tables/*.csv` and `outputs/summary.json`. A full run also regenerates `docs/llm_validation.md` and the findings block above.

`main.py` never needs the network or Ollama. Two optional refresh commands do:

```bash
python -m src.fetch_pris --download   # re-download US EIA reactor generation and rebuild data/raw/cf_reactor_year.csv
python -m src.fetch_pris --pris-export path/to/pris.csv   # convert a manual IAEA PRIS Analytics export
python -m src.llm_extract --refresh   # needs a local Ollama with qwen2.5:7b (fallback llama3.1:8b)
```

On a CPU-only machine each document takes about 5 minutes (about 75 minutes in all); the per-request timeout is 900 s and can be changed with the `OLLAMA_TIMEOUT` environment variable.

Tests and lint: `pytest` and `ruff check . && ruff format --check .` (CI runs both on every PR; tests never use the network or Ollama). Set `FULL_RUN=1` to also check that a fresh full run reproduces the committed `outputs/summary.json`.

## Data sources

- **Global Energy Monitor, Global Nuclear Power Tracker, August 2026** — unit-level fleet data (`data/raw/Global-Nuclear-Power-Tracker-August-2026.xlsx`). Licence: **CC BY 4.0**. Attribution: *Global Energy Monitor, Global Nuclear Power Tracker, August 2026 release, https://globalenergymonitor.org/projects/global-nuclear-power-tracker/*.
- **U.S. Energy Information Administration**, Monthly Nuclear Utility Generation by State and Reactor, 2003–2025 (`data/raw/eia/`) — public domain. Used for the capacity-factor regression because the IAEA PRIS database no longer allows scripted access (see `docs/methodology.md` D15). PRIS data are subject to IAEA terms of use and are not redistributed here.
- **Cited assumptions** — `data/raw/assumptions_sources.csv` lists every numeric input with value, range, unit, source key and page; `docs/research.md` gives each source's full citation, URL and access date (IEA/NEA *Projected Costs of Generating Electricity 2020*, IEA *WEO 2024* (CC BY 4.0), Cour des comptes reports on the EPR programme and EDF maintenance, EDF's EPR2 estimate, IPCC AR5 WGIII Annex III, RTE, SNBC 3, and others).
- **LLM source extracts** — `data/llm/sources/`: short verbatim excerpts of public documents for research use, each with its URL and access date; `data/llm/gold.csv` holds the reference labels. They were initially drafted and cross-checked with AI assistance (Claude drafted them; a separate Claude review checked each against its quote and source, accepting 51 rows and rejecting 1), then manually reviewed and confirmed by the project team against the sources and extraction definitions.
- **Verification** — the automated tests check consistency and reproducibility (formulas, equal energy across scenarios, seeds, and that every published number matches `outputs/summary.json`); they do not check the original publications. The project team manually checked the reference labels, source excerpts, citations, key model inputs and assumptions against the sources (see `docs/methodology.md`, section 6).

## Repository layout

```
main.py                    single entry point (offline)
src/config.py              every assumption, loaded from data/raw/assumptions_sources.csv
src/data_processing.py     GEM loading, ages, EDF subset, build times
src/fleet.py, src/model.py scenario timelines, LCOE, interest during construction, NPV
src/uncertainty.py         Monte Carlo (P5/P50/P95, fan and tornado data)
src/stats_cf.py            capacity factor vs age, grouped cross-validation
src/levers.py              EDF levers, peer benchmark, roadmap, emissions gap
src/llm_extract.py         LLM adapter (Ollama + stub), schema, accuracy with credible interval
src/fetch_pris.py          capacity-factor data refresh (EIA; PRIS manual export)
src/visualization.py       figures (300 dpi, colour-blind-safe palette)
src/report.py              number formatting and the README findings block
data/raw/, data/llm/       committed inputs
docs/methodology.md        scope, defaults and modelling decisions
docs/research.md           full citations and source notes for every assumption
docs/llm_validation.md     LLM extraction validation report (generated)
tests/                     pytest suite
```

The scientific report and presentation are submitted separately. This repository contains the code, data, documentation and reproducible analytical outputs.

The analytical outputs cover the fleet age profile, the capacity-factor regression, scenario cost and CO₂ comparisons, Monte Carlo fan charts and sensitivity (tornado) results, the EDF levers, the peer benchmark, the roadmap with its residual emissions gap, and the assumptions table. Every published number is stored in the `numbers` dictionary of `outputs/summary.json`, together with the run's seed and number of draws.

## Authors

Neel SABHARWAL, Pollux GRONIER, Saty VIARD LAROQUE, Eliott BEGHIN. Built with assistance from Claude Code and Codex; all numbers trace to `outputs/summary.json` or a cited source.
