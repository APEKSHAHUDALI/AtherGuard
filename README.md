<p align="center">
  <img src="docs/images/logo.svg" width="112" height="112" alt="AetherGuard logo">
</p>

<h1 align="center">AetherGuard</h1>

<p align="center"><em>Daily landslide early-warning maps for the Himalaya and the Western Ghats, at 5 km resolution,
that check their own rain inputs before trusting them.</em></p>

<p align="center">
  <img src="https://img.shields.io/badge/license-MIT-2ea44f" alt="license MIT">
  <img src="https://img.shields.io/badge/python-3.13-3776ab" alt="python 3.13">
  <img src="https://img.shields.io/badge/status-research%20prototype-d97706" alt="status: research prototype">
</p>

<p align="center">
  <a href="#results">Results</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="reports/FINAL_REPORT.md">Final report</a> ·
  <a href="#data-sources-and-licences">Data</a> ·
  <a href="#citation">Cite</a>
</p>

---

AetherGuard scores every 5 km cell of the Himalaya and the Western Ghats each morning for the chance of a rain-triggered
landslide, today and for the next three days. It is built for researchers and disaster-risk teams who want warnings they
can check: the inputs are public, every rain reading is judged before it is used, and each model change was decided on
landslides the model never saw.

> [!IMPORTANT]
> **Research prototype.** AetherGuard has been tested on 87 recorded landslides (2018–2025) and has never been used to warn
> anyone. Its alert levels were validated on June to September only. Do not use it to issue public warnings.

![The live map on 29 Nov 2026: 36,792 cells scored, Emergency cells in the Nilgiris and the Western Ghats](docs/images/live-map.png)

<p align="center"><sub>The live map of the 29 Nov 2026 run: every 0.05° cell of the domain, coloured by its alert level.</sub></p>

Design documents: [system design](docs/superpowers/specs/2026-09-30-aetherguard-design.md) and
[accuracy roadmap](docs/superpowers/specs/2026-11-02-aetherguard-accuracy-roadmap.md).

## Why it exists

Global rain products miss the extreme orographic rain that triggers landslides in India. On 30 July 2024, the day of the
Wayanad landslides, the IMD gauge grid recorded 179 mm at Wayanad, while CHIRPS recorded 0 mm and ERA5 about 67 mm. The few
real rain gauges are also sometimes silently faulty. AetherGuard addresses both: it judges every rain reading before using
it, and an alert escalates when its data are missing or contradictory instead of staying quiet.

## What it does

- **Scores 36,792 cells every morning.** At 11:00 IST it runs on NASA IMERG satellite rain, with the IMD real-time grid and
  rain gauges as a cross-check.
- **Forecasts three days ahead.** GFS and ECMWF forecast rain give D+1 to D+3 alerts.
- **Judges its own inputs.** A sensor-integrity engine (rules, a LightGBM fault model and an arbiter that keeps genuine
  cloudbursts) gives each gauge reading a trust score.
- **Gives four alert levels with reasons.** Normal, Watch, Warning or Emergency, each with a data confidence (High, Degraded
  or Insufficient), the top model inputs, and the rain sources side by side.
- **Audits every published day.** An independent re-derivation checks each published day; a run that breaks a rule is
  reported, not hidden.
- **Serves a local dashboard and API.** A 3D map, an alert feed with explanations, and sensor and source health.

![Alert detail for Coonoor on 29 Nov 2026](docs/images/alert-detail.png)

## Quick start

Python 3.13 and, for the dashboard, Node.js 24.

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -e ".[serve,audit,dev]"   # Linux/macOS: .venv/bin/python
.venv/Scripts/python -m pytest -W error                        # offline tests on synthetic fixtures
```

The tests need no data. Running the live chain needs the data tree under `data/` (git-ignored, built by the pipeline
stages) and a NASA Earthdata login for IMERG in `~/_netrc` (Windows) or `~/.netrc`.

```bash
.venv/Scripts/python -m aetherguard.live run                   # today's run into data/live/<date>/
.venv/Scripts/python -m aetherguard.serve.api --port 8790      # API and dashboard on http://127.0.0.1:8790
```

## How it works

```mermaid
flowchart LR
    subgraph Sources
        IMERG[NASA IMERG<br/>Late + Early]
        FC[GFS + ECMWF<br/>forecast rain]
        IMD[IMD real-time<br/>gauge grid]
        GH[Rain gauges]
        DEM[Terrain and<br/>static layers]
    end
    IMERG --> F[Features per cell and day]
    DEM --> F
    GH --> I[Sensor integrity<br/>trust per reading]
    I --> C[Data confidence]
    IMD --> C
    F --> M0[v4 model<br/>today, 41 inputs]
    FC --> M1[v4-static model<br/>D+1 to D+3, 35 inputs]
    F --> M1
    M0 --> A[Alert engine]
    M1 --> A
    C --> A
    A --> AU[Audit]
    AU --> O[Bulletin, API, dashboard]
```

1. **Ingest.** Each source is fetched, checked for freshness and aligned to the IMD rain day (08:30 to 08:30 IST).
2. **Integrity.** Gauge readings are scored for faults (stuck, zero, spikes, scale drift). Trusted readings feed the data
   confidence.
3. **Hazard.** LightGBM models with monotone constraints (more rain or steeper slope never lowers risk), a 20-model ensemble
   for the uncertainty band, and calibration per region.
4. **Alerts.** Risk thresholds set the levels. A rain rule, hysteresis, a blind-sensor escalation and a confidence check
   are applied on top, and every cell gets its reasons. From October to December the uncertain-high raise to Watch is off.
5. **Audit and publish.** The day is re-derived from its stored inputs, then written as `run.json`, alert tables, a
   bulletin and the API's store.

Code layout: `src/aetherguard/` holds one package per stage (`ingest`, `integrity`, `features`, `hazard`, `alerts`, `live`,
`verify`, `serve`, …), with their order in `configs/pipeline.yaml`. The dashboard (React, Vite, three.js) is in
`dashboard/`.

## Results

Every model change was decided by a rule written before its single held-out test, on landslides it never trained on.
Development uses 2007–2017 with year-blocked cross-validation.

| Change | Held-out test | Outcome | Report |
|---|---|---|---|
| v4 model for today's alerts | 2018–2025, 87 independent slides | Adopted | [phase7_static_susceptibility](reports/phase7_static_susceptibility.md) |
| v4-static for the D+1 to D+3 forecasts | Development gate 2022–2024, then 2025 | Adopted | [phase8_leads_v5_heldout](reports/phase8_leads_v5_heldout.md) |
| No uncertain-high raise in October–December | Oct–Dec 2018–2025 | Adopted: Watch cut by 26% (Himalaya) and 25% (Western Ghats), none of the 3 test slides lost | [phase8_year_round](reports/phase8_year_round.md) |
| Forecast leads with rain intensity (v4) | 2021–2024 | Not adopted: two rows one slide lower | [phase8_leads_v4_heldout](reports/phase8_leads_v4_heldout.md) |

Every number in `reports/` is generated from a result file; the reports state their own caveats.

## Limitations

- **Little ground truth.** The held-out set is 92 records of 87 independent slides, 63 short of the 150 the project set
  as its target ([phase7_heldout_expanded](reports/phase7_heldout_expanded.md)). Detection rates carry wide intervals.
- **Reported landslides are biased.** Catalogued slides cluster near roads and towns, so precision is relative between
  models of the same alert burden, not an absolute false-alarm rate.
- **Validated season.** The model and levels were validated on June to September. Every run marks days outside it, and
  the dashboard says so on each alert.
- **Gauge coverage.** The public gauge network has almost no usable 2026 rain for the domain, so most cells rely on the
  two gridded sources.
- **Satellite rain under-reads extremes.** The 30 July 2024 Wayanad case above shows the scale of the gap.

## Running it

| Task | Command |
|---|---|
| Pipeline state, dry run | `python -m aetherguard.pipeline status`, `python -m aetherguard.pipeline run --dry-run` |
| Rebuild a stage | `python -m aetherguard.pipeline run --only <stage> --force` |
| Today's live run | `python -m aetherguard.live run` (scheduled daily at 11:00 IST by `scripts/install_daily_task.ps1`) |
| Verification | `python -m aetherguard.verify baseline`, `python -m aetherguard.verify ledger` |
| Dashboard | `powershell -File scripts/start_dashboard.ps1` (builds if needed, starts the API, opens the browser) |
| Dashboard development | `cd dashboard && npm ci && npm run dev`, `npm run test`, `npm run build` |
| Tests on real data or the network | `python -m pytest -m realdata`, `python -m pytest -m live` |

Frozen outputs (splits, samples, feature stores, integrity tables, models) are checksummed and are only replaced with the
owning stage's `--force`. The API is read-only and binds to `127.0.0.1`. Dates are IST.

## Data sources and licences

| Source | Used for | Terms |
|---|---|---|
| NASA IMERG (GPM) | Daily and half-hourly rain | NASA open data (Earthdata login) |
| NOAA GFS | Forecast rain | Public domain |
| ECMWF IFS open data | Forecast rain and ensemble | CC BY 4.0 |
| IMD gridded and real-time rainfall | Rain, confidence cross-check | IMD data terms; verify before redistribution |
| NOAA GHCN-Daily | Rain gauges | Public domain |
| CHIRPS v2.0 | Historical rain | See chc.ucsb.edu/data/chirps |
| Copernicus DEM GLO-90 | Terrain | Free with attribution (ESA / Copernicus) |
| ESA WorldCover, SoilGrids, OpenStreetMap roads | Static inputs | CC BY 4.0; CC BY 4.0; ODbL |
| NASA Global Landslide Catalog, COOLR, NSIDC High Mountain Asia | Landslide records | NASA / NSIDC terms |
| GeoNames, OpenStreetMap Nominatim | Place names, geocoding | CC BY 4.0; ODbL |
| geoBoundaries | District boundaries | ODbL (India), public domain (Nepal), CC BY 3.0 (Bhutan) |

The Nepal BIPAD register has no stated licence: its rows stay local and are never committed, and decisions rest on the
licence-clean records. Each run records every downloaded file with its source, URL and licence in a local manifest.

## Citation

If you use AetherGuard, cite it with the metadata in [`CITATION.cff`](CITATION.cff) (GitHub shows it under
"Cite this repository").

```bibtex
@software{aetherguard2026,
  author  = {B, Sujan Kumar and Hudali, Apeksha Sanjay},
  title   = {AetherGuard: sensor-integrity and landslide early-warning prototype for the Himalaya and the Western Ghats},
  year    = {2026},
  version = {0.1.0},
  url     = {https://github.com/BSujanK/AtherGuard}
}
```

## Contributors

| | |
|---|---|
| **B Sujan Kumar** | [@BSujanK](https://github.com/BSujanK) |
| **Apeksha Sanjay Hudali** | [@APEKSHAHUDALI](https://github.com/APEKSHAHUDALI) |

## License

[MIT](LICENSE) © 2026 B Sujan Kumar and Apeksha Sanjay Hudali. The data sources keep their own terms (above).
