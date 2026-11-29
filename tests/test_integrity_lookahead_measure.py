import numpy as np
import pandas as pd
import pytest

from aetherguard.integrity import hazard_features as hf
from aetherguard.integrity import lookahead_measure as lm
from aetherguard.integrity.neighbours import haversine_km

INDEX = pd.date_range("2010-06-01", periods=10, freq="D").as_unit("ns")
STUCK = "l1:stuck"
RETAINED = "l1:stuck;stuck_corroborated_by:imd,chirps"


def engine_outputs(values: pd.DataFrame, overrides: dict) -> pd.DataFrame:
    """OOF-like outputs: every observed day clean with trust 0.95, then `overrides[(station, day)] = (flagged,
    genuine, p_fault, reasons, l1_reason)`."""
    rows = []
    for station in values.columns:
        for day, date in enumerate(values.index):
            flagged, genuine, p_fault, reasons, l1_reason = overrides.get((station, day), (False, False, 0.05, "", ""))
            rows.append({"station": station, "date": date, "trust": 1.0 - p_fault, "p_fault": p_fault,
                         "flagged": flagged, "genuine_extreme": genuine, "reasons": reasons,
                         "l1_flag": bool(l1_reason), "l1_reason": l1_reason, "fold": np.int8(0)})
    return pd.DataFrame(rows)


def fixture():
    values = pd.DataFrame({"A": [1.0, 2.0, 5.0, 5.0, 5.0, 0.0, 4.0, 1.0, 2.0, 3.0],
                           "B": [0.0, 1.0, 2.0, 0.5, 4.0, 3.0, 3.0, 3.0, 1.0, 0.0]}, index=INDEX)
    flagged_l1 = (True, False, 1.0, STUCK, "stuck")
    overrides = {("A", 2): flagged_l1, ("A", 3): flagged_l1, ("A", 4): flagged_l1,
                 ("B", 5): (False, True, 0.1, RETAINED, "stuck"), ("B", 6): flagged_l1, ("B", 7): flagged_l1}
    return values, engine_outputs(values, overrides)


def kinds(rows):
    return {(r.station, r.date): r.kind for r in rows.itertuples()}


def test_early_streak_days_are_classified_by_their_position_in_the_streak():
    values, oof = fixture()
    rows = lm.lookahead_rows(oof, values)
    assert kinds(rows) == {("A", INDEX[2]): "unconfirmed_low_trust", ("A", INDEX[3]): "unconfirmed_low_trust",
                           ("B", INDEX[5]): "unconfirmed_retained", ("B", INDEX[6]): "unconfirmed_low_trust",
                           ("B", INDEX[7]): "confirmed_unflagged"}
    assert rows.set_index(["station", "date"]).loc[("B", INDEX[7]), "position"] == 3
    assert not hf.causal_flags(oof)[(oof.station == "B") & (oof.date == INDEX[7])].item()   # the rule's own miss


def test_causal_outputs_restore_the_own_day_trust_and_drop_the_early_retention():
    values, oof = fixture()
    rows = lm.lookahead_rows(oof, values)
    out = lm.causal_outputs(rows, np.full(len(rows), 0.2)).set_index(["station", "date"])
    assert out.loc[("A", INDEX[2]), "trust"] == pytest.approx(0.8)
    assert out.loc[("B", INDEX[5]), "trust"] == pytest.approx(0.9)          # stored p_cal, not the fill
    assert not out["genuine"].any() and not out["flagged"].any()
    strict = lm.causal_outputs(rows, np.full(len(rows), 0.2), strict=True).set_index(["station", "date"])
    assert strict.loc[("B", INDEX[7]), "flagged"] and strict["flagged"].sum() == 1
    assert strict.loc[("B", INDEX[6]), "trust"] == pytest.approx(0.8)


def test_patched_station_days_change_the_trust_weighted_rain():
    values, oof = fixture()
    meta = pd.DataFrame({"lat": [20.0, 20.45], "lon": [75.0, 75.0]}, index=["A", "B"])
    base = hf.station_days(oof, values, meta)
    rows = lm.lookahead_rows(oof, values)
    causal = lm.patched(base, lm.causal_outputs(rows, np.zeros(len(rows))))
    i = 2
    assert base.trust[i, 0] == 0.0 and causal.trust[i, 0] == 1.0
    before = hf.integ_features(base, [20.0], [75.0], [INDEX[i]], [5.0]).iloc[0]["integ_trw_rain_1"]
    after = hf.integ_features(causal, [20.0], [75.0], [INDEX[i]], [5.0]).iloc[0]["integ_trw_rain_1"]
    w_b = 0.95 / float(haversine_km(20.0, 75.0, 20.45, 75.0)) ** 2     # A sits on the cell: distance floored at 1 km
    assert before == pytest.approx((0.001 * 5.0 + w_b * 2.0) / (0.001 + w_b), rel=1e-5)
    assert after == pytest.approx((1.0 * 5.0 + w_b * 2.0) / (1.0 + w_b), rel=1e-5)


def test_unhandled_inputs_are_refused():
    values, oof = fixture()
    dup = oof.copy()
    dup.loc[(dup.station == "A") & (dup.date == INDEX[2]), "l1_reason"] = "duplicate_block"
    with pytest.raises(ValueError, match="only stuck"):
        lm.lookahead_rows(dup, values)
    heavy = values.copy()
    heavy.loc[INDEX[2]:INDEX[4], "A"] = 25.0
    model = oof.copy()
    model.loc[(model.station == "A") & (model.date == INDEX[2]), "reasons"] = "model;" + STUCK
    with pytest.raises(ValueError, match="20 mm"):
        lm.lookahead_rows(model, heavy)


def test_hazard_model_inputs_count_integ_names(tmp_path):
    (tmp_path / "model_v4_live" / "ensemble").mkdir(parents=True)
    (tmp_path / "model_v4_live" / "model.txt").write_text("tree\nfeature_names=a integ_trw_rain_1 b\n", encoding="utf-8")
    (tmp_path / "model_v4_live" / "ensemble" / "member_00.txt").write_text("feature_names=a b\n", encoding="utf-8")
    assert lm.hazard_model_inputs(tmp_path) == [
        {"file": "model_v4_live/model.txt", "inputs": 3, "integ_inputs": 1},
        {"file": "model_v4_live/ensemble/member_00.txt", "inputs": 2, "integ_inputs": 0}]
