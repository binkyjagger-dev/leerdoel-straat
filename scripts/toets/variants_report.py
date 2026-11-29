#!/usr/bin/env python3
"""T3b — the teacher's overview of variants A and B for pause V (specs/38 §5.5).

Usage: variants_report.py <run_dir>

Reads 33_varianten/<opgave>.A.json and .B.json (both checked with the T3 checks and --file), the blueprint, the order,
R/30_kennis.json and the check reports 33_checks/<opgave>.{A,B}.calc.json (traps). Writes R/output/varianten.md
(Dutch): per opgave the intro and bronnen of A and, when they differ, of B; per vraag A and B side by side with the
planned misconcept, each variant's mechanism (`variant_mechanism` on the vraag, else the blueprint's), the task, the
scorepunten and the trap's wrong value next to the correct one. Fails when a variant file is missing or holds other
vraag ids than the blueprint.
"""
from __future__ import annotations

import sys
from pathlib import Path

from calc_check import check_traps, evaluate, final_calc
from kcommon import intent_of, kennis_scope
from student_build import md_table
from tcommon import Report, lead_task, load_json
from toetsrun import ToetsRun


def intro_md(it: dict) -> list[str]:
    L = [it["intro"], ""]
    for s in sorted(it["sources"], key=lambda x: x["n"]):
        L += [f"*Informatiebron {s['n']} {s['title']}*", ""]
        if s.get("text"):
            L += [s["text"], ""]
        if s.get("table"):
            L += md_table(s["table"]) + [""]
    return L


def vraag_md(v: dict, label: str, mech: str | None, trap: dict | None, vals: dict) -> list[str]:
    lead, task = lead_task(v)
    L = [f"**Variant {label}**" + (f" — mechanisme *{mech}*" if mech else ""), ""]
    if lead.strip():
        L += [lead, ""]
    L += [f"**{v['points']}p** {task}", ""]
    L += [f"- {s['text']} ({s['points']}p)" for s in v["cv"]["scorepunten"]]
    if trap:
        fc = final_calc(v)
        right = next((c["shown"] for c in v["cv"]["calc"] if c["name"] == fc), None)
        if trap.get("wrong_shown"):
            L.append(f"- *Fout antwoord van het misconcept:* {trap['wrong_shown']}" + (f" (goed: {right})" if right else ""))
        if trap.get("wrong_conclusion"):
            L.append(f"- *Foute conclusie van het misconcept:* {trap['wrong_conclusion']}")
        rules = v["cv"]["rules"]
        if 0 <= trap.get("cv_rule_index", -1) < len(rules):
            L.append(f"- *Regel:* {rules[trap['cv_rule_index']]}")
    L.append("")
    return L


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        print(__doc__)
        sys.exit(2)
    R = Path(argv[1])
    rep = Report("variants_report")
    run = ToetsRun(R)
    bp = run.blueprint()
    order = load_json(R / "31_order.json")
    scope = kennis_scope(R)
    cards = {c["card_id"]: c for g in (scope or {}).get("groups", []) for c in g["cards"]}
    n_v = sum(len(o["vragen"]) for o in bp["opgaven"] if not o.get("reused_from"))
    L = ["# Varianten A en B — pauze V", "",
         f"{order.get('title') or 'Toets'} · {len(bp['opgaven'])} opgaven, {n_v} vragen te kiezen", "",
         "Per vraag ziet u **variant A** (volgt het geplande mechanisme) en **variant B** (hetzelfde misconcept, een ander "
         "mechanisme of een andere invalshoek), elk met de kern van het correctievoorschrift en het foute antwoord dat het "
         "misconcept oplevert. Beide varianten doorstaan alle controles.", "",
         "**Uw keuze per vraag:** **A**, **B** of **geen van beide** (+ opmerking). Daarna voegt schrijver R de gekozen "
         "vragen samen tot één opgave en maakt de gegevens weer consistent.", "", "---", ""]
    for o in bp["opgaven"]:
        oid = o["opgave_id"]
        if o.get("reused_from"):
            continue
        files = {x: R / "33_varianten" / f"{oid}.{x}.json" for x in ("A", "B")}
        missing = [str(p.name) for p in files.values() if not p.exists()]
        if missing:
            rep.fail("VR", f"{oid}: missing {', '.join(missing)}")
            continue
        var = {x: load_json(p) for x, p in files.items()}
        ids = [v["vraag_id"] for v in o["vragen"]]
        for x, it in var.items():
            if sorted(v["vraag_id"] for v in it["vragen"]) != sorted(ids):
                rep.fail("VR", f"{oid}.{x}: vraag ids differ from the blueprint")
        if rep.failed:
            continue
        L += [f"## {oid} {var['A']['title']}", "", "### Intro en bronnen — variant A", ""] + intro_md(var["A"])
        if intro_md(var["B"]) != intro_md(var["A"]):
            L += ["### Intro en bronnen — variant B", ""] + intro_md(var["B"])
        else:
            L += ["*Variant B heeft dezelfde intro en bronnen.*", ""]
        calc = {}
        for x, it in var.items():
            vals, _ = evaluate(it)
            calc[x] = (vals, check_traps(Report("t"), it, vals))
        for b in sorted(o["vragen"], key=lambda v: v["number"]):
            it_ = intent_of(b)
            card = cards.get(it_["misconcept"]) if it_["misconcept"] else None
            L += [f"### Vraag {b['number']} ({b['vraag_id']}, {b['points']}p)", ""]
            if card:
                L += [f"*Misconcept {card['card_id']}:* {card['misconception']}", ""]
            elif it_["no_misconcept_reason"]:
                L += [f"*Geen misconcept:* {it_['no_misconcept_reason']}", ""]
            for x in ("A", "B"):
                v = next(v for v in var[x]["vragen"] if v["vraag_id"] == b["vraag_id"])
                mech = v.get("variant_mechanism") or (it_["mechanism"] if x == "A" else None)
                L += vraag_md(v, x, mech, v.get("trap"), calc[x][0])
            L += ["Keuze: A / B / geen van beide — opmerking:", ""]
        L += ["---", ""]
    out = R / "output" / "varianten.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    if not rep.failed:
        out.write_text("\n".join(L), encoding="utf-8")
        rep.info("VR", f"{n_v} vragen -> {out}")
    rep.print_and_exit()


if __name__ == "__main__":
    main(sys.argv)
