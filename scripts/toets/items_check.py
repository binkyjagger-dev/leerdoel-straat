#!/usr/bin/env python3
"""T3 — checks IT1–IT7 on one opgave written by the toets-writer (specs/34 §3).

Usage: items_check.py <run_dir> --opgave <id> [--file <items.json>] [--subjects <dir>]
(--file: check a variant, e.g. 33_varianten/O1.B.json; reports go to 33_checks/<file stem>.json, specs/38 §5.5)

IT1 schema toets_items; vraag ids, numbers and points = blueprint; scorepunten (seq, points, criterion) = blueprint
IT2 cv: maximumscore = points; scorepunt points sum to it; every scorepunt has text
IT3 every number in intro, stems, sources, tables and the uitwerkbijlage is a `data` value; every number in a model
    answer is a `data` value or a calc `shown` value (Dutch notation; "21%" matches 0.21 or 21; reference numbers
    such as "informatiebron 2" and "vraag 3" are skipped; 0, 1, 100 and years 1900–2100 written as a plain
    four-digit number are always allowed — bouwvraag 11)
IT4 noise (specs/34 IT4, 2026-11-14): noise_data lives on a source, on the opgave (intro data) or on a vraag (stem
    data); any noise_data needs a vraag with noise = ja; a vraag with noise = ja has a noise item from its own
    noise_data, the opgave's noise_data or a source it uses, not used by its own calcs; a vraag with noise = nee has
    no own noise_data; uses_data / noise_data keys exist in data; every uses_data key is used by a calc or named
    in a model answer
IT5 builds_on_vragen = blueprint; with builds_on = ja the cv has a follow_through sentence and a calc uses a calc
    name of an earlier vraag — or, for a vraag without calc, the stem names "vraag n" for an n in builds_on_vragen
IT6 conventions: "€ " with a space; btw value = the order's / conventions.md default (warning: a context may need
    another rate); a stem names "informatiebron n" for every source whose data its calcs use; a schema vraag
    mentions the uitwerkbijlage
IT7 the task's asking verb fits the pattern's stem_forms (warning, like MB2)
IT13 (specs/38 §5.3, only with R/30_kennis.json) a vraag whose blueprint intent names a misconcept has a trap with that
    card_id, a cv rule at cv_rule_index in CvTE form ("Als …, het … scorepunt niet toekennen."), and a calculation or a
    wrong conclusion; the word "misconcept" appears nowhere in rules, model answer or vraag text
specs/36 §6 (house_checks.py; CE limits from the reference profile's house_rules, info without them):
IT8 form: `task` present, starts with an asking verb or is a question, ≤ CE words_task p90; n_tasks = planned and
    ≤ the pattern's max_tasks
IT9 cue scan (warning, to the verifier V11): route/direction phrases of cue_phrases.json where the plan says
    zelf vinden/open; D4 phrases allowlisted
IT10 term giveaway: a criterion concept in the intro or lead, or in the task but not as the asking verb's object, that
    the scorepunt text or model answer also holds — error at onthouden/begrijpen, warning higher
IT11 lead: words ≤ CE words_lead p90 × reading_budget_pct; new numbers ≤ CE numbers_lead p90
RB  reading budget: opgave words ≤ points × CE words_per_point × reading_budget_pct × 1,1; the toets total likewise
A vraag has `lead` + `task` (specs/36 §5.1); a legacy `stem` is read as task. Reused opgaven skip IT8–IT11 and RB.
Writes 33_checks/<opgave>.json.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import house_checks
from kcommon import cv_rule_ok, intent_of, kennis_scope
from nlnum import REF_RE, close, names_in, scan_numbers, shown_value
from tcommon import Report, kinds_of, lead_task, load_json, pattern_codes, validate_schema, vraag_text
from toetsrun import ToetsRun, opt, subjects_opt

EXEMPT = {0.0, 1.0, 100.0}  # bouwvraag 11 (decided 2026-11-14): plus years 1900–2100, see is_year
YEAR_RE = re.compile(r"^(19\d\d|20\d\d|2100)$")


def is_year(lit: str, pct: bool) -> bool:
    return not pct and bool(YEAR_RE.match(lit))


def texts_of(obj) -> list[str]:
    if isinstance(obj, str):
        return [obj]
    if isinstance(obj, (int, float)) and not isinstance(obj, bool):
        return [str(obj).replace(".", ",")]
    if isinstance(obj, list):
        return [t for x in obj for t in texts_of(x)]
    if isinstance(obj, dict):
        return [t for x in obj.values() for t in texts_of(x)]
    return []


def matches(lit_val: float, pct: bool, pool: list[float], lit: str = "") -> bool:
    if lit_val in EXEMPT or is_year(lit, pct):
        return True
    return any(close(lit_val, d) or (pct and close(lit_val / 100, d)) for d in pool)


def referenced_sources(stem: str) -> set[int]:
    out = set()
    for m in REF_RE.finditer(stem):
        if m.group(0).lower().startswith(("informatiebron", "bron")):
            out |= {int(x) for x in re.findall(r"\d+", m.group(0))}
    return out


def save_measured(R: Path, oid: str, measured: dict) -> None:
    """33_checks/<opgave>.house.json: words, tasks, cues and giveaways measured by IT8–IT11/RB (verantwoording)."""
    import json
    p = R / "33_checks" / f"{oid}.house.json"
    p.write_text(json.dumps(measured, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def main(argv: list[str]) -> None:
    if len(argv) < 2 or not opt(argv, "--opgave"):
        print(__doc__)
        sys.exit(2)
    R, oid = Path(argv[1]), opt(argv, "--opgave")
    rep = Report(f"items_check {oid}")
    run = ToetsRun(R, subjects_opt(argv))
    path, out_tag = run.items_file(oid, argv)
    out_json = str(R / "33_checks" / f"{out_tag}.json")
    (R / "33_checks").mkdir(exist_ok=True)
    it = load_json(path)
    errs = validate_schema(it, "toets_items.schema.json")
    for e in errs[:10]:
        rep.fail("IT1", e)
    if errs:
        rep.print_and_exit(out_json)
    bp = run.blueprint()
    og = next((o for o in bp["opgaven"] if o["opgave_id"] == oid), None)
    if not og or it["opgave_id"] != oid:
        rep.fail("IT1", f"opgave {oid} not in the blueprint or the file holds {it['opgave_id']}")
        rep.print_and_exit(out_json)
    bv = {v["vraag_id"]: v for v in og["vragen"]}
    iv = {v["vraag_id"]: v for v in it["vragen"]}
    # IT1
    if set(bv) != set(iv):
        rep.fail("IT1", f"vragen {sorted(iv)} != blueprint {sorted(bv)}")
    for vid in sorted(set(bv) & set(iv)):
        b, v = bv[vid], iv[vid]
        if (v["number"], v["points"]) != (b["number"], b["points"]):
            rep.fail("IT1", f"{vid}: number/points {v['number']}/{v['points']} != blueprint {b['number']}/{b['points']}")
        a = [(s["seq"], s["points"], s["criterion_id"]) for s in v["cv"]["scorepunten"]]
        e = [(s["seq"], s["points"], s["criterion_id"]) for s in b["scorepunten"]]
        if a != e:
            rep.fail("IT1", f"{vid}: scorepunten {a} != blueprint {e}")
    # IT2
    for vid, v in iv.items():
        cv = v["cv"]
        if cv["maximumscore"] != v["points"]:
            rep.fail("IT2", f"{vid}: maximumscore {cv['maximumscore']} != points {v['points']}")
        if sum(s["points"] for s in cv["scorepunten"]) != cv["maximumscore"]:
            rep.fail("IT2", f"{vid}: scorepunten sum to {sum(s['points'] for s in cv['scorepunten'])}, maximumscore {cv['maximumscore']}")
        for s in cv["scorepunten"]:
            if not s["text"].strip():
                rep.fail("IT2", f"{vid} s{s['seq']}: scorepunt without text")
    # IT3
    data = it["data"]
    pool = list(data.values())
    shown = []
    for v in it["vragen"]:
        for c in v["cv"]["calc"]:
            try:
                shown.append(shown_value(c["shown"])[0])
            except ValueError:
                pass
    student_parts = [("intro", it["intro"])]
    for v in it["vragen"]:
        lead, task = lead_task(v)
        student_parts += [(f"{v['vraag_id']} lead", lead), (f"{v['vraag_id']} task", task)]
    for s in it["sources"]:
        student_parts += [(f"informatiebron {s['n']}", t) for t in texts_of([s.get("title"), s.get("text"), s.get("table")])]
    for v in it["vragen"]:
        if v.get("uitwerkbijlage"):
            student_parts += [(f"{v['vraag_id']} uitwerkbijlage", t) for t in texts_of(v["uitwerkbijlage"])]
    for where, text in student_parts:
        for lit, val, pct in scan_numbers(text):
            if not matches(val, pct, pool, lit):
                rep.fail("IT3", f"{where}: number '{lit}' is not in data (name every given number in data)")
    for v in it["vragen"]:
        for lit, val, pct in scan_numbers(v["cv"]["model_answer"]):
            if not matches(val, pct, pool + shown, lit):
                rep.fail("IT3", f"{v['vraag_id']} model answer: number '{lit}' is neither data nor a calc's shown value")
    # IT4
    calc_names = set()
    for v in it["vragen"]:
        for c in v["cv"]["calc"]:
            calc_names |= names_in(c["expr"])
    noisy = any(b["knobs"].get("noise") == "ja" for b in bv.values())
    opg_noise = it.get("noise_data", [])
    noise = ([k for s in it["sources"] for k in s.get("noise_data", [])] + opg_noise
             + [k for v in it["vragen"] for k in v.get("noise_data", [])])
    if noise and not noisy:
        rep.fail("IT4", f"noise_data {noise} but no vraag of {oid} has noise = ja")
    for k in opg_noise:
        if k not in data:
            rep.fail("IT4", f"opgave noise_data: '{k}' is not a data key")
        elif k in calc_names:
            rep.warn("IT4", f"opgave noise_data '{k}' is used by a calc")
    for vid, v in iv.items():
        b = bv.get(vid)
        own = v.get("noise_data", [])
        mine = set().union(*(names_in(c["expr"]) for c in v["cv"]["calc"])) if v["cv"]["calc"] else set()
        for k in own:
            if k not in data:
                rep.fail("IT4", f"{vid}: noise_data '{k}' is not a data key")
            elif k in mine:
                rep.fail("IT4", f"{vid}: noise_data '{k}' is used by its own calc")
        if not b:
            continue
        if b["knobs"].get("noise") != "ja":
            if own:
                rep.fail("IT4", f"{vid}: noise = nee but the vraag has noise_data {own}")
            continue
        used_src = referenced_sources(vraag_text(v)) | {s["n"] for s in it["sources"] if mine & set(s.get("uses_data", []))}
        pool_n = own + opg_noise + [k for s in it["sources"] if s["n"] in used_src for k in s.get("noise_data", [])]
        if not [k for k in pool_n if k in data and k not in mine]:
            rep.fail("IT4", f"{vid}: noise = ja but no noise item in its own noise_data, the opgave's noise_data or a "
                            f"source it uses (that its calcs do not use)")
    answers = " ".join(v["cv"]["model_answer"] for v in it["vragen"])
    for s in it["sources"]:
        for k in s.get("uses_data", []) + s.get("noise_data", []):
            if k not in data:
                rep.fail("IT4", f"informatiebron {s['n']}: '{k}' is not a data key")
        for k in s.get("uses_data", []):
            if k in data and k not in calc_names and not any(close(val, data[k]) for _, val, _ in scan_numbers(answers)):
                rep.fail("IT4", f"informatiebron {s['n']}: uses_data '{k}' is used by no calc and not named in a model answer")
        for k in s.get("noise_data", []):
            if k in calc_names:
                rep.warn("IT4", f"informatiebron {s['n']}: noise_data '{k}' is used by a calc")
    # IT5
    defined_in = {}
    for v in sorted(it["vragen"], key=lambda x: x["number"]):
        for c in v["cv"]["calc"]:
            defined_in[c["name"]] = v["number"]
    for vid, v in iv.items():
        b = bv.get(vid)
        if not b:
            continue
        if sorted(v["builds_on_vragen"]) != sorted(b["builds_on_vragen"]):
            rep.fail("IT5", f"{vid}: builds_on_vragen {v['builds_on_vragen']} != blueprint {b['builds_on_vragen']}")
        if b["knobs"].get("builds_on") == "ja":
            if v["cv"]["calc"]:
                used = set().union(*(names_in(c["expr"]) for c in v["cv"]["calc"]))
                if not any(defined_in.get(n, v["number"]) < v["number"] for n in used):
                    rep.fail("IT5", f"{vid}: builds_on = ja but no calc uses a result of an earlier vraag")
            else:  # a vraag without calc builds on via "vraag n" in the stem (bouwvraag 17)
                named = {int(n) for m in re.finditer(r"\b(?:vraag|vragen)\s+\d+(?:\s*(?:,|en)\s*\d+)*", vraag_text(v), re.I)
                         for n in re.findall(r"\d+", m.group(0))}
                if not named & set(b["builds_on_vragen"]):
                    rep.fail("IT5", f"{vid}: builds_on = ja, no calc, and the stem names none of vraag "
                                    f"{', '.join(map(str, b['builds_on_vragen']))}")
            if not (v["cv"].get("follow_through") or "").strip():
                rep.fail("IT5", f"{vid}: builds_on = ja but the cv has no follow_through sentence")
    # IT6
    btw = run.btw_default()
    for k, val in data.items():
        if "btw" in k.lower() and btw is not None and not close(val, btw):
            rep.warn("IT6", f"data '{k}' = {val} but the btw default is {btw} (fine when the context needs another rate)")
    for where, text in student_parts + [(f"{v['vraag_id']} model answer", v["cv"]["model_answer"]) for v in it["vragen"]]:
        if re.search(r"€\d", text):
            rep.fail("IT6", f"{where}: write '€ 12,50' (euro sign, space, amount)")
        if re.search(r"(?<![\d.,])\d+\.\d{1,2}(?![\d.,])", text):
            rep.warn("IT6", f"{where}: a decimal point? Dutch notation uses a comma ('12,50')")
    for vid, v in iv.items():
        used = set().union(*(names_in(c["expr"]) for c in v["cv"]["calc"])) if v["cv"]["calc"] else set()
        need = {s["n"] for s in it["sources"] if used & set(s.get("uses_data", []))}
        missing = need - referenced_sources(vraag_text(v))
        if missing:
            rep.fail("IT6", f"{vid}: the stem does not name informatiebron {', '.join(map(str, sorted(missing)))} whose data it uses")
        b = bv.get(vid)
        if b and "schema" in kinds_of(b["pattern"], run.pidx) and "uitwerkbijlage" not in vraag_text(v).lower():
            rep.fail("IT6", f"{vid}: schema vraag without the uitwerkbijlage sentence")
    # IT7
    for vid, v in iv.items():
        b = bv.get(vid)
        if not b:
            continue
        verbs = {f.split()[0].strip("….").lower() for c in pattern_codes(b["pattern"]) if c in run.pidx
                 for f in run.pidx[c]["stem_forms"] if f.split() and f.split()[0][0].isupper()}
        if verbs and not any(re.search(rf"\b{re.escape(x)}\b", lead_task(v)[1].lower()) for x in verbs):
            rep.warn("IT7", f"{vid}: task has none of the asking verbs of {b['pattern']} ({', '.join(sorted(verbs))})")
    # IT13 trap and cv rule (specs/38 §5.3; only in a run with R/30_kennis.json)
    if kennis_scope(R) is not None:
        for vid, v in iv.items():
            b = bv.get(vid)
            if not b:
                continue
            it_ = intent_of(b)
            trap = v.get("trap")
            if it_["misconcept"]:
                if not trap:
                    rep.fail("IT13", f"{vid}: the blueprint plans misconcept {it_['misconcept']} but the vraag has no trap")
                    continue
                if trap["card_id"] != it_["misconcept"]:
                    rep.fail("IT13", f"{vid}: trap.card_id {trap['card_id']} != planned misconcept {it_['misconcept']}")
                rules = v["cv"]["rules"]
                i = trap["cv_rule_index"]
                if i >= len(rules):
                    rep.fail("IT13", f"{vid}: cv_rule_index {i}, but the cv has {len(rules)} rules")
                elif not cv_rule_ok(rules[i]):
                    rep.fail("IT13", f"{vid}: rule {i} is not in CvTE form ('Als …, het … scorepunt niet toekennen.'): {rules[i][:80]}")
                if not trap["calc"] and not trap.get("wrong_conclusion"):
                    rep.fail("IT13", f"{vid}: the trap has neither a calculation nor a wrong conclusion")
                if trap.get("defused_by_teacher"):
                    rep.info("IT13", f"{vid}: the teacher knowingly defused the trap (pause V); shown in the verantwoording")
            elif trap:
                rep.warn("IT13", f"{vid}: a trap, but the blueprint plans no misconcept")
            for t in [*v["cv"]["rules"], v["cv"]["model_answer"], *lead_task(v)]:
                if re.search(r"misconcept", t, re.I):
                    rep.fail("IT13", f"{vid}: the word 'misconcept' in a cv rule, model answer or vraag text")
                    break
    # IT8–IT11, RB (specs/36 §6)
    gp = run.subjects / run.subject / "glossary.json"
    all_items = {**run.items(), oid: it}  # a variant (--file) replaces its opgave in the toets-level budget
    measured = house_checks.check_opgave(rep, run, it, og, bv, load_json(gp) if gp.exists() else None, all_items)
    save_measured(R, out_tag, measured)
    rep.info("IT1", f"{oid}: {len(it['vragen'])} vragen, {len(data)} data values, {len(it['sources'])} sources checked")
    rep.print_and_exit(out_json)


if __name__ == "__main__":
    main(sys.argv)
