# Production prompts

Prompts that the pipeline sends to the LLM live here, versioned, so every AI output can be
traced to the exact prompt text that produced it. Phase-wise prompts used while building the
project are recorded in the Prompt Logbook (P01–P24); the subset that runs inside the pipeline
is stored here.

| ID | File | Used by | Tracker step | Status |
|---|---|---|---|---|
| P06 | `P06_auditor_report_extractor.md` | `pipeline/ai_extract.py` | 5.1 | to write |
| P07 | `P07_rpt_contingent_extractor.md` | `pipeline/ai_extract.py` | 5.1 | to write |
| P08 | `P08_rating_rationale_parser.md` | `pipeline/ai_extract.py` | 5.1 | to write |
| P12 | `P12_red_flag_classifier.md` | `pipeline/ai_textflags.py` | 5.2 | to write |
| P16 | `P16_credit_memo.md` | `pipeline/ai_memo.py` | 5.7 | draft v0.1 |
| P17 | `P17_self_verification.md` | `pipeline/guard.py` | 5.8 | to write |

**Pattern (Guideline §6.4):** Role · Context · Data contract · Task · Constraints · Output schema · Self-check.
Temperature at or below 0.2. Bump the version in the file header whenever wording changes and
note the change in the Prompt Logbook.
