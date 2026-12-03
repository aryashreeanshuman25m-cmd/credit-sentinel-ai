# P17 · Reliability guard and verification checklist · v1.0 (frozen at Tracker step 5.9)

The guard is deterministic code (`pipeline/guard.py`, `pipeline/reliability.py`); it is not an LLM call, so it cannot
be talked out of a failure. This file records the checks it applies so that the Prompt Logbook can cite one ID.

## Checks applied to every AI output
| # | Check | Applies to | Rule | Action on failure |
|---|---|---|---|---|
| 1 | Numeric | A5 memo | every number in the text equals a value in the facts JSON within ±0.5% (a % may match a fraction; plain numbers must match as stated; years and counts 0–10 ignored; numbers inside threshold strings are read) | narrative not published; template text shown |
| 2 | Direction | A5 memo | a sentence that names one tracked metric (CDPS, revenue, receivables, borrowings, DSO, PAT) and a value-direction word (rose, fell, increased, declined, higher, lower) must agree with the sign of the change in the facts | narrative not published |
| 3 | Library | A5 memo | covenant IDs must exist in `config/covenants.yaml` | narrative not published |
| 4 | Period | A1 extraction | `fy_end_of_report` must equal the requested year end | record rejected, sent to review |
| 5 | Schema | A1, A2 | reply must parse as the JSON schema in the prompt | re-run; counted in schema compliance |
| 6 | Dual run | A1, A2, A5 | two runs of the same prompt agree on structured fields (target ≥ 90%) | disagreements go to the analyst queue |
| 7 | Cross-check | A2 | lexicon baseline vs LLM label | disagreements go to the analyst queue |
| 8 | Stability | A3 | Spearman rank correlation of anomaly scores across two seeds ≥ 0.9 | review |
| 9 | Sign-off | all | analyst records accept/reject in `data/raw/ai/signoff.csv` | shown as pending on the Methodology page |

## Optional LLM self-check (appended to P13 and P16)
"Before answering, re-read every number you wrote against DATA (or the page) and confirm the unit, the period and the
sign. If a number is not in DATA, remove it or write 'insufficient data'."
