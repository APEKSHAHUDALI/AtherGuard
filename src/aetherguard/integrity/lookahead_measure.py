"""How much look-ahead the engine's retroactive trust leaves in the integ_ columns (phase 9, a measurement only).

    python -m aetherguard.integrity.lookahead_measure [--out-dir DIR]

Why. `hazard_features.causal_flags` removes the retroactive L1 flag: the first days of a stuck streak, which the engine
flags only once the streak is confirmed on its third identical day, stay unflagged. But `integ_features` weights every
usable reading by the engine's trust, and the engine sets trust 0 (p_fault 1, `engine.py`) on every final L1 day, the
early streak days included, so those readings enter with the floor weight 0.001. The arbiter's rule S retains an early
streak day as a genuine extreme (weight 1.0) for the same later reason. Either way the weight of a reading on day D
rests on the readings of D+1 and D+2.

What is measured. The OOF station-days whose trust, genuine flag or flag rests on a later day (`lookahead_rows`), and
the integ_ columns recomputed with the value each of those readings had as of its own day (`causal_outputs`):

* `unconfirmed_low_trust`  flagged by L1 only, unflagged by `causal_flags`. As of its own day only the model decided,
                           and it did not flag the reading, so its p_cal is at most the fold's tau. The fold engines of the
                           OOF run were not saved and p_cal was overwritten by 1, so it is bounded: variant `causal_low`
                           (p_cal = tau) and `causal_high` (p_cal = 0); `causal_proxy` estimates it with the frozen full
                           engine (`integrity/model`), capped at tau.
* `unconfirmed_retained`   retained by rule S before the streak was confirmed, no model flag: as of its own day nothing
                           flagged it, so it is an ordinary reading with its stored trust (it was not final, so p_fault is
                           the model's own p_cal).
* `unconfirmed_model`      an early streak day the model flagged too: as of its own day rule E decides, which retains only
                           readings of 20 mm or more, so it stays flagged (the study refuses such a day of 20 mm or
                           more, for which rule E would need the references; the real outputs have none).
* `confirmed_unflagged`    days `causal_flags` unflags although their streak of identical values is complete on the day
                           (an earlier day of the streak was retained by rule S, which restarts the rule's count). They
                           carry no look-ahead; the three variants above treat them as `causal_flags` does (unconfirmed),
                           variant `strict` (`causal_proxy` otherwise) flags them.

Rows: every frozen feature file. Development files (2007-2017) and the 2018-2025 files are reported apart; for all of
them only `cell_id`, `date`, `rain_acc_1` and the alert engine's source columns are read, never a label. Beside the
integ_ differences, the alert engine's data confidence and blind flag (`alerts.confidence.assess` with no station out of
distribution) are compared on both versions, since they read these columns. The hazard models' feature names are
listed: a model without an integ_ input gives the same predictions whatever the integ_ columns hold.
Writes `data/processed/integrity/lookahead_measure/lookahead_result.json` and `reports/phase9_integrity_lookahead.{json,md}`.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow.parquet as pq

from ..alerts import confidence as cf
from ..alerts import derive
from ..alerts.config import alerts_settings, load_config_file
from ..alerts.frames import load_feature_frame
from ..config import PROJECT_ROOT, data_root
from ..hazard import data as hd
from . import hazard_features as hf
from . import model as im
from .arbiter import EXTREME_MIN_MM
from .common import dumps_strict, integrity_dir
from .engine import lookup
from .stations import load_station_set

OOF_NAME = "engine_outputs_2007_oof.parquet"
ENGINE_REPORT = "reports/phase2_integrity_report.json"
ALERT_CONFIG = "processed/alerts/alert_config_v3.json"      # the live run's alert config (configs/live_run.yaml)
REPORT_STEM = "phase9_integrity_lookahead"
RESULT_NAME = "lookahead_result.json"
DEV_FILES = ("train_samples_features.parquet", "validation_samples_features.parquet",
             "universe_train_features.parquet", "universe_validation_features.parquet")
DEV_LAST_DAY = pd.Timestamp("2017-12-31")
VARIANTS = ("causal_low", "causal_proxy", "causal_high", "strict")
SOURCE_COLUMNS = cf.REQUIRED + ["src_imd_acc_3", "src_chi_acc_3"]
HAZARD_MODEL_DIRS = ("v4/models/v4", "model_v4_live", "model_v4_static_live", "model_v3_live", "model")
QUANTILES = (0.0, 0.05, 0.25, 0.5, 0.75, 0.95, 1.0)


def streak_positions(oof: pd.DataFrame, values: pd.DataFrame) -> pd.Series:
    """For each L1 row of `oof`, its position (1, 2, ...) in the streak of identical values on consecutive days."""
    l1 = oof.loc[oof["l1_flag"], ["station", "date"]].sort_values(["station", "date"])
    obs = lookup(values, l1["station"], l1["date"])
    station, date = l1["station"].to_numpy(), l1["date"].to_numpy()
    new = np.ones(len(l1), dtype=bool)
    new[1:] = ((station[1:] != station[:-1]) | ((date[1:] - date[:-1]) != np.timedelta64(1, "D"))
               | (obs[1:] != obs[:-1]))
    position = pd.Series(np.ones(len(l1), dtype=np.int64), index=l1.index).groupby(np.cumsum(new)).cumsum()
    return position.reindex(oof.index)


def lookahead_rows(oof: pd.DataFrame, values: pd.DataFrame) -> pd.DataFrame:
    """The OOF rows whose trust, genuine flag or flag rests on a later day, with their `kind` (see the module doc)."""
    reasons = set(oof.loc[oof["l1_flag"], "l1_reason"])
    if reasons - {"stuck"}:
        raise ValueError(f"only stuck L1 flags are handled; the outputs also carry {sorted(reasons - {'stuck'})}")
    position = streak_positions(oof, values)
    model_flag = oof["reasons"].str.contains("model", regex=False)
    causal = hf.causal_flags(oof)
    early = oof["l1_flag"] & (position < hf.STUCK_CONFIRM_DAYS)
    kinds = {"unconfirmed_low_trust": oof["flagged"] & ~causal & early,
             "confirmed_unflagged": oof["flagged"] & ~causal & ~early & oof["l1_flag"],
             "unconfirmed_retained": oof["genuine_extreme"] & early & ~model_flag,
             "unconfirmed_model": early & model_flag}
    kind = pd.Series("", index=oof.index, dtype=object)
    for name, mask in kinds.items():
        if (mask & (kind != "")).any():
            raise ValueError(f"rows fall in two kinds ({name})")
        kind[mask.fillna(False).to_numpy(bool)] = name
    rows = oof.loc[kind != "", ["station", "date", "fold", "trust", "p_fault", "flagged", "genuine_extreme"]].copy()
    rows["kind"] = kind[rows.index]
    rows["position"] = position[rows.index].astype(np.int64)
    rows["obs"] = lookup(values, rows["station"], rows["date"])
    if ((rows["kind"] == "unconfirmed_model") & (rows["obs"] >= EXTREME_MIN_MM)).any():
        raise ValueError("an early streak day the model flagged has 20 mm or more: rule E would need its references")
    return rows


def needs_fill(rows: pd.DataFrame) -> np.ndarray:
    """Rows whose causal trust depends on the overwritten p_cal (variants fill it)."""
    return rows["kind"].isin(["unconfirmed_low_trust", "confirmed_unflagged"]).to_numpy()


def causal_outputs(rows: pd.DataFrame, p_fill, strict: bool = False) -> pd.DataFrame:
    """`station`, `date`, `trust`, `flagged`, `genuine` of `rows` as of each reading's own day. `p_fill` is the p_cal
    of each row (used where `needs_fill`); `strict` flags the `confirmed_unflagged` days instead."""
    kind = rows["kind"].to_numpy()
    fill = needs_fill(rows) & ~(strict & (kind == "confirmed_unflagged"))
    trust = np.where(fill, 1.0 - np.asarray(p_fill, dtype=np.float64), rows["trust"].to_numpy(np.float64))
    flagged = (kind == "unconfirmed_model") | (strict & (kind == "confirmed_unflagged"))
    return pd.DataFrame({"station": rows["station"].to_numpy(), "date": rows["date"].to_numpy(), "trust": trust,
                         "flagged": flagged, "genuine": np.zeros(len(rows), dtype=bool)})


def patched(sd: hf.StationDays, outputs: pd.DataFrame) -> hf.StationDays:
    """`sd` with the trust, flag and genuine flag of the station-days in `outputs` replaced."""
    di = sd.index.get_indexer(pd.DatetimeIndex(outputs["date"]))
    si = pd.Index(sd.ids).get_indexer(outputs["station"])
    if (di < 0).any() or (si < 0).any():
        raise ValueError("some station-days are not in the station-day matrices")
    trust, flagged, genuine = sd.trust.copy(), sd.flagged.copy(), sd.genuine.copy()
    trust[di, si] = outputs["trust"].to_numpy(np.float64)
    flagged[di, si] = outputs["flagged"].to_numpy(bool)
    genuine[di, si] = outputs["genuine"].to_numpy(bool)
    return dataclasses.replace(sd, trust=trust, flagged=flagged, genuine=genuine)


def changed(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    """Elementwise: the values differ (NaN equals NaN)."""
    return ~((a == b) | (np.isnan(a) & np.isnan(b)))


def difference_summary(before: np.ndarray, after: np.ndarray) -> dict:
    """Changes of one column: counts, NaN flips and the distribution of after - before where both are finite."""
    before, after = np.asarray(before, np.float64), np.asarray(after, np.float64)
    mask = changed(before, after)
    both = mask & np.isfinite(before) & np.isfinite(after)
    diff = after[both] - before[both]
    out = {"rows_changed": int(mask.sum()), "finite_to_nan": int((mask & np.isfinite(before) & np.isnan(after)).sum()),
           "nan_to_finite": int((mask & np.isnan(before) & np.isfinite(after)).sum())}
    if len(diff):
        out["difference_quantiles"] = {f"q{round(q * 100):02d}": float(np.quantile(diff, q)) for q in QUANTILES}
        out["mean_abs_difference"] = float(np.abs(diff).mean())
        out["abs_difference_at_least"] = {f"{t:g}": int((np.abs(diff) >= t).sum()) for t in (0.1, 1.0, 5.0, 10.0)}
    return out


def confidence_change(frame: pd.DataFrame, before: pd.DataFrame, after: pd.DataFrame, config) -> dict | None:
    """Rows whose data confidence or blind flag changes between the two integ_ versions (no station out of distribution;
    None when the file lacks the source columns)."""
    if any(c not in frame.columns for c in cf.REQUIRED):
        return None
    zero = np.zeros(len(frame), dtype=np.int64)
    a = cf.assess(pd.concat([frame.reset_index(drop=True), before], axis=1), zero, config)
    b = cf.assess(pd.concat([frame.reset_index(drop=True), after], axis=1), zero, config)
    moved = a["confidence"] != b["confidence"]
    transitions = (a.loc[moved, "confidence"] + " -> " + b.loc[moved, "confidence"]).value_counts()
    return {"confidence_changed": int(moved.sum()), "transitions": {k: int(v) for k, v in transitions.items()},
            "blind_changed": int((a["blind"] != b["blind"]).sum()),
            "blind_gained": int((~a["blind"] & b["blind"]).sum()), "blind_lost": int((a["blind"] & ~b["blind"]).sum())}


DERIVED = ("dis_ratio_lo", "dis_ratio_hi", "heavy_acc1_mm", "heavy_acc3_mm", "agree_abs_mm", "agree_rel")


def alert_parameters(features_dir: Path, integ: dict[str, dict[str, pd.DataFrame]]) -> dict:
    """`alerts.derive`'s development parameters and behaviour, once per integ_ version: `integ[version][file]` replaces
    the frozen integ_ columns of that development file (version "frozen" keeps them)."""
    settings = alerts_settings()
    frames = {}
    for split in settings["derivation"]["dev_splits"]:
        for name in (hd.UNIVERSE_NAMES[split], hd.SAMPLE_NAMES[split]):
            frames[name] = load_feature_frame(name, features_dir)
    out = {}
    for version, tables in integ.items():
        universe, positives = [], []
        for name, frame in frames.items():
            table = tables.get(f"{name}_features.parquet")
            if table is not None:
                frame = frame.assign(**{c: table[c].to_numpy() for c in hf.COLUMNS})
            if name in hd.UNIVERSE_NAMES.values():
                universe.append(frame)
            else:
                positives.append(hd.in_domain_positives(frame))
        config, record = derive.derive_parameters(pd.concat(universe, ignore_index=True),
                                                  pd.concat(positives, ignore_index=True), settings)
        behaviour = record["development_behaviour"]
        out[version] = {"parameters": {k: getattr(config, k) for k in DERIVED},
                        "n_station_wet_rows": record["n_station_wet_rows"],
                        "universe_confidence_share": behaviour["universe_confidence_share"],
                        "universe_blind_share": behaviour["universe_blind_share"]}
    return out


def fold_taus(report_path: Path) -> dict[int, float]:
    """The OOF fold engines' combined-decision tau at the headline false-flag rate, from the engine report."""
    info = json.loads(Path(report_path).read_text(encoding="utf-8"))["oof"]["info"]
    return {int(entry["fold"]): float(entry["tau_" + f"{round(im.HEADLINE_FPR * 100)}pct"]) for entry in info}


def proxy_p_cal(rows: pd.DataFrame, features_path: Path, bundle_dir: Path) -> np.ndarray:
    """The frozen full engine's calibrated P(fault) on each row's real-series features (NaN where a row has none)."""
    bundle = im.load_bundle(bundle_dir)
    features = pd.read_parquet(features_path, columns=["station", "date", *bundle.columns])
    keys = rows[["station", "date"]].reset_index(drop=True)
    joined = keys.merge(features, on=["station", "date"], how="left", validate="one_to_one")
    out = np.full(len(rows), np.nan)
    have = joined[bundle.columns].notna().any(axis=1).to_numpy()
    if have.any():
        out[have] = bundle.score(joined.loc[have, bundle.columns].to_numpy(np.float32))[0]
    return out


def feature_names(path: Path) -> list[str]:
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            if line.startswith("feature_names="):
                return line.strip().split("=", 1)[1].split(" ")
    raise ValueError(f"{path} has no feature_names line")


def hazard_model_inputs(hazard_dir: Path) -> list[dict]:
    """Per frozen hazard model file: the number of inputs and of integ_ inputs."""
    out = []
    for sub in HAZARD_MODEL_DIRS:
        directory = hazard_dir / sub
        for path in [directory / "model.txt", *sorted((directory / "ensemble").glob("member_*.txt"))]:
            if path.is_file():
                names = feature_names(path)
                out.append({"file": path.relative_to(hazard_dir).as_posix(), "inputs": len(names),
                            "integ_inputs": sum(n.startswith(hf.PREFIX) for n in names)})
    return out


def _sd_counts(rows: pd.DataFrame) -> dict:
    kinds = rows["kind"].value_counts()
    by_year = rows.groupby([rows["date"].dt.year, "kind"]).size()
    dev = rows["date"] <= DEV_LAST_DAY
    return {"total": int(len(rows)), "by_kind": {k: int(v) for k, v in kinds.items()},
            "development_2007_2017": {k: int(v) for k, v in rows.loc[dev, "kind"].value_counts().items()},
            "from_2018": {k: int(v) for k, v in rows.loc[~dev, "kind"].value_counts().items()},
            "by_year": {f"{y}:{k}": int(v) for (y, k), v in by_year.items()}}


def _display(path: Path) -> str:
    for root in (PROJECT_ROOT, data_root()):
        try:
            return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
        except ValueError:
            continue
    return Path(path).name


def measure(features_dir: Path | None = None) -> dict:
    features_dir = Path(features_dir or hf.default_features_dir())
    oof = pd.read_parquet(integrity_dir() / OOF_NAME)
    window = load_station_set(start=hf.ENGINE_PERIOD[0], end=hf.ENGINE_PERIOD[1])
    rows = lookahead_rows(oof, window.values)
    taus = fold_taus(PROJECT_ROOT / ENGINE_REPORT)
    tau = rows["fold"].map(taus).to_numpy(np.float64)
    proxy = proxy_p_cal(rows, integrity_dir() / "features_real_2007.parquet", integrity_dir() / "model")
    fill = needs_fill(rows)
    if np.isnan(proxy[fill]).any():
        raise ValueError("the full engine has no features for some rows that need a p_cal")
    fills = {"causal_low": tau, "causal_proxy": np.minimum(proxy, tau), "causal_high": np.zeros(len(rows)),
             "strict": np.minimum(proxy, tau)}
    base = hf.station_days(oof, window.values, window.meta)
    variants = {v: patched(base, causal_outputs(rows, fills[v], strict=(v == "strict"))) for v in VARIANTS}
    config = load_config_file(data_root() / ALERT_CONFIG)
    files = {}
    dev_integ = {"frozen": {}, **{v: {} for v in VARIANTS}}
    for name in hf.feature_files(features_dir):
        available = set(pq.read_schema(features_dir / name).names)
        columns = ["cell_id", "date", "rain_acc_1", *[c for c in SOURCE_COLUMNS if c in available and c != "rain_acc_1"]]
        frame = pd.read_parquet(features_dir / name, columns=columns)
        lat, lon = hf.cell_coordinates(frame["cell_id"])
        frozen = pd.read_parquet(features_dir / "integ" / hf.integ_name(name), columns=hf.COLUMNS)
        before = hf.integ_features(base, lat, lon, frame["date"], frame["rain_acc_1"])
        reproduced = int(sum(changed(before[c].to_numpy(np.float64), frozen[c].to_numpy(np.float64)).sum()
                             for c in hf.COLUMNS))
        entry = {"rows": int(len(frame)), "first_day": str(frame["date"].min().date()),
                 "last_day": str(frame["date"].max().date()), "group": "development" if name in DEV_FILES else "2018_on",
                 "values_differing_from_frozen_integ": reproduced, "variants": {}}
        if entry["group"] == "development" and frame["date"].max() > DEV_LAST_DAY:
            raise ValueError(f"{name} is listed as development but reaches {entry['last_day']}")
        source = frame.drop(columns=["cell_id"])
        for variant, sd in variants.items():
            after = hf.integ_features(sd, lat, lon, frame["date"], frame["rain_acc_1"])
            any_change = np.zeros(len(frame), dtype=bool)
            per_column = {}
            for c in hf.COLUMNS:
                a, b = before[c].to_numpy(np.float64), after[c].to_numpy(np.float64)
                any_change |= changed(a, b)
                per_column[c] = difference_summary(a, b)
            entry["variants"][variant] = {"rows_changed_any_column": int(any_change.sum()), "columns": per_column,
                                          "alert_confidence": confidence_change(source, before, after, config)}
            if entry["group"] == "development":
                dev_integ[variant][name] = after
        files[name] = entry
    totals = {}
    for group in ("development", "2018_on"):
        names = [n for n, e in files.items() if e["group"] == group]
        totals[group] = {"files": names, "rows": sum(files[n]["rows"] for n in names),
                         "rows_changed_any_column": {v: sum(files[n]["variants"][v]["rows_changed_any_column"]
                                                            for n in names) for v in VARIANTS}}
    capped = fill & (proxy > tau)
    models = hazard_model_inputs(data_root() / "processed" / "hazard")
    v4 = [m for m in models if m["file"].startswith(("v4/", "model_v4_live/"))]
    return {
        "created_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "inputs": {"oof_outputs": _display(integrity_dir() / OOF_NAME), "features_dir": _display(features_dir),
                   "engine_report": ENGINE_REPORT, "alert_config": ALERT_CONFIG,
                   "proxy_engine": _display(integrity_dir() / "model")},
        "oof_flagged_days": int(oof["flagged"].sum()), "oof_l1_days": int(oof["l1_flag"].sum()),
        "days_unflagged_by_causal_flags": int((oof["flagged"] & ~hf.causal_flags(oof)).sum()),
        "station_days": _sd_counts(rows),
        "fold_tau": {str(k): v for k, v in sorted(taus.items())},
        "p_cal_fill": {"rows_needing_fill": int(fill.sum()),
                       "proxy_quantiles": {f"q{round(q * 100):02d}": float(np.quantile(proxy[fill], q)) for q in QUANTILES},
                       "proxy_capped_at_tau": int(capped.sum()),
                       "trust_production": float(rows.loc[fill, "trust"].max()),
                       "trust_causal_low_min": float((1 - tau[fill]).min())},
        "files": files, "totals": totals, "hazard_models": models,
        "alert_parameters": {"frozen_config": {k: getattr(config, k) for k in DERIVED},
                             "derived": alert_parameters(features_dir, dev_integ)},
        "v4": {"model_files": len(v4), "integ_inputs": sum(m["integ_inputs"] for m in v4),
               "dev_skill_change": "none: no v4 model file has an integ_ input, so its OOF predictions and FA@90 do not "
                                   "depend on the integ_ columns" if v4 and not any(m["integ_inputs"] for m in v4)
               else "v4 reads integ_ inputs: rescoring needed"},
    }


# ------------------------------------------------------------------------------------------------- report

def _size_row(column: str, s: dict) -> str:
    q, big = s.get("difference_quantiles"), s.get("abs_difference_at_least", {})
    cells = ([f"{q['q00']:+.3f}", f"{q['q05']:+.3f} / {q['q50']:+.3f} / {q['q95']:+.3f}", f"{q['q100']:+.3f}",
              f"{s['mean_abs_difference']:.3f}"] if q else ["-"] * 4)
    flips = f"{s['finite_to_nan']} / {s['nan_to_finite']}"
    return "| " + " | ".join([column, str(s["rows_changed"]), *cells, f"{big.get('1', 0)} / {big.get('5', 0)}", flips]) + " |"


def _parameter_rows(result: dict) -> list[str]:
    derived = result["alert_parameters"]["derived"]
    frozen = result["alert_parameters"]["frozen_config"]

    def cells(p):
        return " | ".join(f"{p[k]:.6f}" if k == "agree_rel" else f"{p[k]:.4f}" for k in DERIVED)
    rows = [f"| alert_config_v3.json (frozen) | {cells(frozen)} | - | - |"]
    for version, entry in derived.items():
        p = entry["parameters"]
        rows.append(f"| derived, {version} | {cells(p)}"
                    + f" | {entry['universe_confidence_share']['High']:.5f} | {entry['universe_blind_share']:.5f} |")
    return rows


def markdown(result: dict) -> str:
    sd, fill, totals = result["station_days"], result["p_cal_fill"], result["totals"]
    kinds = sd["by_kind"]
    lines = [
        "# Look-ahead in the integ_ station features (phase 9, a measurement only)", "",
        "Nothing frozen was changed and no model was retrained. Rows from 2018 on are counted, never scored against an "
        "outcome. Generated by `python -m aetherguard.integrity.lookahead_measure` from "
        "`data/processed/integrity/lookahead_measure/lookahead_result.json`.", "",
        "## The finding", "",
        "`causal_flags` keeps the first days of a stuck streak unflagged until the streak is confirmed on its third "
        "identical day, but the integrity engine sets trust 0 on every final L1 day (`engine.py`, p_fault 1), so "
        "`integ_features` still weights those readings by 0.001, a value that rests on the next one or two days. Rule S "
        "can retain an early streak day as a genuine extreme (weight 1.0) for the same later reason.", "",
        f"Of {result['oof_flagged_days']:,} flagged OOF station-days, {result['oof_l1_days']} carry an L1 (stuck) flag and "
        f"`causal_flags` unflags {result['days_unflagged_by_causal_flags']}. Station-days whose trust, genuine flag or "
        "flag rests on a later day:", "",
        "| kind | station-days | 2007-2017 | 2018-2024 |", "|---|---|---|---|",
        *[f"| {k} | {kinds.get(k, 0)} | {sd['development_2007_2017'].get(k, 0)} | {sd['from_2018'].get(k, 0)} |"
          for k in ("unconfirmed_low_trust", "unconfirmed_retained", "unconfirmed_model", "confirmed_unflagged")], "",
        "`unconfirmed_low_trust`: weight 0.001 from the later confirmation. `unconfirmed_retained`: kept as genuine "
        "(weight 1) by rule S before the confirmation. `unconfirmed_model`: the model flagged it too, so it stays flagged "
        "(no change). `confirmed_unflagged`: the opposite error in `causal_flags`: the streak is complete on the day, "
        "but an earlier day of it was retained by rule S, which restarts the rule's count, so a confirmed stuck reading "
        "is left usable; only variant `strict` flags these.", "",
        "## The causal value of the overwritten trust", "",
        f"The OOF fold engines were not saved and p_cal was overwritten, so for the {fill['rows_needing_fill']} rows that "
        "need it the model probability is bounded: the model did not flag them, so p_cal is at most the fold's tau "
        f"({', '.join(f'{v:.3f}' for v in result['fold_tau'].values())}). `causal_low` uses p_cal = tau (trust at least "
        f"{fill['trust_causal_low_min']:.3f}), `causal_high` p_cal = 0 (trust 1), `causal_proxy` the frozen full engine's "
        f"p_cal capped at tau (median {fill['proxy_quantiles']['q50']:.3f}, {fill['proxy_capped_at_tau']} of "
        f"{fill['rows_needing_fill']} capped). The production weight of all of them is 0.001 (largest stored trust "
        f"{fill['trust_production']:.3f}).", "",
        "## Rows whose integ_ columns change", "",
        "| rows | files | rows | causal_low | causal_proxy | causal_high | strict |", "|---|---|---|---|---|---|---|",
        *[f"| {g} | {len(t['files'])} | {t['rows']:,} | "
          + " | ".join(f"{t['rows_changed_any_column'][v]:,}" for v in VARIANTS) + " |"
          for g, t in totals.items()], "",
        "Per file (rows with any integ_ column changed, `causal_proxy`; the recomputed production columns differ from "
        "the frozen integ files in the stated number of values):", "",
        "| file | days | rows | changed | share | differing from frozen |", "|---|---|---|---|---|---|",
        *[f"| {n.replace('_features.parquet', '')} | {e['first_day']} to {e['last_day']} | {e['rows']:,} | "
          f"{e['variants']['causal_proxy']['rows_changed_any_column']:,} | "
          f"{e['variants']['causal_proxy']['rows_changed_any_column'] / e['rows']:.4%} | "
          f"{e['values_differing_from_frozen_integ']} |" for n, e in result["files"].items()], "",
        "## Size of the change (`causal_proxy`, per file)", "",
        "After minus before, over the changed rows where both values are finite (mm for the rain columns); the last "
        "column counts values that turn NaN / stop being NaN. Columns that do not change are left out.", "",
    ]
    for name, entry in result["files"].items():
        cols = entry["variants"]["causal_proxy"]["columns"]
        if not any(s["rows_changed"] for s in cols.values()):
            continue
        lines += [f"`{name.replace('_features.parquet', '')}` ({entry['group'].replace('_', ' ')})", "",
                  "| column | rows changed | min | p5 / median / p95 | max | mean abs | abs >= 1 / 5 | to NaN / from NaN |",
                  "|---|---|---|---|---|---|---|---|"]
        lines += [_size_row(c, s) for c, s in cols.items() if s["rows_changed"]]
        lines.append("")
    lines += ["Range over the variants (rows changed, `integ_trw_rain_1`, all files): "
              + "; ".join(f"{v} {sum(e['variants'][v]['columns']['integ_trw_rain_1']['rows_changed'] for e in result['files'].values()):,}"
                          for v in VARIANTS) + ".", "",
              "## Alert engine data confidence and blind flag", "",
              "`alerts.confidence.assess` on the same rows with both integ_ versions, no station out of distribution "
              "(an upper bound on the confidence changes; a station out of distribution makes a row not High anyway):", "",
              "| file | variant | confidence changed | blind gained | blind lost |", "|---|---|---|---|---|"]
    for name, entry in result["files"].items():
        for v in ("causal_low", "causal_proxy", "causal_high"):
            c = entry["variants"][v]["alert_confidence"]
            if c is not None and (c["confidence_changed"] or c["blind_changed"]):
                lines.append(f"| {name.replace('_features.parquet', '')} | {v} | {c['confidence_changed']} | "
                             f"{c['blind_gained']} | {c['blind_lost']} |")
    lines += ["", "Files and variants not listed have no change.", "",
              "## The alert parameters derived from development", "",
              "`alerts.derive.derive_parameters` on the development universe and in-domain positives (2007-2017), with the "
              "frozen integ_ columns and with each causal version; `agree_abs_mm` and `agree_rel` are the two that read "
              "integ_ columns. High and blind are the weighted universe shares of the derivation's development behaviour.", "",
              "| version | " + " | ".join(DERIVED) + " | High share | blind share |",
              "|---" * (len(DERIVED) + 3) + "|", *_parameter_rows(result), "",
              "## The hazard models", "",
              "| model file | inputs | integ_ inputs |", "|---|---|---|",
              *[f"| {m['file']} | {m['inputs']} | {m['integ_inputs']} |" for m in result["hazard_models"]
                if "/ensemble/" not in m["file"]],
              f"| ensemble members ({sum('/ensemble/' in m['file'] for m in result['hazard_models'])} files) | "
              f"{'/'.join(sorted({str(m['inputs']) for m in result['hazard_models'] if '/ensemble/' in m['file']}))} | "
              f"{sum(m['integ_inputs'] for m in result['hazard_models'] if '/ensemble/' in m['file'])} |", "",
              f"v4 development skill: {result['v4']['dev_skill_change']}. With the causal integ_ columns substituted, "
              "every v4 OOF prediction is the same, so the paired difference in pooled OOF FA@90 is 0 in every "
              "bootstrap resample (interval [0, 0]). The integ_ columns reach the hazard study only "
              "as meta columns (`integ_n_st_100km` for the with / without a nearby station split), and they reach the "
              "alert engine through the data confidence above.", "",
              "## Caveats", "",
              "- The causal p_cal of the overwritten days is bounded, not known; the three variants give the range.",
              "- The causal value is the one each reading had on its own day. A feature at date D could legitimately "
              "use a streak confirmed by D for the readings of D-1 and D-2 (`integ_trw_rain_3`); that is not modelled.",
              "- The live run computes the integ_ columns from the engine outputs of its own day, so it has no "
              "look-ahead; the offline columns used to develop the alert rules differ from it on the rows above.",
              "- Research prototype, not validated for issuing public warnings.", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Measure the look-ahead of the engine's retroactive trust in integ_.")
    parser.add_argument("--out-dir", type=Path, default=None)
    parser.add_argument("--report-only", action="store_true", help="render the report from an existing result file")
    args = parser.parse_args(argv)
    out_dir = args.out_dir or integrity_dir() / "lookahead_measure"
    result_path = out_dir / RESULT_NAME
    if args.report_only:
        result = json.loads(result_path.read_text(encoding="utf-8"))
    else:
        result = measure()
        out_dir.mkdir(parents=True, exist_ok=True)
        result_path.write_text(dumps_strict(result), encoding="utf-8")
    reports = PROJECT_ROOT / "reports"
    (reports / f"{REPORT_STEM}.json").write_text(dumps_strict(result), encoding="utf-8")
    (reports / f"{REPORT_STEM}.md").write_text(markdown(result), encoding="utf-8")
    print(f"wrote {_display(result_path)} and reports/{REPORT_STEM}.{{json,md}}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
