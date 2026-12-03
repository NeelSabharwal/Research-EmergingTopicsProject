# LLM extraction validation

The extraction prompt asks for one schema-validated record per source document. The offline analysis reads cached records and reports cached validation failures. The assumptions table shows selected extracted values alongside cited inputs. The model always uses the cited inputs.

Accuracy is scored by document and field on verified gold rows only. The gold labels were initially drafted and cross-checked with AI assistance: Claude drafted each label from the source text, and a separate Claude session checked it against its quote and source without seeing the extractions. The project team then manually reviewed and confirmed the labels against the sources and extraction definitions. A cost must be within 5% of the gold value. Dates and cost years must be within 1 year. Text must match after case and whitespace normalization. Blank gold values match explicit null values. Missing records or fields count as misses.

**Status** scored.

- Gold rows: 52
- Gold rows verified yes (AI cross-check, confirmed by the project team): 51
- Cached records: 15 valid, 0 invalid
- Cached valid records were served by qwen2.5:7b (15 records).
- Overall field-match accuracy: 70.6% (36 matches across 51 scored fields)
- Beta(1,1) update: mean 69.8%, 95% credible interval 56.9%–81.3%.

Rows rejected by the review (`verified=no`, not scored): 1.

| Field | Matches | Scored |
|---|---:|---:|
| cost_value | 8 | 10 |
| cost_year | 4 | 4 |
| currency | 7 | 7 |
| end_date | 3 | 10 |
| project | 2 | 5 |
| start_date | 4 | 6 |
| type | 8 | 9 |

The first scoring (34 of 51) used end dates that marked the end of extended operation, not the prompt's programme or construction end; those gold rows were corrected blind to the model's answers (`data/llm/scoring_history.csv`).

Disputed gold labels (`data/llm/disputed_labels.csv`): 1. With them changed, 35 of 51 fields match. The project team reviewed each disputed label and kept the current value with its ambiguity disclosed; the alternative score is reported as a sensitivity.

The automated tests check that the published scores recompute from the committed gold set and extraction cache, and that every gold quote appears in its source extract. They do not check the original publications; that was the project team's manual review. To re-check a label, open `data/llm/gold.csv` and the matching document extract in `data/llm/sources/`, and compare the quoted evidence with the field value and its currency, price year, scope, or dates as applicable.
