# Research notes and sources

Every row in `data/raw/assumptions_sources.csv` has a `source_key`. Each key is listed under **Sources** below with its full citation, URL and access date. All sources were accessed on **2026-12-02**. Monetary values are in **EUR 2025 real** unless the row's unit says otherwise.

## Conventions

- **Exchange rate.** One rate is used: `usd_to_eur` = 0.885 EUR per USD. This is the inverse of the ECB 2025 annual average of 1.1300 USD/EUR.
- **USD values.** Inflate to USD 2025 with US CPI-U (BLS), then convert at 0.885. The combined factors are:
  - USD 2019 → EUR 2025: × 1.1144
  - USD 2021 → EUR 2025: × 1.0514
  - USD 2023 → EUR 2025: × 0.9350
- **EUR values.** Inflate with the **France HICP** annual index (Eurostat `prc_hicp_aind`, geo=FR). The client is EDF and most euro costs are French. The euro-area (EA20) factors are recorded as reference rows (`hicp_ea_*`); they are 2–4% higher for 2020–2023 bases.
  - The Cour des comptes uses its own index. It turns EUR 67.4bn (2020) into EUR 79.9bn (2023); France HICP would give 76.9bn for 2023 and 79.5bn for 2025.
- **GBP values.** No GBP amount is converted to EUR. Hinkley Point C enters only as dimensionless overrun and build-time ratios, so no `gbp_to_eur` row is needed.
- **Labels.** `spec_default` marks a value fixed by the project scope and defaults in `docs/methodology.md`. `team_estimate` marks a reasoned estimate where no direct source exists; the reasoning is given in the row notes and below.
- **Ranges.** Every row has `low` and `high`. They equal `value` when the source gives a point value.

## Sources

| source_key | Citation | URL | Accessed |
|---|---|---|---|
| ajc_vogtle_2024 | Atlanta Journal-Constitution, "The numbers behind Georgia's new nuclear reactors" (2024). Vogtle 3–4 total ~USD 35bn vs USD 14bn original estimate. | https://www.ajc.com/news/the-numbers-behind-georgias-new-nuclear-reactors/YXX5GAGKFNDMNJHHKPXTZ6FNYA | 2026-12-02 |
| asnr_2025_dc016 | ASNR, Décision n° 2025-DC-016 du 1er juillet 2025 (generic phase of the 4th periodic review of EDF 1300 MWe reactors). | https://www.asn.fr/content/download/204742/file/2025-DC-016.pdf | 2026-12-02 |
| bls_cpi_u | US Bureau of Labor Statistics, CPI-U, US city average, all items (CUUR0000SA0), annual averages 2019–2025 (public API v1). | https://api.bls.gov/publicAPI/v1/timeseries/data/CUUR0000SA0 | 2026-12-02 |
| bmuv_2023 | German Federal Environment Ministry (BMUV), "Germany brings era of nuclear power to an end", press release, April 2023. | https://www.bundesumweltministerium.de/PM10553-1 | 2026-12-02 |
| ccomptes_2025_epr | Cour des comptes, *La filière EPR : une dynamique nouvelle, des risques persistants*, rapport public thématique, January 2025. | https://www.vie-publique.fr/files/rapport/pdf/296839.pdf | 2026-12-02 |
| ccomptes_2025_maintenance | Cour des comptes, *La maintenance du parc électronucléaire d'EDF en France, exercices 2014 et suivants*, rapport S2025-1528 (deliberated 16 Jul 2025, published Nov 2025). Covers the Grand Carénage. | https://www.vie-publique.fr/files/rapport/pdf/300993.pdf | 2026-12-02 |
| cndp_epr2_gravelines_2024 | EDF/RTE, *Gravelines – Construction plan for a pair of EPR2 reactors*, summary of the project owners' file, CNDP public debate 2024–25. | https://debatpublic.fr/sites/default/files/2024-08/EPR2-GRAVELINES-SYNTHESE-EN.pdf | 2026-12-02 |
| doe_80club_2026 | US DOE Office of Nuclear Energy, "The 80 Club: Celebrating America's longest-serving nuclear reactors", 5 Aug 2026. | https://www.energy.gov/ne/articles/80-club-celebrating-americas-longest-serving-nuclear-reactors | 2026-12-02 |
| ec_2040_target | European Commission, DG CLIMA, "2040 climate target" (Climate Law amendment adopted March 2026). See also the European Parliament press release 20260205IPR33620. | https://climate.ec.europa.eu/eu-action/climate-strategies-targets/2040-climate-target_en | 2026-12-02 |
| ec_qremo_q4_2025 | European Commission, DG ENER Market Observatory, *Quarterly Report on European Electricity Markets*, vol. 18 issue 4 (Q4 2025). | https://energy.ec.europa.eu/document/download/7c85cf00-e194-4145-866e-70b27bb40e98_en?filename=New%20Quarterly%20Report%20on%20European%20Electricity%20Markets%20Q4%202025%20-%20AA.pdf | 2026-12-02 |
| ec_qrgas_q4_2025 | European Commission, DG ENER Market Observatory, *Quarterly Report on European Gas Markets*, Q4 2025. | https://energy.ec.europa.eu/document/download/73b16f0c-1c65-478f-a004-d991d8bd0b2f_en?filename=New%20Quarterly%20Report%20on%20European%20Gas%20Markets%20Q4%202025-AA.pdf | 2026-12-02 |
| ecb_exr_2025 | European Central Bank, euro foreign exchange reference rates, series EXR.A.USD.EUR.SP00.A (annual average). | https://data-api.ecb.europa.eu/service/data/EXR/A.USD.EUR.SP00.A?format=csvdata | 2026-12-02 |
| edf_capn_2025 | EDF, Nuclear production allocation contracts (CAPN) call for expression of interest, presentation, July 2025 (c.1800 MW, ~10 TWh/yr from 1 Jan 2027, 10-15 yr). | https://www.edf.fr/sites/groupe/files/2025-07/edfgroup_doaat_ami-capn_presentation_202507_en.pdf | 2026-12-02 |
| edf_modulation_2026 | EDF, report on the modulation of its fleet (16 Feb 2026) and press release "The EDF group shares the key findings of its report on the modulation of its fleet" (15 TWh in 2019, >30 TWh in 2024, 33 TWh in 2025). | https://www.edf.fr/sites/groupe/files/2026-02/2026_02_16_ETUDE_MODULATION.pdf | 2026-12-02 |
| hellowatt_edf_uprate_2026 | Hellowatt, "Faire du neuf avec du vieux : le plan inattendu d'EDF pour le nucléaire" (2026). Secondary source on the board-approved ~35 MWe/unit uprate of 11 900 MW reactors and the 1300 MWe boiler study. | https://www.hellowatt.fr/blog/plan-edf-vieux-reacteurs-nucleaires/ | 2026-12-02 |
| state_edf_2023 | World Nuclear News, "Agreement on post-ARENH nuclear electricity pricing" (Nov 2023): ~EUR 70/MWh average, ARENH EUR 42/MWh, thresholds ~EUR 78-80 and 110/MWh. See also pv magazine, 15 Nov 2023. | https://world-nuclear-news.org/Articles/Agreement-on-post-ARENH-nuclear-electricity-pricin | 2026-12-02 |
| edf_epr2_2025 | EDF, "EDF shares its forecasted cost estimate of the EPR2 programme for €72.8bn", press release, 18 Dec 2025. Also reported by WNN: https://world-nuclear-news.org/articles/edf-estimates-epr2-programme-costs-at-eur728-billion | https://www.edf.fr/en/the-edf-group/dedicated-sections/journalists/all-press-releases/edf-shares-its-forecasted-cost-estimate-of-the-epr2-programme-for-eu728bn | 2026-12-02 |
| edf_hpc_2024 | EDF, "Hinkley Point C project update", press release, 23 Jan 2024. | https://www.edf.fr/en/the-edf-group/dedicated-sections/journalists/all-press-releases/hinkley-point-c-project-update-1 | 2026-12-02 |
| edf_opendata_kd | EDF Open Data, *Disponibilité du parc nucléaire d'EDF SA – depuis 2002*, Licence Ouverte 2.0. Fleet-level Kd by year. | https://opendata.edf.fr/api/explore/v2.1/catalog/datasets/disponibilite-du-parc-nucleaire-d-edf-sa-depuis-2002/records?limit=30 | 2026-12-02 |
| engie_be_lto | ENGIE Electrabel, "What was agreed between ENGIE and the Belgian government on the 10-year operating extension of Doel 4 and Tihange 3?" (FAQ). | https://nuclear.engie-electrabel.be/en/nuclear-energy/key-questions-about-nuclear-power-plants/if-end-2021-it-turns-out-we-still-need | 2026-12-02 |
| euronews_ol3_2023 | Euronews, "Finland's new nuclear reactor: what does it mean for climate goals and energy security?", 17 Apr 2023. Final cost ~EUR 11bn. | https://www.euronews.com/green/2023/04/17/finlands-new-nuclear-reactor-what-does-it-mean-for-climate-goals-and-energy-security | 2026-12-02 |
| eurostat_hicp | Eurostat, HICP annual average indices (2015=100), dataset `prc_hicp_aind`, CP00, geo FR and EA20. | https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/prc_hicp_aind?format=JSON&geo=FR&coicop=CP00&unit=INX_A_AVG | 2026-12-02 |
| gem_2026 | Global Energy Monitor, *Global Nuclear Power Tracker*, August 2026 release, CC BY 4.0. Committed as `data/raw/Global-Nuclear-Power-Tracker-August-2026.xlsx`. | https://globalenergymonitor.org/projects/global-nuclear-power-tracker/ | 2026-12-02 |
| iea_2022_nuclear | IEA (2022), *Nuclear Power and Secure Energy Transitions: From Today's Challenges to Tomorrow's Clean Energy Systems*, executive summary. | https://www.iea.org/reports/nuclear-power-and-secure-energy-transitions/executive-summary | 2026-12-02 |
| iea_2025_newera | IEA (2025), *The Path to a New Era for Nuclear Energy*. Cited through ccomptes_2025_maintenance Annex 8, p.120 (LTO USD 500–1100/kW, WACC 6%, nuclear CF 75–90%). | https://www.iea.org/reports/the-path-to-a-new-era-for-nuclear-energy | 2026-12-02 |
| iea_weo_2024 | IEA (2024), *World Energy Outlook 2024*, CC BY 4.0. Annex A Tables A.3–A.4, A.16, A.30; Annex B Tables B.2, B.4a; Fig. 3.26 text. | https://iea.blob.core.windows.net/assets/140a0470-5b90-4922-a0e9-838b3ac6918c/WorldEnergyOutlook2024.pdf | 2026-12-02 |
| ieanea_2020 | IEA & OECD-NEA (2020), *Projected Costs of Generating Electricity – 2020 Edition*. Page numbers are printed page numbers. | https://iea.blob.core.windows.net/assets/ae17da3d-e8a5-4163-a3ec-2e6fb0b5677d/Projected-Costs-of-Generating-Electricity-2020.pdf | 2026-12-02 |
| ipcc_ar5_wg3_a3 | Schlömer S. et al. (2014), Annex III: Technology-specific cost and performance parameters. In: *Climate Change 2014: Mitigation*, IPCC AR5 WGIII, Cambridge University Press, Table A.III.2. | https://www.ipcc.ch/site/assets/uploads/2018/02/ipcc_wg3_ar5_annex-iii.pdf | 2026-12-02 |
| jarvis_2019 | Jarvis S., Deschenes O., Jha A. (2019), "The Private and External Costs of Germany's Nuclear Phase-Out", NBER WP 26598; published in *J. European Economic Association* 20(3):1311–1346 (2022). | https://www.nber.org/system/files/working_papers/w26598/w26598.pdf | 2026-12-02 |
| lazard_2026 | Lazard (2026), *Levelized Cost of Energy+ (LCOE+)*, LCOE v19.0 incl. Cost of Firming Intermittency. | https://www.lazard.com/media/kcfconhf/lazards-lcoeplus_vf.pdf | 2026-12-02 |
| nao_hpc_2017 | UK National Audit Office (2017), *Hinkley Point C*, HC 40, June 2017. | https://www.nao.org.uk/wp-content/uploads/2017/06/Hinkley-Point-C.pdf | 2026-12-02 |
| rte_be_2025 | RTE, *Bilan électrique 2025*, chapter "GHG emissions" (published 2026). | https://analysesetdonnees.rte-france.com/en/annual-review-2025/ghg-emissions | 2026-12-02 |
| snbc3_2026 | Ministère de la Transition écologique, *Stratégie nationale bas-carbone 3 – Résumé* (July 2026; adopted 15 Jul 2026). | https://www.ecologie.gouv.fr/sites/default/files/documents/SNBC3-Resume-Juillet2026-numerique.pdf | 2026-12-02 |
| spec_default | Project scope and defaults, `docs/methodology.md` (sections 1–3). | docs/methodology.md (repository) | 2026-12-02 |
| team_estimate | Reasoned estimate by the project team; the reasoning is in the CSV notes and in the topic paragraphs below. | — | 2026-12-02 |
| wna_db_fl3 | World Nuclear Association, Reactor Database, Flamanville 3. | https://world-nuclear.org/nuclear-reactor-database/details/flamanville-3 | 2026-12-02 |
| wna_wnor_2026 | World Nuclear Association, *World Nuclear Outlook Report 2026*, "Global highlights for 2025". | https://world-nuclear.org/our-association/publications/world-nuclear-outlook-report/global-highlights-for-2025-world-nuclear-outlook-report-2026 | 2026-12-02 |
| wna_wnpr_2025 | World Nuclear Association, *World Nuclear Performance Report 2025*. | https://world-nuclear.org/news-and-media/press-statements/world-nuclear-performance-report-2025-nuclear-delivers-record-breaking-year-in-electricity-generation | 2026-12-02 |
| wnn_be_2025 | World Nuclear News, "Deal finalised for Belgian reactor restarts in November", 17 Mar 2025. | https://wnn.world-nuclear.org/articles/deal-finalised-for-belgian-reactor-restarts-in-november | 2026-12-02 |
| wnn_ol3_2023 | World Nuclear News, "Finnish EPR enters regular electricity production", Apr 2023. | https://wnn.world-nuclear.org/articles/finnish-epr-enters-regular-electricity-production | 2026-12-02 |

## Topics

### New-build cost, overrun and build time

**Overnight cost.** `newbuild_overnight_per_kw` is 8,569 EUR/kW. It comes from EDF's December 2025 EPR2 estimate:
- EUR 72.8bn (2020) × 1.1794 = EUR 85.9bn (2025).
- Spread over 6 × 1,670 MWe.

The estimate history is EUR 51.7bn (2022) → 67.4bn (2023) → 72.8bn (2025), all in constant 2020 euros and all overnight.
- **Low (4,472 EUR/kW):** the IEA/NEA 2020 France EPR figure, which is optimistic. IEA WEO 2024 puts EU nuclear at 6,171 EUR/kW today and 4,769 EUR/kW in 2030.
- **High (10,077 EUR/kW):** the realised Flamanville 3 overnight construction cost.

**Overrun multiplier.** Final cost divided by the cost estimate at decision time:

| Project | Overrun | Basis |
|---|---|---|
| Flamanville 3 | 4.06 | constant 2015 euros, construction cost |
| Olkiluoto 3 | 4.13 | vendors' cost, nominal |
| Vogtle 3–4 | 2.5 | nominal, incl. financing |
| Hinkley Point C | 1.81 | ongoing |

The historical median is 3.28. Applying 3.28 to an estimate that has already absorbed a 1.41× pre-FID escalation would double-count, and EPR2 is a series build rather than a first-of-a-kind. `overrun_multiplier` therefore uses central 1.5, low 1.0 and high 4.13 (the worst historical case). This is a judgement, labelled `team_estimate`, and confirmed by the project team (`docs/methodology.md`, Q2).

**Build time.** `build_years` is 10 years, with low 7 and high 17:
- Central: the EPR2 plan runs from first concrete in Sep 2028 to Penly 1 in Jul 2038, about 9.8 years. Vogtle 3/4 took 10.1–10.3 years.
- Low: the IEA/NEA 7-year convention.
- High: Flamanville 3 at 17.05 years.

**Spend profile.** IEA/NEA assumes linear spend. The spec asks for an S-curve. A symmetric Beta(2,2) spend profile over `build_years` is the suggested default; this is a modelling choice, not a sourced number.

### Long-term operation (LTO) cost

**Capex.** `lto_capex_per_kw` is 1,125 EUR/kW:
- Grand Carénage phase 2022–2035 = 66bn EUR 2022, over 64.04 GW of GEM gross capacity (56 units, Flamanville 3 excluded).
- Low (526 EUR/kW): the IEA 2022 floor of USD 500/kW.
- High (1,717 EUR/kW): the full 2014–2035 programme of EUR 100.8bn, which also includes post-Fukushima work.

Cross-checks:
- IEA/NEA 2020 France LTO: 701 EUR/kW.
- Belgian Doel 4/Tihange 3: about 770–960 EUR/kW for 10 years.
- The Cour's 13.3 EUR 2023/MWh capex, levelised at 7% over 20 years at 70% CF, implies about 890 EUR/kW.

**Levelised cost.** The Cour des comptes puts the levelised extension cost at 50.8 EUR 2023/MWh (40 → 60 years, 7% discount rate). That is far below EPR2 at 79.9 EUR 2020/MWh at a 4% cost of capital.

**Fixed O&M.** 118 EUR/kW-yr, from IEA/NEA 2020 France. The high of 136 EUR/kW-yr is derived from the Cour's LTO opex of 31.6 EUR 2023/MWh net of fuel. Variable O&M is set to 0 because IEA/NEA reports a single O&M figure.

**Fuel.** 10.4 EUR/MWh, from IEA/NEA 2020.

### LTO failure and outage risk (estimates)

No source gives a probability that a ten-year review fails, so `p_lto_fail` is a labelled estimate: 0.03, with low 0 and high 0.10.
- **Evidence that refusal is rare:**
  - ASN's 23 Feb 2021 generic decision allowed all 32 of the 900 MW units to continue past 40 years.
  - ASNR decision 2025-DC-016 does the same for the 1300 MW units.
  - The Cour notes that no US subsequent licence renewal has been refused.
- **Evidence that it is not zero:**
  - Doel 3 and Tihange 2 had flaw indications and closed in 2022–23.
  - Generic defects do happen: the 2016 carbon segregation issue and the 2021–22 stress corrosion, which cost about 90–95 TWh, or 25.5% of output, in 2022.

The outage terms come from the Cour's tables:
- **`p_lto_outage` = 0.33.** In 2 of the 6 VD4 cohort-years from 2019 to 2024, the mean overrun exceeded 90 days.
- **`lto_outage_years` = 0.34 (124 days).** Low 0.17 is the mean VD4 overrun of 63 days. High 1.86 is the 1300 MW VD3 overrun of 680 days in 2015.

Fleet-level supporting rows give the alternative fleet-wide framing:
- `edf_outage_extension_loss_frac`: Kipr averaged 6.2% over 2015–2024.
- `edf_generic_defect_annual_prob`: 0.18 per year.

### Capacity factor

**EDF (`cf_ref_edf`).** 0.70, matching EDF's central case of about 360 TWh and the Cour's LTO costing assumption.
- Range: 0.519 (Kp in 2022) to 0.776 (Kp in 2005).
- 2024: Kp 67.2%, Kd 74.1%. 2025: Kd 76.9%, output 373 TWh.
- EDF's load factor is structurally below the global average because of load-following and long outages.

**Global.** 83.7% in 2025 and 82.9% in 2024 (WNA). WNA reports no age-related decline, which the regression in this project tests independently.

**New build (`cf_new`).** 0.85 (IEA/NEA standard), with range 0.75–0.90.

### Discount rate

**`wacc` = 5% real** (spec default), with sensitivity 3–10% matching IEA/NEA's 3/7/10% real.

Disagreement in the sources:
- The French government costed EPR2 at a 1/4/7% cost of capital, with 4% central. The state loan covers at least 50% of construction.
- The Cour discounts LTO at 7%.
- IEA 2025 uses 6% for LTO.

5% sits within this band.

### Emission factors

The values are the IPCC lifecycle medians (min/median/max ranges kept as low/high):

| Technology | Median gCO2e/kWh |
|---|---|
| Nuclear | 12 |
| Gas CCGT | 490 |
| Wind onshore | 11 |
| Wind offshore | 12 |
| Utility PV | 48 |
| Coal | 820 |

Gas direct (stack) emissions are 370 g/kWh. The EU ETS applies to direct emissions, so the carbon price should be applied to 370 g, while lifecycle CO2 is reported at 490 g.

These medians come from **AR5** WGIII Annex III Table A.III.2. AR6 WGIII did not publish a new lifecycle table, and AR6 Ch. 6 cites the same body of literature. The spec's "AR6 Annex III" label is therefore inaccurate, though the numbers it quotes are correct.

The renewables + storage counterfactual uses:
- 50/50 wind/PV.
- A 10% gas firming share (range 5–20%), a team estimate.
- No battery lifecycle adder, because no IPCC median exists for it.

### Grid intensity paths

**Source.** IEA WEO 2024, Annex A, EU rows: electricity-and-heat CO2 (Table A.30) divided by electricity generation (Table A.16). Because heat CO2 is included, the result overstates power-only intensity: 240 g in 2023, against RTE's EU+ figure of 175 g in 2025.

**Years.** The WEO gives 2030, 2035 and 2050. The 2040 values are linear interpolations between 2035 and 2050.

**NZE.** There is no EU table for NZE. The 2030 value is derived by scaling EU APS 2030 by the world NZE/APS ratio. From 2035 the value is 0, because the WEO states that advanced-economy power systems reach net zero by 2035.

**WEO 2025.** WEO 2025 replaced APS with a Current Policies Scenario, so WEO 2024 is used to keep STEPS, APS and NZE consistent.

**France.** 19.6 g/kWh in 2025 for generation (29.0 lifecycle). Power-sector emissions were 10.9 Mt in 2025.

### Counterfactual costs

**Gas CCGT (`cost_gas_ccgt_per_mwh`).** 75.5 EUR/MWh, excluding carbon:
- Non-fuel cost: 15.5 EUR/MWh, from IEA/NEA Italy CCGT.
- Fuel: 2025 TTF average of 36 EUR/MWh at 60% efficiency.
- Range 45–114 EUR/MWh, from Lazard v19.

**Renewables + storage firmed (`cost_renewables_storage_per_mwh`).** 96 EUR/MWh, range 54–140. Source: Lazard v19 PV + storage and its firming-cost analysis. These are US data and are a cross-check-quality source, as the spec intends Lazard to be.

**Grid purchase (`cost_grid_per_mwh`).** 85 EUR/MWh, the EU Power Benchmark average for 2025. Range 75–122 EUR/MWh, from the IEA STEPS EU average generation cost.

### Carbon prices

**Flat scenarios.** 50, 100 and 150 EUR/t, per the spec. For context, the EU ETS averaged 73 EUR/t in 2025.

**IEA paths (WEO 2024 Table B.2, USD 2023 × 0.935), in EUR/t:**

| Scenario | 2030 | 2040 | 2050 |
|---|---|---|---|
| STEPS (EU) | 131 | 139 | 148 |
| APS (advanced economies) | 126 | 164 | 187 |
| NZE (advanced economies) | 131 | 192 | 234 |

The 2035 values are also in the CSV.

### Fleet context, targets and peers

**Fleet figures.** Computed from the committed GEM file:
- 424 operating units, 407.8 GW gross.
- 44.4% of capacity (181.0 GW) is aged 40 or more.
- France: 57 units, 65.69 GW gross, median age 41.

GEM has **no grid-connection date for Flamanville 3**, which was connected on 21 Dec 2024 according to WNA. Under AC1.5 it will be dropped from build-time statistics.

**Targets.**
- EU 2040: −90% net vs 1990, adopted March 2026, of which up to 5 points can come from international credits.
- SNBC 3 (July 2026): −50% gross by 2030. Energy sector at 31 Mt in 2024, with targets of 25 Mt in 2030 and 3 Mt in 2050.

**Peers.**
- **US:** 25 reactors hold licences to operate to 80 years (DOE, June 2026).
- **Belgium:** Doel 4 and Tihange 3 have a 10-year extension to 2035, with EUR 1.6–2.0bn of works.
- **Germany:** the last 4.06 GW net shut on 15 Apr 2023. Jarvis et al. estimate the post-2011 phase-out added 36.3 Mt CO2 per year. The working paper puts the social cost at about USD 12bn per year; the 2022 journal version puts it at EUR 3–8bn.

## Capacity-factor data

**Problem.** IAEA PRIS (`https://pris.iaea.org/PRIS/home.aspx`) now serves the JavaScript "PRIS Analytics" app.
- It returns HTTP 200, but only as an app shell.
- No documented export or API was found.
- The IAEA terms-of-use page could not be retrieved (HTTP 402), so its reuse and automated-access terms are **unverified**.

Under §6 of the spec, if PRIS is used at all it must be a manual export, documented and committed.

**Recommended alternative: US EIA "Monthly Nuclear Utility Generation by State and Reactor".**
- **Licence:** US federal government data, public domain. EIA's copyright policy states that its data are public domain; cite EIA as the source.
- **Coverage:** about 95–100 US reactors per year from 2003 to 2025, plus a partial 2026 file. That gives roughly 2,200 reactor-years spanning ages 0–55+, which is enough for a grouped-CV regression on age.
- **Format:** one sheet with 5 header rows, then `State | Plant ID | Plant Name | Unit ID | January … December` in MWh.
- **Capacity factor:** annual CF = Σ monthly MWh / (MW × hours in year). Use net summer capacity per unit from EIA-860 or from GEM `Reference Net Capacity (MW)`.
- **Index page:** https://www.eia.gov/nuclear/generation/index.html

Download URLs, tested with curl on 2026-12-02 (no key, no login):

| URL | Result |
|---|---|
| `https://www.eia.gov/nuclear/generation/archive/xls/usreact24.xlsx` | HTTP 200, 30.6 kB |
| `https://www.eia.gov/nuclear/generation/archive/xls/usreact03.xls` | HTTP 200, 75.8 kB |
| `https://www.eia.gov/nuclear/generation/xls/usreact26.xlsx` | HTTP 200, 28.4 kB (current year) |

File naming:
- `usreactYY` with suffix `.xls` for older years and `.xlsx` from about 2019.
- Finished years live under `archive/xls/`; `xls/usreact24.xls` returns 404.
- The fetcher should try `.xlsx`, then `.xls`, under `archive/`.

**Mapping EIA units to GEM.** GEM uses `Project Name` (e.g. "Alvin W Vogtle nuclear power plant") plus `Unit Name` (e.g. "3"). EIA uses `Plant Name` (e.g. "Vogtle") plus `Unit ID`. The join needs a small committed crosswalk, `data/raw/eia_gem_crosswalk.csv`:
1. Normalise both names: lowercase, strip "nuclear power plant", "generating station" and punctuation.
2. Match on normalised plant name plus unit number.
3. Hand-fix the remainder; about 55 US plants exist, so this is a one-off task.

GEM supplies `Start Year` (and so age) for each unit.

**Secondary option: EIA-923 generator-level data.**
- URL: `https://www.eia.gov/electricity/data/eia923/archive/xls/f923_2023.zip`, HTTP 200, 22 MB.
- Sheet "Page 4 Generator Data" has monthly net generation by plant and generator ID.
- It is heavier, needs an EIA-860 join to filter nuclear, and the current-year path `.../eia923/xls/f923_2024.zip` returned an HTML page.

**Rejected or limited options.**
- **NRC Power Reactor Status Reports** (daily % power per unit, public domain): nrc.gov returned HTTP 403 to scripted requests, so they are not usable from a fetcher.
- **French per-unit data:**
  - ODRÉ `production-nette-nucleaire` (Licence Ouverte 2.0) is national aggregate only.
  - The EDF Open Data `disponibilite-du-parc-nucleaire-d-edf-sa-depuis-2002` dataset is fleet-level Kd by year (24 rows). It is useful for EDF context (Kd 2025 = 76.9%) but not for a regression.
  - Per-unit French production is available only from the RTE data portal (OAuth key) or ENTSO-E (token). Both are excluded by the spec's no-API-key rule.
- **Consequence:** the CF-vs-age regression will be estimated on US units. The analysis states this as a limitation for the transfer to EDF, which has lower load factors because of load-following and a distinct outage pattern. EDF fleet-level Kp/Kd (`ccomptes_2025_maintenance` Table 10) can serve as a level check.

## Levers

Rows for the EDF decarbonisation levers. Uprates: EDF's board approved a turbine-blade uprate of about 35 MWe on each of the 11 oldest 900 MW units (385 MWe, up to 1.6 TWh over 2026-2031); a 1300 MWe boiler study (~90 MW heat per unit) is not decided. No cost is published, so `uprate_capex_per_kw` is a `team_estimate` (EUR 1000/kW, 500-2000), far below the EPR2 overnight cost. Flexibility: EDF reports 33 TWh of nuclear modulation in 2025 (30+ in 2024); the share avoidable and the wear cost per MWh are `team_estimate` values (0.5 and EUR 5/MWh) because neither report quantifies them. Contracts: the CAPN offer is ~10 TWh/yr from 2027; its price is unpublished, so `ppa_price_eur_per_mwh` is a `team_estimate` bracketed by ARENH (EUR 42, nominal statutory) and the ~EUR 70 post-ARENH reference (inflated x1.0092 assuming 2024 euros, which we could not verify). Financing: the EPR2 state loan covers ~60% of cost over 35 years at an unpublished preferential rate and is under EC state-aid review, so `taxonomy_wacc_reduction` (1 pp, 0.5-2) is a `team_estimate`. `epr2_delay_years_scenario` (3, 0-7) is a judgement informed by Flamanville 3 being ~12 years late (`ccomptes_2025_epr`).
