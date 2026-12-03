# Setup: GitHub, scheduled refresh and Streamlit Cloud (about 15 minutes)

This repository is ready to push. Four account actions put it live; everything else is automated.

## 1. Create the GitHub repository (Tracker step 0.8)

1. Sign in at github.com → **New repository** → name `credit-sentinel-ai` → **Public** (simplest for evaluator access and free Actions minutes) → do **not** add a README, .gitignore or licence (they already exist) → **Create repository**.
2. On your laptop, unzip `credit-sentinel-ai.zip` (it includes the hidden `.git` folder with the full history). Easiest route: install **GitHub Desktop**, choose **File → Add local repository**, select the unzipped `credit-sentinel-ai` folder, then **Publish repository** (untick *Keep this code private*). Command-line route: open a terminal in the folder and run:

   ```bash
   git remote add origin https://github.com/<your-username>/credit-sentinel-ai.git
   git branch -M main
   git push -u origin main
   ```

   The history is already committed. If git asks for a password, use a GitHub personal access token or sign in through GitHub Desktop.
3. Paste the repository URL into the tracker (step 0.8, Evidence column).

## 2. Allow the workflows to commit refreshed data

Repository → **Settings → Actions → General → Workflow permissions** → select **Read and write permissions** → **Save**.

## 3. Add the LLM key as a secret (Tracker step 0.9)

1. Get one key: Claude API (console.anthropic.com → API keys) **or** Gemini API (aistudio.google.com → Get API key; has a free tier).
2. Repository → **Settings → Secrets and variables → Actions → New repository secret**:
   - Name `ANTHROPIC_API_KEY` (or `GEMINI_API_KEY`), value = your key.
3. Optional: under **Variables**, add `LLM_MODEL` to override the default model (defaults: `claude-sonnet-5-5`, `gemini-3.8-flash`; if Gemini reports the model is unavailable, set `gemini-3.5-flash-lite`).

Never paste the key into any file in the repository. Without a key the pipeline still runs; narratives fall back to the last verified version.

## 4. Run the workflows once

Repository → **Actions** → enable workflows if prompted → open **refresh-daily** → **Run workflow**. Repeat for **refresh-weekly**. Both should finish green and commit to `data/`. Scheduled runs then happen automatically:

| Workflow | When | What |
|---|---|---|
| refresh-daily | Weekdays 16:30 IST | Prices, market pillar, CDPS, narrative, alerts |
| refresh-weekly | Sunday 09:00 IST | Announcements, ratings, pledge, text flags, CDPS |
| refresh-results | Manual, or when a file lands in `data/raw/exports/` | Fundamentals and full recompute |
| ci | Every code push | Lint, tests, offline smoke run |

## 5. Deploy the dashboard on Streamlit Community Cloud

1. share.streamlit.io → sign in with GitHub → **Create app** → **Deploy a public app from GitHub**.
2. Repository `credit-sentinel-ai`, branch `main`, main file path `app/Home.py`.
3. **Advanced settings → Python 3.11**; **Secrets**: paste the contents of `.streamlit/secrets.toml.example` with your real key.
4. **Deploy.** Paste the app URL into the tracker (step 6.8 later; note it now in the README).

Each commit from the scheduled workflows redeploys the app, so the dashboard updates itself. Streamlit puts idle apps to sleep; open the URL before any demo or evaluation (Tracker step 10.3).

## Troubleshooting

| Symptom | Fix |
|---|---|
| Workflow fails at `git push` with 403 | Step 2 was skipped: set workflow permissions to read and write |
| `market` stage shows `stale` | Yahoo rate-limited the runner; it retries next day and keeps the last good data |
| Scheduled runs stopped | GitHub pauses schedules after 60 days without repository activity; any commit re-enables them |
| App shows "Scores appear here after..." | Expected until Phases 2–5 produce `data/processed/cdps_latest.csv` |
