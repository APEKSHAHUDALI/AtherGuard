"""Promote a challenger that its own held-out look adopted into a frozen live model directory.

    python -m aetherguard.hazard.promote --study configs/hazard_v4_int.yaml --name model_v4_int_live

Copies the challenger's model files from `data/processed/hazard/<study output_dir>/models/<challenger>/` to
`data/processed/hazard/<name>/` (never over an existing directory), writes its development record as `cv_results.json`,
writes `configs/hazard_<name>.yaml` (the model directory and the study's committed report, the two files the freeze
covers besides the model) and freezes the directory with `hazard.freeze`. The live run then scores lead 0 with it when
`configs/live_run.yaml` names that file as `lead0_model_config`. Refuses unless the study's `heldout.json` adopted it, or,
for a challenger adopted by another study's look (W7b: v4-static adopted for the forecast leads by `live.leads_v5_heldout`),
unless the record `--heldout` names adopted it; `--report-stem` then names that look's committed report.

    python -m aetherguard.hazard.promote --study configs/hazard_v4_static.yaml --name model_v4_static_live \
        --heldout data/processed/lead_intensity/heldout_v5/heldout_result.json --report-stem phase8_leads_v5_heldout
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

from ..config import PROJECT_ROOT, data_root
from ..manifest import sha256_file
from . import model as hm
from . import v4_int as study_runner
from .freeze import default_external_files, write_freeze
from .jsonio import dump_json

COPIED = (hm.MODEL_FILE, hm.CALIBRATOR_FILE, hm.REGION_CALIBRATOR_FILE, hm.CARD_FILE)


class NotAdoptedError(RuntimeError):
    """The study's own held-out look did not adopt the challenger (or was not taken)."""


def check_binding(record: dict, source: Path, path: Path) -> None:
    """The adoption record must name the files it adopted, and they must be the challenger's files in `source`: its
    `model_sha256` (top level or in `preflight`, per file name, as live.leads_v5_heldout writes it) or its
    `provenance.card_sha256` (as hazard.v4_int writes it)."""
    digests = dict(record.get("model_sha256") or (record.get("preflight") or {}).get("model_sha256") or {})
    card = (record.get("provenance") or {}).get("card_sha256")
    if card:
        digests.setdefault(hm.CARD_FILE, card)
    if not digests:
        raise NotAdoptedError(f"{hm.display_path(path)} does not identify the model files it adopted: nothing is promoted")
    wrong = [file for file, digest in digests.items()
             if not (source / file).is_file() or sha256_file(source / file) != digest]
    if wrong:
        raise NotAdoptedError(f"{hm.display_path(path)} adopted other model files than {hm.display_path(source)} "
                              f"({', '.join(sorted(wrong))} differ): nothing is promoted")


def promote(study: dict, name: str, configs_dir: Path | None = None, heldout: Path | None = None,
            report_stem: str | None = None) -> Path:
    """The frozen live directory of the study's adopted challenger; see the module doc. `heldout` is the adoption record when
    it is not the study's own `heldout.json`, `report_stem` the committed report of that look."""
    if Path(name).name != name or not name.startswith("model_"):
        raise ValueError(f"name must be a plain directory name starting with model_, got {name!r}")
    out = study_runner.output_dir(study)
    heldout = Path(heldout) if heldout is not None else out / study_runner.HELDOUT
    stem = report_stem or study["report_stem"]
    if not heldout.is_file() or json.loads(heldout.read_text(encoding="utf-8"))["decision"]["adopt"] is not True:
        raise NotAdoptedError(f"{hm.display_path(heldout)} does not adopt {study['challenger']}: nothing is promoted")
    source = out / study_runner.MODEL_SUBDIR / study["challenger"]
    check_binding(json.loads(heldout.read_text(encoding="utf-8")), source, heldout)
    target = data_root() / "processed" / "hazard" / name
    if target.exists():
        raise FileExistsError(f"{target} exists; a live model directory is never overwritten")
    report = PROJECT_ROOT / "reports" / f"{stem}.json"
    if not report.is_file():
        raise FileNotFoundError(f"{report} not found: write and commit the study's report first")
    config = Path(configs_dir or PROJECT_ROOT / "configs") / f"hazard_{name}.yaml"
    if config.exists():
        raise FileExistsError(f"{config} exists")
    dev = study_runner.load_dev_results(study)                       # everything that can fail before anything is written
    selected = {"name": study["challenger"], **dev["candidates"][study["challenger"]]}
    target.mkdir(parents=True)
    try:
        for file in COPIED:
            if (source / file).is_file():
                shutil.copy2(source / file, target / file)
        shutil.copytree(source / hm.ENSEMBLE_DIR, target / hm.ENSEMBLE_DIR)
        dump_json(target / "cv_results.json", {"promoted_from": hm.display_path(source), "heldout": hm.display_path(heldout),
                                               **dev, "selected": selected})
        config.write_text(f"# The live copy of {study['challenger']}, adopted on its held-out look ({report.name}); written by\n"
                          f"# python -m aetherguard.hazard.promote. The live run reads only model_dir; the freeze also covers\n"
                          f"# this file and the report named by cv_report_stem.\n"
                          f"model_dir: {name}\ncv_report_stem: {stem}\n", encoding="utf-8")
        write_freeze(target, default_external_files(config))
    except BaseException:                                            # no half-built live directory: a retry starts clean
        shutil.rmtree(target, ignore_errors=True)
        config.unlink(missing_ok=True)
        raise
    return target


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--study", type=Path, required=True, help="the study configuration (e.g. configs/hazard_v4_int.yaml)")
    parser.add_argument("--name", required=True, help="the live directory under data/processed/hazard, e.g. model_v4_int_live")
    parser.add_argument("--heldout", type=Path, default=None, help="the adoption record when it is not the study's heldout.json")
    parser.add_argument("--report-stem", default=None, help="the committed report of that look (reports/<stem>.json)")
    args = parser.parse_args(argv)
    target = promote(study_runner.load_study(args.study), args.name, heldout=args.heldout, report_stem=args.report_stem)
    print(f"promoted and frozen: {hm.display_path(target)}; configuration configs/hazard_{args.name}.yaml")
    return 0


if __name__ == "__main__":
    sys.exit(main())
