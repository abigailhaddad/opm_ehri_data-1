# EHRI Federal Workforce Data Pipeline

This repo mirrors OPM/EHRI federal workforce data to a single HuggingFace dataset (`impactproject/opm-ehri-data`) and opens a GitHub Issue for each new release. This fork also has the "EHRI data releases" newsletter email (`opm_digest/`, `.github/workflows/opm_digest.yml`).

## What This Does

Pulls three datasets from OPM's official public API (`https://data.opm.gov/api/v1/files`, launched July 2026):
- **Accessions**: New federal hires (~60 KiB–1 MiB/month parquet)
- **Separations**: Federal employee departures (~100 KiB–4 MiB/month parquet)
- **Employment**: Full federal workforce snapshot (~26–75 MiB/month parquet)

The API serves parquet directly (zstd-compressed, all columns typed as string), so there's no scraping and no format conversion. All files go into one HF repo, named by their OPM source and version (e.g. `accessions/accessions_202511_v3.parquet`).

HuggingFace's role is the *queryable, throttle-free mirror* plus the diff/email value-add — the API is the durable source, but it's file-download-only (no content querying) and rate-limited.

## Key Files

- `run_daily.py` — Daily pipeline entry point (what the GitHub Action runs): list API → diff vs manifest → download new parquet → batch-commit to HF → diff/issue
- `opm_pipeline/` — Core package: config, `api` (OPM API client), converter (parquet metadata), uploader, manifest, differ, reporter
- `metadata/file_manifest.json` — Tracks what's been mirrored (version, publishDate, row counts, columns); used for globally-new column detection
- `.github/workflows/daily_check.yml` — Daily cron at 14:00 UTC (~10 AM ET) + hourly on days 1–7 (OPM's monthly drop can land any hour)
- `demo.ipynb` — Public demo notebook (Colab-compatible) for exploring the data

## Technical Details

- Files come from the API already as parquet (zstd, all columns string) — no CSV, no Playwright, no conversion
- API endpoints: `GET /api/v1/files/{dataset}?current=true` (JSON list) and `GET /api/v1/files/{dataset}/{year}/{month}/{version}/download` (parquet). `dataset` ∈ accessions|separations|employment
- The API also exposes full history back to 2005 and every prior version (`current=false`), so a re-backfill is just `get_site_manifest` without the current filter — no dedicated backfill script needed
- HF org hardcoded to `impactproject` in `opm_pipeline/config.py`

## Email

`daily_check.yml` sends no email in this fork. Impact-Map's Buttondown step and `send_email.py` were removed: they sent every new release to the whole Buttondown list with no tag filter. The pipeline still writes `email_body.txt`; nothing reads it. The only email is `opm_digest.yml`, which sends to the "EHRI data releases" topic through topic-mail. `tests/test_workflow.py` fails if the old sender comes back (for example after syncing with Impact-Map).

See `HANDOFF.md` for operator guide (credentials, troubleshooting).

## Running

```bash
export HF_TOKEN=your_token_here
python run_daily.py                    # Daily check
python run_daily.py --rebuild-manifest # Seed manifest from HF (reads parquet schemas via footer, no full download)
python run_daily.py --test             # Test mode: January 2026 only, full report, no manifest save
```
