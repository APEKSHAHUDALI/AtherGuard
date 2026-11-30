# AetherGuard: working on the README limitations

Date: 2026-11-30. Status: proposed. Applies to the live chain on `main` (8f776dc): lead 0 v4 (41 inputs), leads v4-static
(35 inputs), post rules v3, year-round treatment on.

## 1. What has already been tried

| Limitation (README) | Tried | Outcome | Source |
|---|---|---|---|
| Little ground truth | W1b survey of 16 sources | 72 licence-clean storm clusters (gate 150 not met); 701 only with BIPAD (no licence) | `reports/phase8_ground_truth_expansion.md` |
| Reported landslides are biased | Two-stage susceptibility from the mapped Kerala 2018 inventory | Stage 1 failed its rule (GBM did not beat slope alone), no look | ledger 2026-11-17 01:50 |
| Validated season | Oct–Dec treatment | Adopted (Watch −26% / −25%, 0 of 3 slides lost); Jan–May has no held-out panels | `reports/phase8_year_round.md` |
| Satellite under-reads extremes | Rain intensity (v4, adopted), soil wetness from IMERG (v5, not adopted), same-day gauges (V1 not met), extreme-rain corrector (6 test stations) | Intensity helped; the rest did not | `reports/phase7_*`, ledger 2026-11-14, 2026-11-16 |

**Never tried:** the IMD gauge grid as a model input (today it only sets the data confidence), and any correction for the
reporting bias.

## 2. Track R: gauge-informed rain (limitation: satellite under-reading)

Every v4 rain input is IMERG. IMD's gauge-based 0.25° grid sees orographic rain that IMERG misses, and it is on disk for
2007–2024 (`data/raw/imd/rain/*.grd`). At the 11:00 IST run IMD day D never exists (`alerts/confidence.py`), so a model
input can only use IMD days ending D−1.

Candidate v6r = v4 plus, per cell and day, from IMD days ending D−1:
- `imd_acc_1`, `imd_acc_3`, `imd_acc_7`, `imd_acc_30` (mm);
- `imd_vs_irain_30`: IMD 30-day total over the IMERG 30-day total ending D−1, a per-cell measure of how much IMERG
  under-reads there. Undefined below 10 mm of IMERG rain (NaN).

Missing values: Nepal and Bhutan cells and IMD gaps are NaN, which LightGBM routes natively. Monotone: increasing for the
`imd_acc_*` columns, none for the ratio.

**R0, registration (answered).** The live run reads IMD one column west (`imd_lon_offset_columns: -1`); the frozen
stores read the nearest point. `reports/live/audit/rain_registration_study.json` (`src/aetherguard/live/audit_registration.py`)
already compared the lookups on the historical `.grd` grid against GHCN gauges: one column west correlates best in
every year it tested (2015: 0.908 against 0.836 for the nearest point; 2018: 0.854 against 0.747; 2023: 0.881 against
0.782; 2024: 0.863 against 0.771). The new features therefore read one column west in training and live alike. They are
a new artifact, so the existing frozen stores keep the nearest point.

**R1.** Build the features for the v4 development samples (new directory; frozen stores untouched) and test that a cell-day
reads the same value through the training path and the live adapter path.

**R2, development only.** Year-blocked CV on 2007–2017 with v4's protocol and hyperparameters, at v4's realised alert
burden per region and season. Declared before R2 runs: v6r goes forward only if development independent-slide detection
at Warning+ and Emergency is not lower than v4's at either tolerance and the paired-bootstrap gain in PR-AUC has a 95%
interval above 0.

**R3, the held-out look (needs the user's yes).** One look on 2018–2024 with the rule of `phase7_static_susceptibility`
(every row not lower, at least one higher), on the licence-clean records; BIPAD numbers beside, labelled. IMD 2025 is not
on disk; it is fetched before the look or 2025 is left out and said so.

**Risk declared now:** the live input is IMD's real-time grid, built from fewer gauges than the final grid the model trains
on. Their agreement can only be measured once IMD publishes the final 2026 grid. Until then the 30-day ratio and the
3- and 7-day totals carry the signal, and the bulletin names IMD real-time as the source.

## 3. Track B: reporting bias (limitation: slides cluster near roads and towns)

The labels mark where slides were reported, not only where they happened, so a model learns "near a road" as risk. The
standard correction for presence-only data with a known reporting bias is to put access covariates into training and fix
them at one reference value when scoring, so the learned access effect is the same for every cell and drops out of the
ranking.

Candidate v6b = v4 (or v6r if it passes) plus `acc_road_km` (distance to the nearest road) and `acc_pop_5km` (people
within 5 km), both scored at the domain median.

- **B0, licences first.** Roads: OpenStreetMap (ODbL, the licence the user accepted for district boundaries on
  2026-11-16) or GRIP4; population: GHSL GHS-POP or WorldPop. Each licence is read from its source page and recorded before
  download; nothing derived is committed except code.
- **B1, development only.** The same CV as R2. Declared: v6b goes forward if development detection at Warning+ is not
  lower by more than one independent slide (it removes signal the reported labels reward) and the share of alerts within
  1 km of a road falls.
- **B2, the bias check (needs the user's yes, 2018 is held-out).** The imagery-mapped Kerala 2018 inventory (Hao et al.
  2020, CC BY 4.0, `data/raw/manual/kerala2018_hao2020`: 4,726 slides in 365 scored cells) was mapped from satellite
  images, so it does not follow roads. It has no per-slide date (window 1 June – 26 August 2018), so the check is spatial:
  each Kerala cell's highest daily risk in the window, mapped-slide cells against the rest. Declared: v6b is adopted only
  if its AUC there beats v4's (paired bootstrap over cells, 95% interval above 0) and it passes R3's rule on the reported
  records.

Every report from now on also splits precision and detection by distance to road (under 1 km, 1–5 km, over 5 km), so
the bias is measured, not only stated.

## 4. Ground truth and the January–May season (needs the user)

The open, licence-clean sources are used up (section 1). Four sources in the survey wait on the user:

| Source | Action | Why it matters |
|---|---|---|
| GSI Bhukosh national inventory | create an account, read the terms | the largest Indian inventory; dated records would add Indian events |
| NRSC Landslide Atlas of India (2023) | a data request to NRSC | mapped, not reported: less road bias |
| Himachal Pradesh 2023 inventory (~6,500 slides) | ask the authors (Sana et al. 2025) | a whole season of mapped slides in the Himalaya |
| ReliefWeb API | register an app name | dated reports, including January–May |

January–May stays development-only until records for those months exist; the run marks those days as outside the
validated season, as it does today.

## 5. Order and stopping rules

R0 → R1 → R2 and B0 → B1 run in parallel; each stops at its declared rule and reports. R3 and B2 are held-out looks and
wait for the user's yes. Nothing reaches the live run without the user's yes, a reviewed wiring step and the full suite
with `-W error`.
