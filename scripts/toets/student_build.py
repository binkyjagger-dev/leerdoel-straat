#!/usr/bin/env python3
"""T4 — the student version per opgave for the blind solver and the labellers (specs/33 §3 T4).

Usage: student_build.py <run_dir> [--opgave <id>] [--check-unchanged]

Writes 34_student/<opgave>.md from 33_items/<opgave>.json: title, intro, the vragen (the lead as plain paragraphs
above the points line, then "**2p 3** task", as the CE prints it; specs/36 §5.1; a legacy stem is the task),
the informatiebronnen (text, table, figure path) and the uitwerkbijlage. No correctievoorschrift, no data block,
no writer notes, no blueprint content. Figures point to figures/<id>.png (student version, without answer lines);
a game_matrix figure with a `table` is written as a Markdown table. Also writes 34_student/<opgave>.scoring.json (points
and scorepunt points per vraag, the part of the cv the labellers read).
--check-unchanged (specs/38 D8, after a repair): exit 0 and write nothing when the student text and the scoring
structure are unchanged (only solver_compare, misconcept_check, realized and the verifier rerun); else write the new
version and exit 1 (full T4 for that opgave).
"""
from __future__ import annotations

import sys
from pathlib import Path

from tcommon import lead_task, load_json, save_json
from toetsrun import ToetsRun, opt


def md_table(rows: list[list]) -> list[str]:
    if not rows:
        return []
    rows = [[("" if c is None else str(c)) for c in r] for r in rows]
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    return ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w] + ["| " + " | ".join(r) + " |" for r in rows[1:]]


def build(R: Path, it: dict, number: int) -> str:
    figs = {f["figure_id"]: f for f in it["figures"]}
    L = [f"# Opgave {number} {it['title']}", "", it["intro"], ""]
    for v in sorted(it["vragen"], key=lambda x: x["number"]):
        lead, task = lead_task(v)
        if lead.strip():
            L += [lead, ""]
        L += [f"**{v['points']}p {v['number']}** {task}", ""]
    if it["sources"]:
        L += ["## Informatiebronnen", ""]
    for s in sorted(it["sources"], key=lambda x: x["n"]):
        L += [f"### Informatiebron {s['n']} {s['title']}", ""]
        if s.get("text"):
            L += [s["text"], ""]
        if s.get("table"):
            L += md_table(s["table"]) + [""]
        if s.get("figure_id"):
            f = figs.get(s["figure_id"], {})
            if f.get("spec", {}).get("type") == "game_matrix" and f["spec"].get("table"):
                L += md_table(f["spec"]["table"]) + [""]
            else:
                L += [f"![{s['title']}](../figures/{s['figure_id']}.png)", ""]
    ub = [v for v in sorted(it["vragen"], key=lambda x: x["number"]) if v.get("uitwerkbijlage")]
    if ub:
        L += ["## Uitwerkbijlage", ""]
        for v in ub:
            u = v["uitwerkbijlage"]
            L += [f"### Bij vraag {v['number']}", ""]
            if u.get("rows"):
                L += md_table(u["rows"]) + [""]
            if u.get("figure_id"):
                L += [f"![uitwerkbijlage](../figures/{u['figure_id']}.png)", ""]
            if u.get("text"):
                L += [u["text"], ""]
    return "\n".join(L)


def scoring(it: dict) -> dict:
    """What the labellers read from the cv besides the student text: points and scorepunt points per vraag."""
    return {v["vraag_id"]: {"points": v["points"], "scorepunten": [s["points"] for s in v["cv"]["scorepunten"]]}
            for v in it["vragen"]}


def main(argv: list[str]) -> None:
    if len(argv) < 2:
        print(__doc__)
        sys.exit(2)
    R = Path(argv[1])
    run = ToetsRun(R)
    order = [o["opgave_id"] for o in run.blueprint()["opgaven"]]
    only = opt(argv, "--opgave")
    check = "--check-unchanged" in argv
    (R / "34_student").mkdir(exist_ok=True)
    changed = []
    for oid, it in run.items(only).items():
        n = order.index(oid) + 1 if oid in order else int(oid.lstrip("O"))
        text, fp = build(R, it, n), scoring(it)
        md, fpp = R / "34_student" / f"{oid}.md", R / "34_student" / f"{oid}.scoring.json"
        if check:
            old_fp = load_json(fpp) if fpp.exists() else None
            same_text = md.exists() and md.read_text(encoding="utf-8") == text
            if same_text and old_fp == fp:
                print(f"[student_build] {oid}: student version and scoring structure unchanged")
                continue
            why = [] if same_text else ["student text"]
            if old_fp != fp:
                why.append("scoring structure" if old_fp is not None else "no earlier scoring fingerprint")
            changed.append(f"{oid} ({', '.join(why)})")
        md.write_text(text, encoding="utf-8")
        save_json(fpp, fp)
        print(f"[student_build] 34_student/{oid}.md ({len(it['vragen'])} vragen)")
    if check and changed:
        print(f"[student_build] changed: {'; '.join(changed)} — run T4 in full for these opgaven")
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv)
