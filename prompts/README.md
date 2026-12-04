# Production prompts

Prompts that the pipeline sends to the LLM live here, versioned, so every AI output can be
traced to the exact prompt text that produced it. Phase-wise prompts used while building the
project are recorded in the Prompt Logbook (P01–P24); the subset that runs inside the pipeline
is stored here.

| ID | File | Used by | Tracker step | Status |
|---|---|---|---|---|
| P12 | `P12_red_flag_classifier.md` | `pipeline/ai_textflags.py` (A2) | 5.2 | v1.0 frozen |
| P13 | `P13_disclosure_extractor.md` | `pipeline/ai_extract.py` (A1) | 5.1 | v1.2 frozen (replaces the planned P06–P08 extractors) |
| P16 | `P16_credit_memo.md` | `pipeline/ai_memo.py` (A5) | 5.7 | v1.0 frozen |
| P17 | `P17_self_verification.md` | `pipeline/guard.py`, `pipeline/reliability.py` (A6) | 5.8 | v1.0 frozen (deterministic checklist) |
| P18 | `P18_dashboard_ux_critic.md` | build: Cockpit review (10-second test) | 6.1 | v1.0 |
| P19 | `P19_streamlit_page_generator.md` | build: `app/` pages | 6.2-6.5 | v1.0 |
| P20 | `P20_refresh_workflow_generator.md` | build: `.github/workflows/refresh_*.yml` | 6.6-6.7 | v1.0 |
| P21 | `P21_decision_covenant_recommender.md` | build: credit view and memo decision section | 7.1 | v1.0 |
| P22 | `P22_red_team.md` | build: red-team review of the credit view | 7.6 | v1.0 |

Logbook IDs P06–P08 remain the Phase 2 data-collection prompts; the extraction agent uses one schema (P13) instead of
three separate production prompts. P14 (anomaly design) and P15 (CDPS engine, calibration and back-test) are build
prompts recorded only in the Prompt Logbook.

**Pattern (Guideline §6.4):** Role · Context · Data contract · Task · Constraints · Output schema · Self-check.
Temperature at or below 0.2. Bump the version in the file header whenever wording changes and
note the change in the Prompt Logbook.
