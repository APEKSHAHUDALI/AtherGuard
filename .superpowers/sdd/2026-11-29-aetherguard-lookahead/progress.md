# Integrity look-ahead measurement (branch measure-lookahead, from origin/egm-scan)

Scope approved by the user: measurement only. Nothing frozen is changed, no model is retrained, no held-out skill number
is computed (held-out rows are counted, never scored against outcomes).

- 2026-11-29 Worktree ~/AetherGuard-Project/worktrees/AtherGuard-wt-lookahead created on measure-lookahead from
  origin/egm-scan (b169601), data junction to the main tree's data (remove with `cmd /c rmdir data`).
- 2026-11-29 Finding checked in the code. integrity/engine.py:176 sets p_fault = 1 (trust 0) on every final L1-flagged
  day, including the first two days of a stuck streak that is only confirmed on its third day (checks.STUCK_MIN_RUN 3).
  integrity/hazard_features.py:81-97 `causal_flags` unflags those days, but `integ_features` (lines 130-131) then weights
  them by that trust, clipped to 0.001, so a reading's weight at date D depends on readings of D+1 and D+2. The rule S
  retention (`genuine_extreme`, weight 1.0) of an early streak day has the same look-ahead. The fold engines of the OOF
  run were not saved, so the causal p_cal of those days is bounded by the fold threshold tau (the model did not flag them)
  and estimated with the frozen full engine.
- 2026-11-29 v4 has no integ_ input: the feature_names of data/processed/hazard/v4/models/v4/model.txt, model_v4_live
  and its 20 ensemble members list 41 inputs and none starts with integ_ (configs/hazard_v3.yaml lists integ_ columns as
  meta_columns, never inputs). The integ_ columns reach the alert engine (alerts/confidence.py, alerts/engine.py).
