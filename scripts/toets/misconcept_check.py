#!/usr/bin/env python3
"""T4 — does each vraag catch its planned misconception? (specs/38 §6, D7)

Usage: misconcept_check.py <run_dir> [--opgave <id>]

Reads 34_misconcept/<opgave>.json (the toets-solver in mode misconcept: schema solver_answers), the items and their
traps (recomputed as calc_check IT14 does). Per vraag with a planned misconcept:
- calculation vraag: the misconception answer holds the vraag's correct final value → `catches: nee` (it would earn
  the points) unless the trap's wrong conclusion differs from the correct one (`deels`: caught only when the conclusion
  is scored, e.g. voordelig/nadelig); else `ja`, or `deels` when the trap reaches the correct conclusion by chance
  (IT14 warning: only the cv rule on the calculation catches it). `trap_realised` says whether the answer holds the trap's wrong value.
- explanation vraag (no calc): `catches: null`, status `explanation` — the verifier judges the answer text (V13).
- no answer: status `missing`.
Writes 34_misconcept_check.json (opgaven → vragen, summary). `nee` and `missing` are warnings here and findings for
the verifier (V13), not failures of this script. A run without 30_kennis.json: nothing to check.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

from calc_check import check_traps, evaluate, final_calc
from kcommon import intent_of, kennis_scope, norm_conclusion
from solver_compare import tolerance
from tcommon import Report, load_json, save_json, validate_schema
from toetsrun import ToetsRun, opt


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        print(__doc__)
        sys.exit(2)
    R = Path(argv[1])
    rep = Report("misconcept_check")
    if kennis_scope(R) is None:
        rep.info("MK", "no 30_kennis.json: no misconception check in this run")
        rep.print_and_exit()
    run = ToetsRun(R)
    bpv = {v["vraag_id"]: v for o in run.blueprint()["opgaven"] for v in o["vragen"]}
    out = []
    for oid, it in run.items(opt(argv, "--opgave")).items():
        planned = {vid: intent_of(b)["misconcept"] for vid, b in bpv.items() if vid.startswith(oid + "-") and intent_of(b)["misconcept"]}
        if not planned:
            continue
        mp = R / "34_misconcept" / f"{oid}.json"
        answers = {}
        if mp.exists():
            sol = load_json(mp)
            for e in validate_schema(sol, "solver_answers.schema.json")[:3]:
                rep.fail("MK", f"{oid}: {e}")
            answers = {a["vraag"]: a for a in sol.get("answers", [])}
        else:
            rep.warn("MK", f"{oid}: no misconception answers (34_misconcept/{oid}.json)")
        vals, _ = evaluate(it)
        traps = check_traps(Report("traps"), it, vals)
        rows = []
        for v in sorted(it["vragen"], key=lambda x: x["number"]):
            vid = v["vraag_id"]
            if vid not in planned:
                continue
            a = answers.get(v["number"])
            row = {"vraag_id": vid, "card_id": planned[vid], "status": None, "catches": None, "trap_realised": None,
                   "misconcept_answer": a["answer_text"] if a else None, "notes": a["ambiguity_notes"] if a else []}
            if not a:
                row["status"] = "missing"
                rep.warn("MK", f"{vid}: no misconception answer")
                rows.append(row)
                continue
            fc = final_calc(v)
            if not fc or fc not in vals:
                row.update({"status": "explanation", "model_answer": v["cv"]["model_answer"],
                            "wrong_conclusion": (v.get("trap") or {}).get("wrong_conclusion")})
                rows.append(row)
                continue
            calc = next(c for c in v["cv"]["calc"] if c["name"] == fc)
            correct, tol = vals[fc]["value"], tolerance(calc)
            nums = [n["value"] for n in a["numbers"]]
            hits_correct = any(abs(n - correct) <= tol + 1e-9 for n in nums)
            tr = traps.get(vid) or {}
            wrong = tr.get("wrong_value")
            row["trap_realised"] = wrong is not None and any(abs(n - wrong) <= tol + 1e-9 for n in nums)
            row.update({"status": "calculation", "correct_final": correct, "trap_value": wrong,
                        "misconcept_numbers": a["numbers"]})
            trap_ = v.get("trap") or {}
            other_conclusion = (trap_.get("wrong_conclusion") and trap_.get("correct_conclusion")
                                and norm_conclusion(trap_["wrong_conclusion"]) != norm_conclusion(trap_["correct_conclusion"]))
            if hits_correct and other_conclusion:
                row["catches"] = "deels"
                row["note"] = "same number, other conclusion: caught only when the conclusion is scored (verifier V13)"
            elif hits_correct:
                row["catches"] = "nee"
                rep.warn("MK", f"{vid}: the misconception answer holds the correct final value ({calc['shown']}): not caught")
            elif tr.get("same_conclusion"):
                row["catches"] = "deels"
            else:
                row["catches"] = "ja"
            if row["catches"] != "nee" and wrong is not None and not row["trap_realised"]:
                rep.info("MK", f"{vid}: caught, but the misconception solver did not reach the trap value {wrong}")
            rows.append(row)
        out.append({"opgave_id": oid, "vragen": rows})
    summary = dict(Counter(r["catches"] or r["status"] for o in out for r in o["vragen"]))
    save_json(R / "34_misconcept_check.json", {"opgaven": out, "summary": summary})
    rep.info("MK", f"{summary}")
    rep.print_and_exit()


if __name__ == "__main__":
    main(sys.argv)
