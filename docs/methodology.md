# Methodology and modelling decisions

This file records the project's scope, its default assumptions and every modelling choice that affects a result. Decision numbers (D2, D16, …) are kept from the development log, so references in the code and tests still point to the right entry. Numeric values live in `data/raw/assumptions_sources.csv`; their sources are listed in `docs/research.md`.

## 1. Question and scope

**Course:** *Research & Emerging Topics: Climate Risks* (ESSEC / CentraleSupélec AIDAMS, fall 2026). Role: Sustainability Consultant.

**Research question:** a large share of the world's reactors are passing their 40-year design life. Is it better, in cost and in CO₂, to extend them by 20 years (long-term operation, LTO) or to replace them with new reactors?

**Framing:** the global fleet is the context (about 44% of operating capacity, ~181 of ~408 GW, is past 40 years). **EDF** (57 operating French reactors, ~65.7 GW, median age 41) is the client case study.

The analysis answers, reproducibly from `python main.py`:
1. Over the **same horizon (2026–2060)** and the same energy delivered, which strategy has the lower discounted cost per MWh and the lower cumulative CO₂, including the emissions of whatever runs while a new reactor is being built.
2. How robust that answer is (Monte Carlo ranges and fan charts, not single numbers).
3. Whether old reactors perform worse (cross-validated regression of capacity factor on age).
4. What EDF should do: a decarbonisation levers table, a peer benchmark (France, US, Belgium, Germany) and a short-to-mid-term roadmap.
5. How accurate a local, free LLM is at extracting costs and dates from public reports, with a credible interval.

The extension length is fixed at 20 years (40 → 60), the design life the question asks about. Out of scope: plant-specific engineering, grid-stability or market-price modelling, SMRs as a separate option, paid LLMs and fine-tuning.

## 2. Defaults

- Python ≥ 3.11; pandas, numpy, scipy, scikit-learn, matplotlib, openpyxl, requests.
- Everything runs locally and offline. Outside services sit behind adapters with local stubs: PRIS/EIA (fetcher plus cached CSV) and Ollama (`OllamaClient` plus `StubClient` for tests and CI).
- LLM: Ollama, `qwen2.5:7b`, temperature 0, JSON-schema output, fixed prompt in `src/prompts/extract_v1.txt`.
- Randomness: seed 42; Monte Carlo 10,000 draws (`--quick` uses 500).
- Currency: EUR 2025 real for EDF results; USD inputs are converted at the single rate in `config.py`.
- Discounting: real WACC, 5% for EDF (regulated, state-owned), sensitivity 3–10%.
- Carbon price: flat €50 / €100 / €150 per tCO₂ (€100 central), plus the IEA STEPS / APS / NZE price paths. The Monte Carlo draws the three IEA policy worlds with equal weights.

## 3. Data and scenario rules

**Inputs (committed in `data/raw/`):** GEM Global Nuclear Power Tracker, August 2026 (CC BY 4.0); US EIA monthly generation per reactor, 2003–2025 (see D15); `assumptions_sources.csv` with every numeric assumption, its range and source key. LLM sources: 15 short excerpts of public regulator, utility and audit reports in `data/llm/sources/`, each with its URL and access date.

**Reactor unit:** country, owner, capacity, status, start year, age in 2026 (= 2026 − start year), build time (grid connection − construction start).

**Scenarios per unit, 2026–2060:**
- **A Extend:** run to 60 with LTO capex, then replaced by a same-size new build.
- **B Replace now:** retire at `max(start_year + 40, 2026)` and start a new build immediately; the build gap is filled by the counterfactual mix.
- **C Close:** retire at `max(start_year + 40, 2026)` with no nuclear replacement; the counterfactual mix supplies that energy for good.

**Counterfactual mixes:** gas CCGT; renewables + storage (with a gas firming share); EU grid intensity under IEA STEPS, APS and NZE. All five are reported; the default for France is the EU interconnected grid under STEPS.

**Equal-period comparison:** all strategies are evaluated on the same horizon and the same MWh; results are NPV (€) and NPV per discounted MWh. New-build capex beyond 2060 is annuitised over its 60-year life and only annuities inside the horizon are counted. Technology LCOEs are reported with their lifetimes next to them.

**Emissions:** lifecycle factors (IPCC AR5 WGIII Annex III medians, reused by AR6): nuclear 12 g/kWh, gas CCGT 490, wind/solar 11–48. Cumulative Mt CO₂ over 2026–2060.

**Risk terms:** probability that an LTO safety review refuses the extension or forces a long outage; new-build overrun and delay from historical Western projects; interest during construction (S-curve spend, compounding).

## 4. Modelling decisions

### D2 Scenario semantics, per unit, years 2026–2060 inclusive
- **Reference demand** for unit *u* in year *t* = `capacity_mw × cf_ref × 8760` MWh, the same in A, B and C. Each year's demand is met by old nuclear, new nuclear or the counterfactual mix; any shortfall goes to the counterfactual and is costed and emitted.
- **A Extend:** the old unit runs to `max(start + 60, 2026)` with LTO capex spent at `start + 40` (or in 2026 if already past 40 and not yet past 60). A same-capacity new build comes online at retirement (construction starts `build_time` earlier and may overlap; see D18).
- **B Replace now:** the old unit retires at `max(start + 40, 2026)`; construction starts at retirement; the counterfactual supplies the gap.
- **C Close:** retire at `max(start + 40, 2026)`; counterfactual forever.
- Units already past 60 in 2026: A ≡ B (no LTO possible), logged in the data-quality log.
- **New-build capex beyond 2060:** capex × (1 + IDC) is annuitised over 60 years at WACC; only annuities inside 2026–2060 count.
- **Discounting:** real WACC, base year 2026, end-of-year convention.

### D3 Counterfactual mixes
Named mixes `gas_ccgt`, `renewables_storage` (firmed with a gas share) and `grid_steps` / `grid_aps` / `grid_nze` (year-varying intensity, linear interpolation between IEA points), all always reported. France default = `grid_steps`.

### D4 Carbon price
Applied only to the counterfactual's emissions: flat €50/100/150 and the IEA paths. Nuclear lifecycle emissions are reported but not priced (they are embodied in capex). Stated as a limitation.

### D5 Monte Carlo
Vectorised NumPy over draws × units × years, one explicit `numpy.random.default_rng(seed)`. Triangular distributions for costs, build time and the overrun multiplier; Bernoulli for LTO events (per reactor, D22); policy world and counterfactual as in D22. Run on the 57 EDF units; the global ≥40 fleet is evaluated deterministically at central parameters, to keep `main.py` fast.

### D7 LLM measurement
`LLMClient` protocol with `complete(prompt, schema) -> dict`. `OllamaClient` is imported lazily and never used in tests; `StubClient` returns canned answers. Accuracy uses a Beta(1,1) prior, so the posterior is Beta(1+k, 1+n−k) with a 95% equal-tailed interval.

### D8 Published numbers
Every published number is stored in the `numbers` dictionary of `outputs/summary.json` and formatted by one function, `src/report.fmt`. The README findings block is generated from it, and a test checks that the committed block matches the committed summary. The scientific report and presentation are submitted separately. This repository contains the code, data, documentation and reproducible analytical outputs. Earlier versions also rendered a slide template and LaTeX number macros from the summary; both were removed when the deliverables moved out of the repository.

### D11 Emission-factor citation
Factors are cited as IPCC AR5 WGIII Annex III (Table A.III.2); the medians are the AR5 values, which AR6 reuses.

### D12 IEA scenario vintage
IEA WEO 2024 supplies STEPS, APS and NZE (WEO 2025 dropped APS). EU 2040 is interpolated between 2035 and 2050; EU NZE 2030 is derived. Mixing vintages was rejected as inconsistent.

### D13 Deflators
France HICP to 2025 for euro values (the client is French; euro-area HICP would add ≈ 4%). USD via US CPI-U, then the ECB 2025 average of 0.885 €/$.

### D14 Two LTO risk channels
(a) the safety review refuses extension (`p_lto_fail` = 3%, estimate): in A the unit retires at the LTO date without LTO capex and the counterfactual covers it until the planned new build; (b) an extended outage (`p_lto_outage` = 33%) of `lto_outage_years` = 0.34 years. Expected values in the deterministic run, Bernoulli draws in the Monte Carlo.

### D15 Capacity-factor data
IAEA PRIS no longer allows scripted access, and no open per-unit French source exists (ODRÉ/EDF open data are fleet-level; RTE and ENTSO-E per-unit data need credentials). The regression therefore uses the public-domain US EIA "Monthly Nuclear Utility Generation by State and Reactor" (2003–2025). `fetch_pris.py` keeps the PRIS manual-export parser and adds the EIA fetcher; `main.py` reads only the committed cache. Applying a US result to EDF is stated as a limitation.

### D16 Quick vs full outputs
`main.py --quick` writes only to `outputs/quick/`, so running the tests never changes committed files. A full run (`python main.py`, seed 42, 10,000 draws) writes `outputs/`, the README findings block and `docs/llm_validation.md`. The full-run `outputs/summary.json` is committed so CI can check the README numbers against it; an opt-in slow test (`FULL_RUN=1`) checks that a fresh full run reproduces it exactly. Number formatting lives in one function, `src/report.fmt`.

### D17 and D21 Capacity factor and age
On 107 US reactors (2,291 reactor-years after the validity cap of 1.05) the age slope is +0.9 pp per decade, 95% interval −0.0 to +1.6, and adding age gives a negligible gain in cross-validated R² (−0.0023 against −0.0034 without age): neither model predicts capacity factor out of sample. The result is not significant at caps 1.00, 1.03 or 1.05, and a positive slope could reflect survivorship (weak US units retired early). We therefore detect no statistically significant age effect. This is not proof that ageing has no effect, but it gives no basis for assuming a decline, so extended units keep their current capacity factor (`cf_delta` = 0) and the Monte Carlo never lets ageing improve output.

### D18 Replacement timing in A
The new build comes online at `max(start + 60, 2026 + ceil(build_years))`; any gap is supplied by the counterfactual. This affects 46 operating units (35.5 GW) within 10 years of age 60.

### D19 Grid and carbon paths
Every sourced milestone from 2030 (including 2035) is used, plus the 2025 EU baseline.

### D20 Priced vs reported emissions
Carbon is priced on direct emissions; emissions are reported on a lifecycle basis. Gas: 490 g reported, 370 g priced; renewables + storage priced on its gas firming share only; IEA grid paths are direct CO₂ and priced as they are.

### D22 Monte Carlo design
(a) LTO refusal and outage are drawn per reactor (independent Bernoulli per unit, dedicated RNG stream), not once for the whole fleet. (b) A policy world (STEPS/APS/NZE, equal weights, since no sourced probabilities exist) is drawn first; its carbon-price path and grid path go together; the counterfactual is gas, renewables + storage or that world's grid with equal weights. Probabilities are reported pooled and conditional on world and counterfactual, so readers can re-weight.

### D23 EPR2 schedule
EPR2 units commission from 2038 at 1.25-year intervals; lever effects count only unit-years inside 2026–2040.

### D24 Emissions gap
The gap is the modelled, system-level incremental replacement emissions against a French power-sector path scaled from SNBC targets. Replacement location is not modelled (the EU interconnected mix stands in), so it is a carbon-price sensitivity, not a territorial inventory and not an assessment of EDF against its own corporate target.

### D25 LLM refresh safety
A refresh with zero valid extractions does not overwrite the cache and exits non-zero; each record stores its serving model. With no verified gold rows, no accuracy is claimed.

### D26 Three-strategy reporting
Extension beats immediate replacement in every draw. Against closure the cost case is close (extension cheapest in 57% of draws; closure cheaper at 10% WACC), while extension emits less in 91% of draws (exceptions all in the NZE world). The roadmap's "no bridging period" is a planning objective, shown with the modelled residual gap.

### D27 Output publication
A full run writes the figures, the tables, `summary.json`, `llm_validation.md` and the README block in sequence. An interrupted run could leave a mixed set; the CI consistency test fails on any mismatch, and a rerun regenerates the set.

### D28 Local LLM runtime
Ollama runs in user space; `qwen2.5:7b` on CPU at about 0.5 tokens/s (~5 minutes per document). The client timeout is a parameter (default 900 s, `OLLAMA_TIMEOUT`).

### D29–D31 Gold set and scoring
The reference labels in `data/llm/gold.csv` were initially drafted and cross-checked with AI assistance: Claude drafted each label from the source texts, and a separate Claude review checked it against its quote without seeing the model's extractions (51 rows accepted, 1 rejected; column `checked_by`). The project team then manually reviewed and confirmed the labels, source excerpts and disputed items against the sources and the extraction definitions (column `team_review`). That review confirmed the existing labels and did not change any score. Accuracy is reported as overall field-match accuracy with its Beta(1,1) interval, plus numeric-cost matches and a per-field table. Gold labels were never edited after seeing the model's output, except through the end-date re-check in section 5 (Q4), which was done blind to the model's answers. The first scoring (34/51) is kept in `data/llm/scoring_history.csv`; the current score is 36/51 (71%, 95% interval 57–81%).

## 5. Resolved questions

- **Q1 Capacity-factor source.** PRIS cannot be scripted, so the open US EIA per-unit data feed the regression and the PRIS adapter is kept (D15).
- **Q2 Overrun and deflator.** EDF's EPR2 estimate has already risen 1.41× before the investment decision, so applying the historical median overrun (3.28×) would double-count. Central overrun 1.5× with a 1.0–4.13× range in the Monte Carlo; France HICP.
- **Q3 LLM runtime.** Ollama installed in user space, no sudo (D28).
- **Q4 End-date labels.** The prompt asks for the end of works, but several gold rows recorded the end of extended operation. A separate Claude review re-checked every end-date row against the prompt's definition without seeing the model's answers (Darlington 2055 → 2026, Bruce 2064 → 2023, Borssele and St. Lucie blank). Score 34/51 → 36/51.
- **Q5 EPR2 end date.** The gold `end_date` for the EPR2 programme is 2038, the commissioning target of the first of six units; under the prompt's rule a blank would arguably be correct. In its manual review the project team confirmed keeping the current label with this ambiguity disclosed; that review was not blind, since the results were already known. The alternative score is reported as a sensitivity: with the label blanked it is 35/51 (69%, 55–80%).

## 6. What the tests check and what people checked

The automated tests (`pytest`, run in CI) check internal consistency and reproducibility: cost formulas against hand-calculated examples, equal energy across scenarios, emissions and carbon pricing, identical results for the same seed, that every published number matches `outputs/summary.json`, that the LLM scores recompute from the committed gold set and extraction cache, and that every gold quote appears in its source extract. The tests do not check the original publications. Checking labels, source excerpts, citations, key model inputs, assumptions and disputed items against the sources was done manually by the project team.
