# Extend or Replace? A Cost and CO₂ Assessment of 20-Year Life Extension versus New Build for Ageing Nuclear Reactors, with EDF's French Fleet as a Case Study

Course project for *Research & Emerging Topics*. **Role**: sustainability consultant advising EDF's board.

The scientific report and presentation are submitted separately. This repository contains the code, data, documentation and reproducible analytical outputs.

> Work in progress: the analysis is added in four parts (data, cost and CO₂ model, uncertainty and statistics, LLM validation and integration). This README is completed in the last part.

## Research question

A large share of the world's reactors are passing their 40-year design life. Is it better, in cost and in CO₂, to **extend** them by 20 years (long-term operation, LTO) or to **replace** them with new reactors? We compare three strategies per reactor over the same 2026–2060 horizon and the same energy delivered: **A** extend to 60, **B** replace now, **C** close.

## Key findings

To be generated from `outputs/summary.json` by `python main.py` once the analysis is in place.

## Install

Python ≥ 3.11. Either:

**pixi** (course default)

```bash
pixi install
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

Planned entry points (added in later parts):

```bash
python main.py                        # full offline analysis
python -m src.fetch_pris --download   # refresh the capacity-factor data
python -m src.llm_extract --refresh   # re-run the local LLM extraction
```

Tests and lint: `pytest` and `ruff check . && ruff format --check .` (CI runs both on every PR).

## Data sources

- **Global Energy Monitor, Global Nuclear Power Tracker, August 2026**: unit-level fleet data. Licence: **CC BY 4.0**.
- Further sources are listed as each part is added.

## Repository layout

```
src/        analysis package
data/raw/   committed inputs
docs/       methodology and sources
tests/      pytest suite
outputs/    generated figures, tables and summary
```

## Authors

Neel SABHARWAL, Pollux GRONIER, Saty VIARD LAROQUE, Eliott BEGHIN. Built with assistance from Claude Code and Codex.
