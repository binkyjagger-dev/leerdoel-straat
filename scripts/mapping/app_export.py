#!/usr/bin/env python3
"""App upload export (specs/15 §6): one CSV per subject from a /generate run and its /koppel runs.

Usage:
  app_export.py prepare <subject> --criteria <generate_run_dir> --koppel <koppel_run_dir> [...] <R>
      writes R/run.json and R/worklist/<method>-H<n>.json (one per chapter with linked sub-questions)
  app_export.py check <R>      AU1–AU5 on R/explanations/*.json; writes R/check_report.json
  app_export.py export <R>     writes R/output/upload_<subject>_<level>.csv and twijfels_antwoordmodel.md
"""
from __future__ import annotations

import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import ROOT, exam_for, load_json, save_json  # noqa: E402

BLOOM_NUM = {"onthouden": 1, "begrijpen": 2, "toepassen": 3, "analyseren": 4, "evalueren": 5, "creëren": 6}
COLUMNS = [
    "year", "course", "level", "exam_target_id", "exam_target_description", "is_part_of_central_exam",
    "learning_objective_id", "learning_objective_description", "success_criteria_id", "success_criteria_description",
    "bloom_level", "textbook_name", "textbook_version", "textbook_chapter", "textbook_paragraph", "exercise_id",
    "exercise_description", "textbook_exercise_number", "textbook_exercise_sub_number",
    "textbook_exercise_model_answer", "textbook_exercise_explanation",
]
EXPLAINS = ("leert", "herhaalt")
FRAG_SEP = "[…]"
NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")


def rel(p: Path) -> str:
    return p.resolve().relative_to(ROOT).as_posix()


def short_name(method_id: str) -> str:
    s = re.sub(r"-\d{4}$", "", method_id)
    return re.sub(r"^[a-z]+-[a-z]+-(vwo|havo)-", "", s)


def method_data(krun: Path):
    mu = load_json(krun / "11_method_units.json")
    units = mu["units"]
    by_id = {u["unit_id"]: u for u in units}
    order = {u["unit_id"]: i for i, u in enumerate(units)}
    return mu["method"], by_id, order


def ancestor(by_id, uid, kind):
    cur = by_id.get(uid)
    while cur is not None and cur["kind"] != kind:
        cur = by_id.get(cur.get("parent_id"))
    return cur


def chapter_of(by_id, uid) -> str:
    h = ancestor(by_id, uid, "hoofdstuk")
    return h["code"] if h else ""


def split_code(by_id, uid):
    u = by_id[uid]
    parent = by_id.get(u.get("parent_id"))
    num = parent["code"] if parent and parent["kind"] == "opgave" else u["code"]
    sub = u["code"][len(num):].lstrip(".") if u["code"].startswith(num) else ""
    return num, sub


def dehyphen(s: str) -> str:
    return re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)


def wsnorm(s: str) -> str:
    s = s.replace("­", "").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", s).strip().lower()


def words(s: str) -> list[str]:
    return re.findall(r"[a-zà-ÿ]+", s.lower())


# ---------------------------------------------------------------------------

def cmd_prepare(argv):
    subject = argv[0]
    crit_run = Path(argv[argv.index("--criteria") + 1])
    i = argv.index("--koppel") + 1
    kruns = []
    while i < len(argv) - 1 and not argv[i].startswith("--"):
        kruns.append(Path(argv[i]))
        i += 1
    R = Path(argv[-1])
    (R / "worklist").mkdir(parents=True, exist_ok=True)
    (R / "explanations").mkdir(exist_ok=True)
    crit = {c["criterion_id"]: c for g in load_json(crit_run / "04_groups_student.json")["groups"] for c in g["criteria"]}
    methods = []
    for k in kruns:
        meth, by_id, order = method_data(k)
        methods.append({"koppel_run": rel(k), "method_id": meth["method_id"], "short": short_name(meth["method_id"])})
        links = load_json(k / "18_ex_mappings.json")["links"]
        per = defaultdict(lambda: defaultdict(list))
        for l in links:
            per[chapter_of(by_id, l["unit_id"])][l["unit_id"]].append(l["criterion_id"])
        for ch, dvs in sorted(per.items(), key=lambda x: int(x[0])):
            items = []
            for uid in sorted(dvs, key=lambda x: order[x]):
                u = by_id[uid]
                items.append({
                    "unit_id": uid, "code": u["code"], "paragraph_id": ancestor(by_id, uid, "paragraaf")["unit_id"],
                    "text_file": rel(k / u["text_ref"]), "answer_file": rel(k / u["answer_ref"]),
                    "criteria": [{"criterion_id": c, "text_student": crit[c]["text_student"]} for c in sorted(set(dvs[uid]))],
                })
            name = f"{short_name(meth['method_id'])}-H{ch}"
            save_json(R / "worklist" / f"{name}.json", {
                "batch": name, "method_id": meth["method_id"], "method_title": meth["title"], "chapter": ch,
                "output": rel(R / "explanations" / f"{name}.json"), "items": items})
            print(f"worklist/{name}.json: {len(items)} sub-questions")
    save_json(R / "run.json", {"run_id": R.name, "subject": subject, "criteria_run": rel(crit_run), "methods": methods,
                               "status": "prepared"})


def opgave_text_files(it) -> list[str]:
    """The sub-question's own text file first, then those of its sibling sub-questions (same opgave):
    a lead sentence the ask needs can sit in a sibling's file (specs/15 §6 AU2)."""
    own = Path(it["text_file"])
    parent = re.sub(r"([a-z]|\.\d+|-dv)$", "", it["unit_id"])
    pat = re.compile(re.escape(parent) + r"([a-z]|\.\d+|-dv)?\.txt$")
    sib = sorted(p for p in (ROOT / own.parent).glob(parent + "*.txt") if pat.fullmatch(p.name))
    return [it["text_file"]] + [rel(p) for p in sib if rel(p) != it["text_file"]]


def load_explanations(R: Path):
    out = {}
    for f in sorted((R / "explanations").glob("*.json")):
        d = load_json(f)
        for it in d["items"]:
            out[(d["method_id"], it["unit_id"])] = it
    return out


def cmd_check(argv):
    R = Path(argv[0])
    run = load_json(R / "run.json")
    expl = load_explanations(R)
    issues = []
    n = 0
    for wf in sorted((R / "worklist").glob("*.json")):
        w = load_json(wf)
        for it in w["items"]:
            n += 1
            key = (w["method_id"], it["unit_id"])
            e = expl.get(key)
            tag = f"{w['batch']} {it['unit_id']}"
            if not e:
                issues.append(("AU1", tag, "geen entry"))
                continue
            ans = (ROOT / it["answer_file"]).read_text(encoding="utf-8")
            texts = [(ROOT / p).read_text(encoding="utf-8") for p in opgave_text_files(it)]
            hay = [wsnorm(t) for t in texts] + [wsnorm(dehyphen(t)) for t in texts]
            for frag in [f for f in (e.get("question") or "").split(FRAG_SEP) if f.strip()] or [""]:
                fn = wsnorm(frag)
                if not fn or not any(fn in h for h in hay):
                    issues.append(("AU2", tag, f"vraag niet letterlijk: {frag[:80]!r}"))
            ma = e.get("model_answer") or ""
            if not ma.strip():
                issues.append(("AU3", tag, "model_answer leeg"))
            else:
                src_nums = set(NUM_RE.findall(dehyphen(ans))) | set(NUM_RE.findall(ans))
                extra = [x for x in NUM_RE.findall(ma) if x not in src_nums]
                if extra:
                    issues.append(("AU3", tag, f"getallen niet in antwoordbestand: {extra[:5]}"))
                sw = set(words(dehyphen(ans))) | set(words(ans))
                mw = words(ma)
                if mw:
                    share = sum(w_ in sw for w_ in mw) / len(mw)
                    if share < 0.9:
                        issues.append(("AU3", tag, f"{share:.0%} van de woorden uit het antwoordbestand"))
            nw = len((e.get("explanation") or "").split())
            if not 8 <= nw <= 60:
                issues.append(("AU4", tag, f"onderbouwing {nw} woorden"))
    crit_run = ROOT / run["criteria_run"]
    all_c = [c["criterion_id"] for g in load_json(crit_run / "04_groups_student.json")["groups"] for c in g["criteria"]]
    save_json(R / "check_report.json", {"sub_questions": n, "issues": [list(x) for x in issues]})
    for x in issues:
        print(" ".join(x))
    print(f"AU1–AU4: {n} deelvragen, {len(issues)} issues; AU5 wordt bij export gecontroleerd ({len(all_c)} criteria)")
    return 1 if issues else 0


def cmd_export(argv):
    R = Path(argv[0])
    run = load_json(R / "run.json")
    crit_run = ROOT / run["criteria_run"]
    src = load_json(crit_run / "01_source_units.json")
    su = {u["unit_id"]: u for u in src["units"]}
    year = re.search(r"20\d\d", src["source"]["source_id"]).group(0)
    course = run["subject"].capitalize()
    level = src["source"].get("level", "")
    groups = load_json(crit_run / "04_groups_student.json")["groups"]
    expl = load_explanations(R)

    rows_by_c = defaultdict(list)  # criterion_id -> [(sortkey, row-part)]
    doubts = []
    for vi, m in enumerate(run["methods"]):
        k = ROOT / m["koppel_run"]
        meth, by_id, order = method_data(k)
        vol = (meth.get("volume_order") if meth.get("volume_order") is not None else 99, vi)
        book = {"textbook_name": f"{meth['publisher']} {meth['title']}", "textbook_version": meth["edition"]}
        for l in load_json(k / "14_mappings.json")["links"]:
            if l.get("gradation") not in EXPLAINS:
                continue
            p = by_id[l["unit_id"]]
            rows_by_c[l["criterion_id"]].append(((vol, order[p["unit_id"]], 0), {
                **book, "textbook_chapter": chapter_of(by_id, p["unit_id"]), "textbook_paragraph": p["code"]}))
        for l in load_json(k / "18_ex_mappings.json")["links"]:
            uid = l["unit_id"]
            e = expl.get((meth["method_id"], uid))
            if e is None:
                raise SystemExit(f"geen uitleg voor {meth['method_id']} {uid}: draai eerst check")
            num, sub = split_code(by_id, uid)
            par = ancestor(by_id, uid, "paragraaf")
            q = " ".join(f.strip() for f in e["question"].split(FRAG_SEP) if f.strip())
            rows_by_c[l["criterion_id"]].append(((vol, order[par["unit_id"]], 1, order[uid]), {
                **book, "textbook_chapter": chapter_of(by_id, uid), "textbook_paragraph": par["code"],
                "exercise_id": f"{m['short']}-{uid}", "exercise_description": q,
                "textbook_exercise_number": num, "textbook_exercise_sub_number": sub,
                "textbook_exercise_model_answer": e["model_answer"].strip(),
                "textbook_exercise_explanation": e["explanation"].strip()}))
            if e.get("answer_key_doubt") and (meth["title"], uid) not in {(d[0], d[1]) for d in doubts}:
                doubts.append((meth["title"], uid, num + (sub and f"{sub}"), e["answer_key_doubt"]))

    out_rows, missing = [], []
    for g in groups:
        u = su[g["unit_id"]]
        for c in g["criteria"]:
            base = {
                "year": year, "course": course, "level": level, "exam_target_id": g["unit_id"],
                "exam_target_description": u["text"], "is_part_of_central_exam":
                    "ja" if "CE" in (exam_for(su, g["unit_id"]) or "") else "nee",
                "learning_objective_id": g["group_id"], "learning_objective_description": g["goal"]["text_student"],
                "success_criteria_id": c["criterion_id"], "success_criteria_description": c["text_student"],
                "bloom_level": BLOOM_NUM[c["bloom"]],
            }
            parts = [p for _, p in sorted(rows_by_c.get(c["criterion_id"], []), key=lambda x: x[0])] or [{}]
            if parts == [{}]:
                missing.append(c["criterion_id"])
            for p in parts:
                out_rows.append({col: {**base, **p}.get(col, "") for col in COLUMNS})

    all_c = {c["criterion_id"] for g in groups for c in g["criteria"]}
    au5 = all_c - {r["success_criteria_id"] for r in out_rows}
    if au5:
        raise SystemExit(f"AU5: criteria zonder rij: {sorted(au5)[:10]}")
    (R / "output").mkdir(exist_ok=True)
    out = R / "output" / f"upload_{run['subject']}_{level}.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, quoting=csv.QUOTE_ALL)
        w.writeheader()
        w.writerows(out_rows)
    lines = ["# Twijfels bij het antwoordmodel", "",
             "Gemeld door de agents die de uitwerkingen en onderbouwingen schreven. Controleer deze in het boek.", "",
             "| Methode | Deelvraag | Opgave | Twijfel |", "|---|---|---|---|"]
    lines += [f"| {t} | {u} | {n} | {d.replace('|', '/')} |" for t, u, n, d in doubts]
    (R / "output" / "twijfels_antwoordmodel.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    n_ex = sum(1 for r in out_rows if r["exercise_id"])
    n_par = sum(1 for r in out_rows if r["textbook_paragraph"] and not r["exercise_id"])
    print(f"{out}: {len(out_rows)} rijen ({n_par} uitleg-paragraaf, {n_ex} opgave, {len(missing)} zonder koppeling); "
          f"{len(all_c)} criteria, {len(groups)} leerdoelen; {len(doubts)} twijfels antwoordmodel")
    run["status"] = "done"
    save_json(R / "run.json", run)


if __name__ == "__main__":
    cmd, args = sys.argv[1], sys.argv[2:]
    sys.exit({"prepare": cmd_prepare, "check": cmd_check, "export": cmd_export}[cmd](args) or 0)
