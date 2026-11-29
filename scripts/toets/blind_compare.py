#!/usr/bin/env python3
"""Blind comparison of two toetsen (specs/38 D9, §8): a tool for proeven, not a step of every run.

Usage:
  blind_compare.py build <run_dir> --against <other_run_dir> [--seed <n>]
        -> R/output/blind-vergelijking.md (all vragen of both toetsen, grouped per leerdoel, shuffled, numbered 1…n,
           each with its context letter and its scorepunten — not the cv rules, which would give the origin away)
           and R/blind-sleutel.json (the key: do not show it to the teacher)
  blind_compare.py tally <run_dir> <oordeel.json>
        oordeel.json = {"items": [{"nr": 1, "oordeel": "goed|aanpassen|weg", "opmerking": "…"}, …]} (transcribed and read
        back) -> R/blind-oordeel.json (joined with the key) and R/output/blind-telling.md: per origin goed/aanpassen/weg,
        and for this run's vragen the misconceptions and mechanisms of the *goed* vragen

The leerdoel of a vraag is the group with most of its scorepunt points (ties: the lower group id). Contexts get
letters A, B, … shuffled over both toetsen; origin is 'nieuw' (run_dir) or 'oud' (--against).
"""
from __future__ import annotations

import random
import sys
from collections import Counter, defaultdict
from pathlib import Path

from kcommon import intent_of
from student_build import md_table
from tcommon import lead_task, load_json, save_json
from toetsrun import ToetsRun, opt


def vragen_of(R: Path, origin: str, crit: dict) -> list[dict]:
    run = ToetsRun(R)
    bp = {v["vraag_id"]: v for o in run.blueprint()["opgaven"] for v in o["vragen"]}
    out = []
    for oid, it in sorted(run.items().items()):
        for v in sorted(it["vragen"], key=lambda x: x["number"]):
            pts = Counter()
            for s in v["cv"]["scorepunten"]:
                pts[(crit.get(s["criterion_id"]) or {}).get("group_id") or s["criterion_id"].rsplit("-", 1)[0]] += s["points"]
            group = sorted(pts.items(), key=lambda x: (-x[1], x[0]))[0][0]
            out.append({"origin": origin, "run": R.name, "opgave": it, "v": v, "group": group,
                        "intent": intent_of(bp.get(v["vraag_id"], {}))})
    return out


def cmd_build(R: Path, other: Path, seed: int) -> None:
    run = ToetsRun(R)
    crit = run.crit
    items = vragen_of(R, "nieuw", crit) + vragen_of(other, "oud", crit)
    rng = random.Random(seed)
    opg = {}
    for it in items:
        opg.setdefault((it["run"], it["opgave"]["opgave_id"]), it["opgave"])
    keys = list(opg)
    rng.shuffle(keys)
    letter = {k: chr(ord("A") + i) for i, k in enumerate(keys)}
    goal = {g: (run.groups.get(g) or {}).get("goal", {}).get("text_student", "") for g in {i["group"] for i in items}}
    L = ["# Blinde vergelijking — vragen per leerdoel", "",
         "Beoordeel elke vraag als **goed**, **aanpassen** of **weg** (eventueel met een opmerking). De vragen komen uit "
         "twee toetsen en zijn per leerdoel geschud; de herkomst staat er niet bij. De context van elke vraag staat achterin "
         "onder de letter. Verwijzingen als \"je antwoord op vraag 9\" gaan over de nummering in de oorspronkelijke toets.", ""]
    n, key = 0, []
    for g in sorted({i["group"] for i in items}):
        its = [i for i in items if i["group"] == g]
        rng.shuffle(its)
        L += [f"## {g} — {goal.get(g, '')}", ""]
        for it in its:
            n += 1
            v = it["v"]
            k = (it["run"], it["opgave"]["opgave_id"])
            key.append({"nr": n, "origin": it["origin"], "run": it["run"], "vraag_id": v["vraag_id"], "group": g,
                        "misconcept": it["intent"]["misconcept"], "mechanism": it["intent"]["mechanism"]})
            lead, task = lead_task(v)
            L += [f"### {n}. ({v['points']}p) — context {letter[k]}", ""]
            if lead.strip():
                L += [lead, ""]
            L += [f"**{task}**", "", "*Correctievoorschrift*", ""]
            L += [f"- {s['text']} ({s['points']}p)" for s in v["cv"]["scorepunten"]]
            L += ["", "Oordeel: goed / aanpassen / weg — opmerking:", ""]
    L += ["---", "", "# Contexten", ""]
    for k in sorted(keys, key=lambda k: letter[k]):
        d = opg[k]
        L += [f"## Context {letter[k]}: {d['title']}", "", d["intro"], ""]
        for s in d.get("sources") or []:
            L += [f"**Informatiebron {s.get('n')}: {s.get('title', '')}**", ""]
            if s.get("table"):
                L += md_table(s["table"]) + [""]
            if s.get("text"):
                L += [s["text"], ""]
        if d.get("figures"):
            L += [f"*(Deze context heeft {len(d['figures'])} figuur/figuren; zie de leerlingversie.)*", ""]
    (R / "output").mkdir(exist_ok=True)
    (R / "output" / "blind-vergelijking.md").write_text("\n".join(L), encoding="utf-8")
    save_json(R / "blind-sleutel.json", {"note": "Sleutel van de blinde vergelijking; niet aan de docent tonen voor het oordeel.",
                                         "seed": seed, "against": other.name,
                                         "contexts": {letter[k]: list(k) for k in keys}, "items": key})
    c = Counter(i["origin"] for i in key)
    print(f"[blind_compare build] {n} vragen ({c['nieuw']} nieuw, {c['oud']} oud), {len(goal)} leerdoelen, {len(keys)} contexten"
          f" -> {R / 'output' / 'blind-vergelijking.md'}")


def cmd_tally(R: Path, oordeel_path: str) -> None:
    key = {i["nr"]: i for i in load_json(R / "blind-sleutel.json")["items"]}
    given = {x["nr"]: x for x in load_json(oordeel_path)["items"]}
    missing = sorted(set(key) - set(given))
    extra = sorted(set(given) - set(key))
    bad = [n for n, x in given.items() if x.get("oordeel") not in ("goed", "aanpassen", "weg")]
    if missing or extra or bad:
        sys.exit(f"[blind_compare tally] numbers without a verdict {missing}, unknown numbers {extra}, invalid verdicts {bad}")
    rows = [{**key[n], "oordeel": given[n]["oordeel"], "opmerking": given[n].get("opmerking") or ""} for n in sorted(key)]
    save_json(R / "blind-oordeel.json", {"note": "Oordeel van de docent, gekoppeld aan de sleutel.", "items": rows})
    t = defaultdict(Counter)
    for r in rows:
        t[r["origin"]][r["oordeel"]] += 1
    L = ["# Blinde vergelijking — telling", "", "| herkomst | goed | aanpassen | weg | totaal |", "|---|---|---|---|---|"]
    for o in ("nieuw", "oud"):
        c = t[o]
        L.append(f"| {o} | {c['goed']} | {c['aanpassen']} | {c['weg']} | {sum(c.values())} |")
    good = [r for r in rows if r["origin"] == "nieuw" and r["oordeel"] == "goed"]
    L += ["", "## Mechanismen van de goede nieuwe vragen", ""]
    L += [f"- {m}: {n}×" for m, n in Counter(r["mechanism"] for r in good if r["mechanism"]).most_common()] or ["- (geen)"]
    L += ["", "## Misconcepten van de goede nieuwe vragen", ""]
    L += [f"- {m}: {n}×" for m, n in Counter(r["misconcept"] for r in good if r["misconcept"]).most_common()] or ["- (geen)"]
    L += ["", "## Aanpassen of weg", ""]
    L += [f"- {r['nr']} ({r['origin']}, {r['vraag_id']}): {r['oordeel']}" + (f" — {r['opmerking']}" if r["opmerking"] else "")
          for r in rows if r["oordeel"] != "goed"] or ["- (geen)"]
    (R / "output" / "blind-telling.md").write_text("\n".join(L), encoding="utf-8")
    print("[blind_compare tally] " + "; ".join(f"{o}: " + ", ".join(f"{k} {t[o][k]}" for k in ("goed", "aanpassen", "weg"))
                                              for o in ("nieuw", "oud")) + f" -> {R / 'output' / 'blind-telling.md'}")


def main(argv: list[str]) -> None:
    if len(argv) < 3:
        print(__doc__)
        sys.exit(2)
    cmd, R = argv[1], Path(argv[2])
    if cmd == "build" and opt(argv, "--against"):
        cmd_build(R, Path(opt(argv, "--against")), int(opt(argv, "--seed") or 20261127))
    elif cmd == "tally" and len(argv) >= 4:
        cmd_tally(R, argv[3])
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
