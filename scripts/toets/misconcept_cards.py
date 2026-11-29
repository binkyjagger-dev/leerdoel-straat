#!/usr/bin/env python3
"""T4 — the misconception solver's input per opgave (specs/38 §6).

Usage: misconcept_cards.py <run_dir> [--opgave <id>]

Writes R/34_misconcept_cards/<opgave>.json: per vraag whose blueprint intent names a misconcept, the card's
`misconception` and `typical_wrong_answer` (from R/30_kennis.json) — nothing else: no cv, no trap, no catching
question, no blueprint. The toets-solver in mode `misconcept` reads only this file and 34_student/<opgave>.md.
A run without R/30_kennis.json has no misconception check: the script says so and writes nothing.
"""
from __future__ import annotations

import sys
from pathlib import Path

from kcommon import intent_of, kennis_scope
from tcommon import save_json
from toetsrun import ToetsRun, opt


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        print(__doc__)
        sys.exit(2)
    R = Path(argv[1])
    scope = kennis_scope(R)
    if scope is None:
        print("[misconcept_cards] no 30_kennis.json: no misconception check in this run")
        return
    cards = {c["card_id"]: c for g in scope["groups"] for c in g["cards"]}
    run = ToetsRun(R)
    only = opt(argv, "--opgave")
    missing = []
    for o in run.blueprint()["opgaven"]:
        if only and o["opgave_id"] != only or o.get("reused_from"):
            continue
        rows = []
        for v in sorted(o["vragen"], key=lambda x: x["number"]):
            cid = intent_of(v)["misconcept"]
            if not cid:
                continue
            c = cards.get(cid)
            if c is None:
                missing.append(f"{v['vraag_id']}: card {cid} not in 30_kennis.json")
                continue
            rows.append({"vraag": v["number"], "card_id": cid, "misconception": c["misconception"],
                         "typical_wrong_answer": c["typical_wrong_answer"]})
        save_json(R / "34_misconcept_cards" / f"{o['opgave_id']}.json", {"opgave_id": o["opgave_id"], "vragen": rows})
        print(f"[misconcept_cards] 34_misconcept_cards/{o['opgave_id']}.json ({len(rows)} vragen)")
    if missing:
        sys.exit("[misconcept_cards] " + "; ".join(missing))


if __name__ == "__main__":
    main(sys.argv)
