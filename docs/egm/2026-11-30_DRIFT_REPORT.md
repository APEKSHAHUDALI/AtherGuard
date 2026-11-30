# Drift report: design documents against the code

Date: 2026-11-30. Code: `main` at 8f776dc. Documents: the 14 specs in `docs/superpowers/specs/`.

Method: each document was read and its named files, keys, columns, rules and outputs were checked against the current
code, configs and result files. Four read-only reviewers did the first pass; the lead re-checked a sample of their findings
from each group against the code (the final-report sources, the hold windows, the detection definition, the extreme-rain
output, the year-round veto, CSI/Brier, the 5 km accuracy limit) and all held.

Tags: **[code]** the code lacks or contradicts what the document specifies; **[doc]** the code is right and the
document is stale or silent; **[unverified]** not settled. Only differences are listed.

What was done about them: every document now opens with a dated status block that states its outcome and links here
(the [doc] items). The README and `docs/architecture.md` no longer say the final report covers all phases. The [code]
items are reported, not built: on 2026-11-30 the user stopped new building.

Several specs name scripts under `tools/` (`leads_v4_fetch_imerg_hh.sh`, `leads_v4_replays.sh`, `leads_v5_power.py`,
`leads_v5_veto.py`). That folder was removed from the tree in the 29 Nov cleanup (c4e289f, the user's choice of what
to keep); the scripts are in the history before that commit, and their numbers are in the result files named below.

## 2026-09-30-aetherguard-design.md

- [code] §1 output 2, §7.2: no extreme-rain flag (corrected probability of exceeding the local 99th percentile) is
  published. The corrector exists (`corrector/model.py`) but nothing in `serve/`, `alerts/`, `live/` or the dashboard
  reads it; its exceedance skill was not separable from raw CHIRPS (`reports/phase3_corrector_report.json`). The
  API's `genuine_extreme` is a per-gauge integrity flag, a different output.
- [code] §6.2: three integrity layers are missing: a rate-of-change check, change-point or drift detection, and the
  physical-coupling checks (rain, soil, pore pressure, displacement). `integrity/checks.py` has bounds, stuck,
  duplicate-block and gap checks; cross-source checks use IMD, CHIRPS and neighbour references (`integrity/arbiter.py`).
- [code] §1 detection definition: the spec counts an event detected by a Watch+ alert in its cell or the 8 neighbours,
  on the day or the day before. `alerts/evaluate.py:36-47` uses the same cell and the event day plus 7 days before
  (`configs/alerts.yaml` `lead_days: 7`). The later verification package uses 10 km and one day (roadmap protocol v3).
- [code] §4.3, §7.1: no lithology input (only probes in `audit/`). Roads and land cover were added
  (`features/static_w5.py`), but `road_density` and `lc_built` are excluded from the model as exposure columns.
- [code] §13: no whole-pipeline smoke test on a tiny sample; `tests/test_smoke.py` only checks `__version__`.
- [doc] §3.2 F1, §4.3, §7.1: the multi-source rain fusion (CHIRPS, ERA5, IFS, MERRA-2) and source disagreement as a
  model input were replaced. v1/v2 trained on IMD and CHIRPS; v3 and later on IMERG (`irain_*`). ERA5 appears only in the
  case-study series, MERRA-2 only as soil wetness, IFS and GFS only as forecast rain. Integrity and corrector inputs were
  evaluated (`reports/phase3_hazard_cv_report.md`) and not adopted; integrity feeds only the data confidence.
- [doc] §6.1, §4.4: the fault classes are `stuck_value, zero_fault, spike, scale_drift, offset_noise, duplicate_block`
  (`integrity/inject.py:39`); there is no `dropout` class, and `clogged` is `zero_fault`. Sensor data is daily gauge rain
  only, processed in daily batches.
- [doc] §8, §10: thresholds come from year-blocked out-of-fold CV with a bootstrap recall floor, per-region calibration
  and capped region-season levels (`alerts/frequency_levels.py`), not a single validation split. Post-model rules (rain
  trigger, ensemble agreement, blind-hold limit) and the June-September season flag are not in the spec.
- [doc] §2, §9: multi-day forecasts (D+1 to D+3) were built though the spec put them out of scope; the live run pulls
  IMERG, GFS, ECMWF, IMD real-time and GHCN rather than replaying recorded sensor streams.
- [doc] §2, §9, §12: the Streamlit dashboard became the React app; the evaluation page and the Wayanad replay slider do
  not exist. The API routes of §9 exist (`serve/api.py:170-278`); the `/api/*` routes of `serve/dash_api.py` are not in
  the spec.
- [doc] §12: the packages `data` and `eval` do not exist; `ingest`, `events`, `splits`, `cases`, `audit`, `pipeline`,
  `verify`, `finalreport`, `live` and `serve` are not described.
- [doc] §4.1, §10: labels and splits changed: train 2007-2015, validation 2016-2017, test 2018 scored, 2019-2024
  reporting only (`configs/splits.yaml`); the label sources include GFLD and the BIPAD register.

## 2026-10-14-aetherguard-live-global-design.md

- [code] §4.5 (L73-74): `phase6_live_model_report` is not part of the final report. `configs/pipeline.yaml`
  `finalreport.sources` lists phase 0-4 files only, and `reports/FINAL_REPORT.md` contains nothing from phases 6-8.
- [doc] §11.3 (L150-151) and §14.1 (L306-307) contradict each other: a 3-day hold window at every level against Watch 2,
  Warning 1, Emergency 1. The code follows §14.1 (`post_rules_v3.json`, `postrules.py:150-157`).
- [doc] §1, §4.4: the live models are v4 for lead 0 (`configs/live_run.yaml:12`) and v4-static for D+1 to D+3 (`:16`);
  v3 is the fallback. When yesterday's half-hourly rain is incomplete, lead 0 falls back to v4-static (2026-11-30 run).
- [doc] §11.1: from October to December the `uncertain_high` raise is off for lead 0 (`year_round`,
  `live/year_round.py`); the season-of-validity flag (`live/season.py`) is not in the spec.
- [doc] §10 (L122): Early-to-Late mapping is `identity` (`live_run.yaml:53-56`), because the fitted map did not improve
  2018 (`reports/phase6_early_late_map.md`).
- [doc] §10: the fallbacks for the 00-03 UTC part of the IMD day (GFS 00Z, else 18Z or 12Z, else persisted, which caps
  cells at Degraded) and Early standing in for Late are not listed (`live/sources.py:11-24`).
- [doc] §5.2 (L86): a day with `retry_recommended` is recomputed and exits with code 3 (`run.py:1024-1027`, `:118`);
  `--backtest` is not documented; the scheduler adds hourly catch-ups 13:00-23:00 and an at-logon trigger.
- [doc] §15.9 (L528-531) says leads read their bound after widening in place; `run.py:840-842` now copies before
  widening, so leads use the unwidened bound as `post_rules_v3.json` names.
- [doc] §3 (L34-35): IMD real-time is read by a direct POST to IMD's rain service (`sources.py:562-566`), not imdlib;
  IMERG uses CMR discovery and DAP4 subsets, not GES DISC OPeNDAP.
- [doc] §5.1 (L78): only IMD real-time and GHCN land in `data/live/<date>/raw/`; IMERG, GFS and ECMWF go to the shared
  `data/processed/rain` store.
- [doc] §5.2 (L88): logs go to `data/live/logs/<date>.log`; `/health` reports the replay store, model card and freeze;
  live source health is `/api/sources/status`.
- [doc] §12 F2 (L181) says 12Z of D-1 when 00Z is not out; §12.1 and the code use the newest published cycle (18Z of
  D-1 from about 02:15 UTC, `ingest/ecmwf.py` `newest_published`).
- [doc] §3, §4.5, §5.1, §5.2 still describe "Late D-1 + Early D" and a 09:30 run, replaced by §10 (11:00 IST).
- [doc] §3, §4.2: `iapi_*` and `inbr_*` are computed and stored by the live run but read by no live model.
- [unverified] the "140 stations" count (L38), the §4.4 acceptance numbers, and the Stage B outline (§7, no code).

## 2026-10-15-aetherguard-dashboard-design.md

- [doc] §4, §4.1: the home view `/` is the scroll-driven story (`views/Story.tsx`); the map is at `/map`; a `/deck`
  presentation route exists. A top bar with three links replaced the left rail; the routes are `/map`, `/alerts-why`,
  `/sensors-sources` (`app/router.tsx`).
- [doc] §2, §8: one self-hosted font family, Archivo variable (`styles/tokens.css:44-48`), not Clash Display and Satoshi.
- [doc] §3: the landing sequence is 5.6 s (`scene/timeline.ts:3`), once per session on the home URL.
- [doc] §6: the dev proxy targets 127.0.0.1:8790, not 8765 (`vite.config.ts:4`).
- [doc] §4: the status strip shows the data date and next run, not a last-run time, plus "no new risk scores" and
  "Reconnecting" notices (`app/StatusStrip.tsx`).
- [doc] §4.3, §5: ECMWF IFS is in the source list; `/api/mode` returns more fields (leads, thresholds, scored status,
  next run); `/api/cells/{id}/history`, `/api/places` and `/api/basemap` are not in the spec.
- [doc] §4.2: the alert feed adds place and district search, a "Firm only" filter, forecast certainty, ensemble,
  rain-rule, season and IMD second-opinion detail (`components/alerts/AlertFeed.tsx`).

## 2026-11-02-aetherguard-accuracy-roadmap.md

- [code] Gates G1-G5 (L29-39) are evaluated by no code; only the 150-event test-set gate is coded
  (`verify/heldout.py:92`, `verify/assembly.py`).
- [code] W0 (L57): CSI and Brier with bootstrap are not computed in `verify/` (`verify/scores.py` has POD, precision,
  alert cell-days and paired changes).
- [code] W3 (L60): GSMaP-NRT and the IMD real-time grid as a merged rain input were not built; IMD real-time only sets
  the data confidence. W3 shipped as the half-hourly IMERG intensity inputs.
- [code] W4 (L61): soil moisture is not in `main`. The work is on branch `w4-soil-moisture` (an IMERG water-balance
  bucket, not SMAP or ERA5-Land); its v5 look was not adopted.
- [code] W5 (L62): roads are GRIP4, the steep fraction is from the 90 m DEM, lithology and the two-stage model are absent.
- [code] W7 (L64): ECMWF ensemble exceedance probabilities are not built (members not stored, `ingest/ecmwf.py`); W7
  shipped as v4-static forecast leads.
- [code] W8 (L65): decision document only; no failure notification or input-latency monitor.
- [code] W9 (L66): the dashboard shows no verified precision or detection per level and region.
- [doc] Status "proposed" is stale; the §1 table and W1 scope are pre-programme (W1 gives 92 records of 87 slides;
  assembly v2 gives 72 storm clusters without BIPAD, 701 with it); the year-round treatment is not mentioned.

## 2026-11-06-aetherguard-w2-operating-point.md

- [doc] Status "pre-declared before any result" is stale: the look was taken and C1 was not adopted
  (`reports/phase7_operating_point.md`: cell-exact Warning+ lost 3 slides, allowed 1). The result file
  `data/processed/alerts/w2_heldout.json` and the refuse-second-look guard are not named.

## 2026-11-06-aetherguard-w3-rain-intensity.md

- [doc] Status is stale: v4-int was adopted (`reports/phase7_rain_intensity.md`) and is the base of lead 0's v4.
- [doc] §1: the train-serve gap test gave a median error of 0.24 (over the 0.2 limit), so lag 1 was declared; the live
  run reads the previous complete Late day (`live/run.py:349`), not Early as L11 says.
- [doc] `wet_hours` is in hours (half-hour count times 0.5, `ingest/imerg_hh.py:70,118`), the spec says half-hours.
- [doc] the intensity tables are written as feature group `iint` next to the IMERG features, not only under
  `data/processed/imerg_intensity/`; `live/lead_intensity.py` and the static-only fallback (e3dc718) are not described.

## 2026-11-07-aetherguard-w8-always-on-host.md

- [code] §7 steps 2-3, §4(c): none of `scripts/run_daily.sh`, the systemd unit, the secrets fetch, the S3 sync or the
  seed and rotation scripts exist; the Linux port is untested (the Python CI job runs on Windows only).
- [code] §4(c), §7 step 5: no failure notification and no dead-man check for "no result by 11:30 IST"; a failed day shows
  only as an exit code, a log and the dashboard notice.
- [code] no cost document for W8 under `docs/aws/` (the content is only in this spec).
- [doc] §7 step 5: the input-latency monitor exists only as per-run `freshness.json` and the dashboard latency chart.
- [doc] §1: retries are extra scheduler triggers (+30/+60/+90 min, hourly 13:00-23:00, at logon), because
  RestartOnFailure does not fire on a non-zero exit (`scripts/install_daily_task.ps1:5-9`).
- [doc] §2: disk figures are a 7 Nov snapshot (live 2.2 GB and processed rain 6.8 GB on 30 Nov); the dashboard task is
  not mentioned.
- [unverified] §2: how the live IMERG source authenticates with Earthdata was not traced.

## 2026-11-10-aetherguard-w5-static-susceptibility.md

- [doc] Status is stale: v4 was adopted (`reports/phase7_static_susceptibility.md`) and is lead 0's live model.
- [doc] §4 says v4-static takes no held-out look of its own; leads-v5 later gave it one and it is the live forecast-lead
  model.
- [unverified] `reports/phase7_static_susceptibility.json` `stage_one.rule` carries W3's rule text ("v4_int - C0");
  which comparison its number belongs to was not traced.

## 2026-11-13-aetherguard-post-rules-v4.md

- [doc] §2, §4: "the leads stay on v3" is stale; the leads run v4-static (`lead_model_config`). The live chain also
  differs from §3's assumption by the year-round treatment.
- [doc] `data/processed/alerts/post_rules_v4_candidate.json` (written by `live/precision_study.py`, read by no run) and
  the extra subcommands `score-dev`, `analyze-dev`, `report` are not named.

## 2026-11-13-aetherguard-w1b-ground-truth.md

- [code] §2 (L24): the 5 km location limit for new sources is only a command-line setting (`--max-accuracy-km`,
  default 10 km, `verify/inventory.py:94`); `verify/assembly.py:352` records 5.0 in the manifest without checking it. The
  frozen data conforms (largest new accuracy 5.0 km).
- [doc] Status "pre-declared" is incomplete: assembly v2 is built and frozen (`data/processed/heldout_v2/FROZEN.json`)
  and its held-out look has not been taken.

## 2026-11-14-aetherguard-leads-v4.md

- [code] §7 names `tools/leads_v4_fetch_imerg_hh.sh`, and `live/leads_v4_study.py` cites `tools/leads_v4_replays.sh`;
  both left the tree in the cleanup (see the note at the top).
- [doc] Status is stale: the look was taken once on 2026-11-16 and v4 leads were not adopted
  (`reports/phase8_leads_v4_heldout.md`: 9 of 12 rows higher, 2 lower). The `lead_intensity` wiring of §6 was not
  adopted; its code path remains (`live/run.py:289-293`).
- [doc] §1: the leads are now v4-static, not v3. §5 expects 24 records; the look counted 22 independent slides per lead.

## 2026-11-14-aetherguard-operating-point.md

- [code] `verify/operating_options.py` `recommendation()` still writes "take B_balanced to its one confirming held-out
  look" into `reports/phase8_operating_point_options.md:102-104`, while the held-out section of the same report says
  not confirmed.
- [doc] §2, §7: the forecast leads are v4-static, not v3, and the year-round treatment (not modelled by `chain_levels`)
  is not mentioned.

## 2026-11-17-aetherguard-leads-v5.md

- [code] §4 and amendment 2(b) cite `tools/leads_v5_power.py` and `tools/leads_v5_veto.py` (removed in the cleanup).
  Their thresholds are hard-coded at `live/leads_v5_heldout.py:140` (`T_ALL, T_CE = 13, 4`) and match
  `reports/phase8_leads_v5_veto.json`.
- [doc] Status is stale: the look was taken once and the candidate adopted (`reports/phase8_leads_v5_heldout.json`);
  v4-static is now promoted (`model_v4_static_live/FROZEN.json`, digests equal to the candidate's).
- [doc] §5 is silent on lead 0 falling back to v4-static when its intensity window is incomplete
  (`live/run.py:~1080-1096`); the comment at `configs/live_run.yaml:12-14` still says it falls back to `model_config`.

## 2026-11-17-aetherguard-year-round.md

- [code] §6 criterion 3 declares a slide-by-slide veto (no slide detected today may be lost); `verify/year_round.py`
  `paired_detection` and `decide` (L940-975) compare counts. It cannot change this look's result: the treatment only
  removes a raise, so no cell's level can rise, and the counts were equal at every level and tolerance.
- [code] the generated texts still say "not wired": `verify/year_round.py:652` writes it into
  `reports/phase8_year_round.md:3`, and `levels_year_round.json` carries the note (the live run checks that file's
  checksum, so it cannot be edited).
- [doc] Status says the look is not taken and nothing is wired; the look was taken (adopt) and the treatment is live
  (`configs/live_run.yaml` `year_round`, `live/year_round.py`, checksum and decision checks). §7 calls the leads v3.
