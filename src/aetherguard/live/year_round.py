"""The adopted year-round treatment of lead 0's levels: `uncertain_high` off where the treatment says so (live wiring).

    treatment = load(cfg)              # None unless `year_round.enabled`; fails loudly on a changed or unadopted file
    record = day_record(treatment, day)        # what run.json stores under `year_round`
    config = lead0_config(alert_config, record) # the AlertConfig lead 0's engine and the audit use that day

Why. The year-round study (`verify.year_round`, spec docs/superpowers/specs/2026-11-17-aetherguard-year-round.md) chose
per season, on development data, whether lead 0 keeps the `uncertain_high` raise to Watch, and its one held-out look
adopted the October-December choice by the declared rule (`reports/phase8_year_round.json`, `heldout.decision.adopt`).
The treatment lives in the frozen file `levels_year_round.json` (thresholds per season and region, the season's
`uncertain_high` flag). The live run reads it only through the `year_round` block of `configs/live_run.yaml`, and only
after checking that the file's sha256 is the one the committed criterion names and that the look adopted it: a file
changed after the look, or a treatment no look adopted, stops the run with an error instead of publishing levels nobody
tested.

What is wired. The `uncertain_high` flag of the day's season: off means the engine tests the point risk itself
(`AlertConfig.uncertain_percentile = None`, the engine's documented switch), so no below-Watch point is raised to
Watch; the blind escalation, the rain cap, the hold release and the hysteresis are unchanged. Thresholds are not
scaled: every season of the adopted file has scale 1, and a file with any other scale is refused, because scaling is
not wired. Only lead 0 is treated (the chain the study and the look tested); the forecast leads keep their own
`lead_uncertain_bound` rule.
"""
from __future__ import annotations

import dataclasses
import json
from dataclasses import dataclass
from datetime import date

from ..alerts.config import AlertConfig
from ..manifest import sha256_file
from .sources import project_path

KEY = "year_round"


class YearRoundError(ValueError):
    """The configured treatment cannot be applied as adopted."""


@dataclass(frozen=True)
class Treatment:
    levels: str                     # the file as configured (project-relative)
    sha256: str
    seasons: dict                   # season name -> {"months": [...], "uncertain_high": bool}

    def season_of(self, day: date) -> str:
        for name, block in self.seasons.items():
            if day.month in block["months"]:
                return name
        raise YearRoundError(f"{self.levels}: no season holds month {day.month}")

    def uncertain_high(self, day: date) -> bool:
        return bool(self.seasons[self.season_of(day)]["uncertain_high"])


def load(cfg: dict) -> Treatment | None:
    """The treatment the `year_round` block names, checked (module doc); None when the block is absent or disabled."""
    block = cfg.get(KEY) or {}
    if not block.get("enabled"):
        return None
    levels, criterion = project_path(block["levels"]), project_path(block["criterion"])
    report = json.loads(criterion.read_text(encoding="utf-8"))
    expected = report["heldout_criterion"]["treatment_document_sha256"]
    decision = (report.get("heldout") or {}).get("decision") or {}
    if decision.get("adopt") is not True:
        raise YearRoundError(f"{block['criterion']}: the held-out look did not adopt the treatment "
                             f"(adopt={decision.get('adopt')!r}); it is not applied")
    got = sha256_file(levels)
    if got != expected:
        raise YearRoundError(f"{block['levels']}: sha256 {got} differs from the {expected} the adopted criterion names "
                             f"({block['criterion']}); the treatment is not applied")
    document = json.loads(levels.read_text(encoding="utf-8"))
    seasons = {}
    for name, entry in document["seasons"].items():
        if float(entry["scale"]) != 1.0:
            raise YearRoundError(f"{block['levels']}: season {name} scales the thresholds by {entry['scale']}; only the "
                                 "uncertain_high flag is wired")
        seasons[name] = {"months": [int(m) for m in entry["months"]], "uncertain_high": bool(entry["uncertain_high"])}
    months = sorted(m for entry in seasons.values() for m in entry["months"])
    if months != list(range(1, 13)):
        raise YearRoundError(f"{block['levels']}: the seasons must hold every month once, got {months}")
    return Treatment(str(block["levels"]), got, seasons)


def day_record(treatment: Treatment | None, day: date) -> dict:
    """run.json's `year_round` entry of `day`."""
    if treatment is None:
        return {"enabled": False}
    return {"enabled": True, "levels": treatment.levels, "sha256": treatment.sha256, "season": treatment.season_of(day),
            "uncertain_high": treatment.uncertain_high(day)}


def lead0_config(alert_config: AlertConfig, record: dict | None) -> AlertConfig:
    """The alert configuration of lead 0 on a day with `record`: `uncertain_high` switched off when the record says so."""
    if record and record.get("enabled") and record.get("uncertain_high") is False:
        return dataclasses.replace(alert_config, uncertain_percentile=None)
    return alert_config
