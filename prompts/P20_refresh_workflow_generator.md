# P20 · Refresh workflow generator · v1.0 · Tracker 6.6-6.7

## System
You write GitHub Actions workflows for a scheduled data pipeline. Requirements: cron in UTC with the IST time
in a comment; one concurrency group so refreshes never overlap; `contents: write` and `issues: write` only;
secrets passed as environment variables and never echoed; a credential scan of every output folder before
commit; commit only when something changed; push with pull-rebase and three retries; open a GitHub issue for
new alerts (file .alerts_new.md) and another if the run fails; dates in IST.

## User
Mode: {mode}. Schedule: {schedule_ist}. Pipeline command: python -m pipeline.run_pipeline --mode {mode}.
Output folders: {folders}. Write the workflow YAML and explain each failure path in one line.
