# Running AetherGuard

Commands assume Git Bash on Windows and the virtual environment in `.venv` (on Linux or macOS use `.venv/bin/python`).
Dates are IST.

## The pipeline

Every stage is a module CLI; their order and module names live in `configs/pipeline.yaml`.

```bash
.venv/Scripts/python -m aetherguard.pipeline status                 # outputs present, frozen-manifest check, last run per stage
.venv/Scripts/python -m aetherguard.pipeline run --dry-run          # what would run, be reused or be skipped
.venv/Scripts/python -m aetherguard.pipeline run                    # everything, stopping at the first failure
.venv/Scripts/python -m aetherguard.pipeline run --from features --to integrity_engine
.venv/Scripts/python -m aetherguard.pipeline run --only corrector --force
.venv/Scripts/python -m aetherguard.pipeline run --offline          # skip network stages unless their outputs exist
.venv/Scripts/python -m aetherguard.finalreport                     # reports/FINAL_REPORT.md from the phase reports
```

Each stage runs as a subprocess with its log in `logs/pipeline/<stage>.log`, and every run is recorded in
`logs/pipeline/run_<timestamp>.json`. Frozen outputs (splits, samples, feature stores, integrity and corrector tables,
models) are checksummed; a stage whose frozen outputs verify is reported as reused, and only its own `--force` replaces
them.

## The daily live run

```bash
.venv/Scripts/python -m aetherguard.live run                        # today's run into data/live/<date>/
.venv/Scripts/python -m aetherguard.live run --date 2026-11-28 --backtest --force   # recompute a past day (rewrites it; use --config to write elsewhere)
powershell -File scripts/install_daily_task.ps1                     # the Windows task that runs it at 11:00 IST
```

A run writes `run.json`, the alert tables per lead (`alerts.parquet`, `risk_D1..3.parquet`), the feature tables, a
freshness record per source and a bulletin, and re-derives the day in an independent audit before it counts as
published. Its settings are in `configs/live_run.yaml`: the lead-0 model (`lead0_model_config`), the forecast-lead model
(`lead_model_config`) and the October-December treatment (`year_round`).

## The API and the dashboard

```bash
powershell -File scripts/start_dashboard.ps1                        # build if needed, start the API, open the browser
powershell -File scripts/start_dashboard.ps1 -Stop                  # stop the API that script started
.venv/Scripts/python -m aetherguard.serve.api --port 8790           # the API alone (binds 127.0.0.1 only)
```

The API serves the built dashboard at `/` next to the JSON routes `/api/*`, `/risk`, `/risk/cell/{id}`, `/sensors`,
`/alerts`, `/health` and `/docs`. It is read-only and bound to localhost. The Windows task **AetherGuard dashboard** runs
`start_dashboard.ps1 -Serve` after logon; it rebuilds `dashboard/dist` when the sources are newer.

Dashboard development: `cd dashboard`, then `npm ci`, `npm run dev` (Vite on `http://localhost:5173`, proxying the API),
`npm run test` (Vitest), `npm run lint`, `npm run build`, and `npm run smoke -- http://127.0.0.1:8790` (headless Chromium
checks every view shows real data with no console error).

## Verification

```bash
.venv/Scripts/python -m aetherguard.verify baseline                 # reports/phase7_verification_baseline.{json,md}
.venv/Scripts/python -m aetherguard.verify ledger                   # reports/live_verification.{json,md}
```

Alerts are matched to landslide records within 10 km and a day (tolerant) or on the same cell and day (cell-exact), with
bootstrap intervals, and compared with simple models raising the same alert burden. Reported events for the live ledger
are CSV files in `data/raw/manual/reported_events/` with the header
`date,latitude,longitude,location_text,source_url,accuracy_km`.

## Tests

```bash
.venv/Scripts/python -m pip install -e ".[serve,audit,live,challengers,dev]"   # every extra the tests import
.venv/Scripts/python -m pytest -W error          # default: offline, synthetic fixtures, no data tree
.venv/Scripts/python -m pytest -m realdata       # checks against the real data under data/
.venv/Scripts/python -m pytest -m live           # hits real network sources
cd dashboard && npm run test                     # the dashboard
```
