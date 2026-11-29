#!/usr/bin/env python3
"""Exercise the toets-straat phase-1 scripts (build steps 1–3) on tests/fixtures/toets. Usage: python tests/run_toets_fixture.py

Step 1: patterns.py (validate the real seeds and the fixture layer, merged, add/retire against decisions).
Step 2: /examen E7 — label_merge.py (exam mode: a disagreement, an invalid quote, a NIEUW proposal, an R round),
        check_labels.py (LB4 caught, LB6 warning), bank_labels_add.py (replace rules), profile_build.py (seed, labels,
        conservation); label_merge.py --toets and check_labels.py --toets on a toets run layout.
Step 3: validate_toets.py order (valid, invalid, draft with ASK lines), form_build.py (HTML parses, embedded JSON
        loads, JS syntax via node when present, a headless-browser self-test when Chrome/Chromium is present).
Step 4: blueprint_check.py (a passing blueprint with --write; one that breaks BP3, BP5, BP7 and BP8),
        blueprint_apply.py (context change, accepted deviation, deviation not accepted, replan), blueprint_report.py.
Step 5: nlnum (Dutch numbers, rounding, safe evaluator), exam_examples.py, items_check.py / calc_check.py / figures.py /
        overlap_check.py on an opgave with a calc error, an untraceable number, a copied exam sentence and a figure
        coordinate outside the data (all caught) and on a clean opgave (all pass, figures rendered), student_build.py,
        solver_compare.py (one mismatch), label_merge.py --toets, realized.py, validate_toets.py items|verification.
Step 6: export_toets.py (docx re-read with python-docx, PDF via LibreOffice when present, verantwoording numbers
        equal to 34_realized.json and the order), toetsbank_add.py (append, duplicate refused, --replace, contexts,
        overzicht, --history), reuse_copy.py + blueprint_check BP4 for a reused opgave.
specs/36 (toets-straat v2): route on every vraag and the knob direction in labels and profile; labels from before
        specs/36 (route/direction 'onbekend'); /examen --fields (partial relabelling); tasks.py on the CE forms; the
        order's duration and reading budget (O7–O10, pause-1 summary) with house rules from a metrics file; the form
        (12 knob rows, duration, budget; headless Edge/Chrome self-test); BP11/BP12 and the storyline in bouwplan.md;
        step_v2: a two-opgave toets with a term giveaway, a route cue, a double task and an over-budget opgave (each
        caught), the run-3 vraag 2 and 13 shapes as warnings, IT11, a legacy stem, and the verantwoording's Huisregels.
Everything runs in a temp dir; the repo's subjects/ are only read.
"""
from __future__ import annotations
import html, json, re, shutil, subprocess, sys, tempfile
from html.parser import HTMLParser
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass
PY = sys.executable
FX = ROOT / "tests" / "fixtures" / "toets"
E1, E2 = "vwo-2030-tv1", "vwo-2031-tv1"


def run(label, *args, expect_fail=False, expect_code=None):
    print(f"== {label}")
    r = subprocess.run([PY, "-X", "utf8", *args], cwd=ROOT, text=True, capture_output=True, encoding="utf-8", errors="replace")
    print(r.stdout, end="")
    if expect_code is not None:
        ok = r.returncode == expect_code
    else:
        ok = (r.returncode != 0) == expect_fail
    if not ok:
        print(r.stderr, end="")
        print(f"!! {'FAILED' if r.returncode else 'UNEXPECTEDLY PASSED'} (exit {r.returncode}): {label}")
    run.last = r.stdout + r.stderr
    return ok


def check(label, cond):
    print(f"   {'ok ' if cond else 'NOK'} {label}")
    return bool(cond)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


class ScriptGrab(HTMLParser):
    def __init__(self):
        super().__init__(); self.cur = None; self.scripts = []
    def handle_starttag(self, tag, attrs):
        if tag == "script": self.cur = [dict(attrs), ""]
    def handle_data(self, data):
        if self.cur is not None: self.cur[1] += data
    def handle_endtag(self, tag):
        if tag == "script" and self.cur is not None: self.scripts.append(self.cur); self.cur = None


def browser():
    for b in ("google-chrome", "chromium", "chromium-browser", "chrome", "msedge"):
        p = shutil.which(b)
        if p: return p
    for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Google\Chrome\Application\chrome.exe"):
        if Path(p).exists(): return p
    return None


def main():
    tmp = Path(tempfile.mkdtemp())
    subj, bank, tb = tmp / "subjects", tmp / "bank", tmp / "toetsbank"
    shutil.copytree(FX / "subjects", subj)
    shutil.copytree(FX / "bank", bank)
    shutil.copytree(FX / "toetsbank", tb)
    shutil.copy(FX / "criteria.json", bank / "criteria.json")
    shutil.copy(FX / "source_units.json", bank / "source_units.json")
    base = tmp / "patterns_base.json"
    shutil.copy(ROOT / "data" / "toets" / "patterns_base.json", base)
    S = ["--subjects", str(subj)]
    t, ok = "scripts/toets", True

    # ---------------- step 1: catalogue ----------------
    ok &= run("patterns validate (repo seeds)", f"{t}/patterns.py", "validate")
    ok &= run("patterns validate (fixture layer)", f"{t}/patterns.py", "validate", "fixturevak", *S, "--base", str(base))
    ok &= run("patterns merged fixturevak", f"{t}/patterns.py", "merged", "fixturevak", *S, "--base", str(base), "--out", str(tmp / "merged.json"))
    m = load(tmp / "merged.json")
    ok &= check("merged = 14 base (incl. P17) + 1 subject pattern; P16 a central-exam pattern (bedrijfsecon-063)",
                len(m["patterns"]) == 15 and next(p for p in m["patterns"] if p["code"] == "P16")["in_central_exam"] is True
                and any(p["code"] == "P17" for p in m["patterns"]))
    before = (subj / "fixturevak/toets/patterns.json").read_bytes()
    ok &= run("patterns add against an OPEN decision (must fail)", f"{t}/patterns.py", "add", "fixturevak", "fixturevak-002",
              str(FX / "add/X02.json"), *S, "--base", str(base), expect_fail=True)
    ok &= run("patterns add an invalid record (creëren; must fail)", f"{t}/patterns.py", "add", "fixturevak", "fixturevak-001",
              str(FX / "add/X02_bad.json"), *S, "--base", str(base), expect_fail=True)
    ok &= check("failed adds left the layer untouched", (subj / "fixturevak/toets/patterns.json").read_bytes() == before)
    ok &= run("patterns add X02 against answered fixturevak-001", f"{t}/patterns.py", "add", "fixturevak", "fixturevak-001",
              str(FX / "add/X02.json"), *S, "--base", str(base))
    x02 = next(p for p in load(subj / "fixturevak/toets/patterns.json")["patterns"] if p["code"] == "X02")
    ok &= check("X02 written with source=decision and the decision id", x02["source"] == "decision" and x02["decision"] == "fixturevak-001")
    p07 = dict(next(p for p in load(base)["patterns"] if p["code"] == "P07")); p07["layer"] = "fixturevak"
    (tmp / "p07.json").write_text(json.dumps(p07), encoding="utf-8")
    ok &= run("patterns add a base code to a subject layer (must fail)", f"{t}/patterns.py", "add", "fixturevak", "fixturevak-001",
              str(tmp / "p07.json"), *S, "--base", str(base), expect_fail=True)
    ok &= run("patterns retire X02", f"{t}/patterns.py", "retire", "X02", "fixturevak-001", *S, "--base", str(base))
    x02 = next(p for p in load(subj / "fixturevak/toets/patterns.json")["patterns"] if p["code"] == "X02")
    ok &= check("X02 retired, not deleted", x02["status"] == "retired" and x02["retired_by"] == "fixturevak-001")
    ok &= run("patterns validate after add/retire", f"{t}/patterns.py", "validate", "fixturevak", *S, "--base", str(base))
    sys.path.insert(0, str(ROOT / "scripts"))
    from common import validate_schema  # noqa: E402
    ok &= check("seed_profile.json (economie) validates against reference_profile",
                not validate_schema(load(ROOT / "subjects/economie/toets/seed_profile.json"), "reference_profile.schema.json"))
    ok &= check("knobs.json validates against knobs", not validate_schema(load(ROOT / "data/toets/knobs.json"), "knobs.schema.json"))

    # ---------------- step 2: E7 labels (exam mode) ----------------
    e, r = "scripts/exam", tmp / "label_run"
    shutil.copytree(FX / "exam_run", r)
    B = ["--bank", str(bank), *S]
    ok &= run("profile_build before labels (seed)", f"{e}/profile_build.py", "fixturevak", *B)
    prof = load(bank / "profiel/referentieprofiel.json")
    ok &= check("seed profile used, labelled voorlopig", prof["source"] == "seed-analysis-2030-05" and "voorlopig" in prof["label"])
    ok &= run("label_merge (A/B, one disagreement)", f"{e}/label_merge.py", str(r), *B)
    lab = {l["question_id"]: l for l in load(r / "26_labels.json")["labels"]}
    ok &= check("q1 pattern P08 vs P07 → disputed, value null", lab[f"{E1}-q1"]["pattern"] is None and lab[f"{E1}-q1"]["confidence"]["pattern"] == "disputed")
    ok &= check("two-valued knob (q1 route gegeven vs zelf vinden) → disputed, not medium (bouwvraag 1)",
                lab[f"{E1}-q1"]["route"] is None and lab[f"{E1}-q1"]["confidence"]["route"] == "disputed")
    ok &= check("combined pattern in a different order agrees (P08+X01 = X01+P08) → high",
                lab[f"{E2}-q1"]["pattern"] == "P08+X01" and lab[f"{E2}-q1"]["confidence"]["pattern"] == "high")
    ok &= check("q2 solo one step apart → medium, lower value", lab[f"{E1}-q2"]["solo"] == "multistructureel" and lab[f"{E1}-q2"]["confidence"]["solo"] == "medium")
    ok &= check("q3 builds_on ja on question 1; q1 builds_on null (first of opgave)",
                lab[f"{E1}-q3"]["builds_on_questions"] == [1] and lab[f"{E1}-q1"]["builds_on"] is None)
    ok &= check("combination and bloom computed from the bank links (q3: 2 leerdoelen, evalueren)",
                lab[f"{E1}-q3"]["combination"] == 2 and lab[f"{E1}-q3"]["bloom"] == "evalueren")
    ok &= check("points from units, not from labeller B (q1 of 2031: 2, B said 5)", lab[f"{E2}-q1"]["points"] == 2)
    ok &= check("schema null where the pattern does not apply (P01); route on every question and direction on an "
                "explanation pattern (specs/36 §3.2)", lab[f"{E1}-q2"]["schema"] is None and lab[f"{E1}-q2"]["route"] == "zelf vinden"
                and lab[f"{E1}-q2"]["direction"] == "open" and lab[f"{E1}-q4"]["direction"] is None)
    pp = load(r / "26_proposed_patterns.json")
    ok &= check("NIEUW proposal collected once, as an open catalogue question",
                len(pp["questions"]) == 1 and pp["questions"][0]["applies_to"] == ["catalogue"]
                and not validate_schema(pp, "intake_questions.schema.json"))
    ok &= run("check_labels (invalid quote of B → LB4 fails)", f"{e}/check_labels.py", str(r), *B, expect_fail=True)
    ok &= check("LB4 names labeller B and the field; LB6 warns on B's points",
                "FAIL  LB4  26_labels.B" in run.last and "evidence for solo" in run.last and "WARN  LB6" in run.last)
    shutil.copy(FX / f"exam_fix/26_labels.B/{E1}-o1.json", r / f"26_labels.B/{E1}-o1.json")
    ok &= run("check_labels after the relaunched labeller B", f"{e}/check_labels.py", str(r), *B)
    shutil.copy(r / "26_labels.json", r / "26_labels.round1.json")
    shutil.copytree(FX / "exam_repair/26_labels.R", r / "26_labels.R")
    ok &= run("label_merge with R", f"{e}/label_merge.py", str(r), *B)
    lab = {l["question_id"]: l for l in load(r / "26_labels.json")["labels"]}
    ok &= check("R decides q1: P08, zelf vinden, high, repaired_fields",
                lab[f"{E1}-q1"]["pattern"] == "P08" and lab[f"{E1}-q1"]["route"] == "zelf vinden"
                and lab[f"{E1}-q1"]["confidence"]["pattern"] == "high" and "pattern" in lab[f"{E1}-q1"]["repaired_fields"])
    ok &= run("check_labels with R", f"{e}/check_labels.py", str(r), *B)

    ok &= run("bank_labels_add", f"{e}/bank_labels_add.py", str(r), "--bank", str(bank))
    ok &= check("labels/<exam>.json for both exams", (bank / f"labels/{E1}.json").exists() and (bank / f"labels/{E2}.json").exists())
    before = (bank / f"labels/{E1}.json").read_bytes()
    ok &= run("bank_labels_add again without --replace (must fail)", f"{e}/bank_labels_add.py", str(r), "--bank", str(bank), expect_fail=True)
    ok &= check("failed add left the labels untouched", (bank / f"labels/{E1}.json").read_bytes() == before)
    ok &= run("bank_labels_add --replace", f"{e}/bank_labels_add.py", str(r), "--bank", str(bank), "--replace")
    ok &= check("replace kept a dated copy", len(list((bank / "labels").glob(f"{E1}.*.json"))) == 1)

    ok &= run("profile_build from labels", f"{e}/profile_build.py", "fixturevak", *B)
    prof = load(bank / "profiel/referentieprofiel.json")
    pool = prof["pooled"]
    ok &= check("label 'referentie: 2 examens (2030-I, 2031-I)', 14 points, dated copy ignored",
                prof["label"] == "referentie: 2 examens (2030-I, 2031-I)" and prof["points"] == 14 and prof["n_questions"] == 6)
    ok &= check("pattern shares by points; NIEUW (3 p) left out", abs(sum(v["share"] for v in pool["pattern"].values()) - 1) < 0.01
                and prof["excluded"]["pattern"] == {"nieuw": 3.0})
    ok &= check("combined pattern P08+X01 (2 p) split evenly: P08 3 + 1 = 4, X01 1 (bouwvraag 2)",
                pool["pattern"]["P08"]["points"] == 4 and pool["pattern"]["X01"]["points"] == 1
                and sum(prof["exams"][1]["knobs"]["pattern"].values()) + 3 == 5)
    ok &= check("route over all questions, NIEUW included (specs/36); direction over explanation/calculation, NIEUW left "
                "out of the kind-dependent knobs direction and schema (bouwvraag 6)",
                pool["route"] == {"gegeven": {"points": 5.0, "share": 0.357}, "zelf vinden": {"points": 9.0, "share": 0.643}}
                and "route" not in prof["excluded"]
                and pool["direction"] == {"open": {"points": 9.0, "share": 1.0}}
                and prof["excluded"]["direction"] == {"nieuw": 3.0, "not_applicable": 2.0}
                and prof["excluded"]["schema"] == {"nieuw": 3.0, "not_applicable": 9.0})
    ok &= check("builds_on over non-first questions only (7 p first of opgave)", prof["excluded"]["builds_on"] == {"not_applicable": 7.0})
    ok &= check("bloom per scorepunt from links; unlinked point excluded",
                pool["bloom"]["toepassen"]["points"] == 8 and prof["excluded"]["bloom"] == {"unlinked": 1.0})
    ok &= check("per-exam columns kept", [x["exam_id"] for x in prof["exams"]] == [E1, E2] and prof["exams"][0]["knobs"]["combination"] == {"1": 7, "2": 2})
    stats = load(bank / "profiel/patronen_stats.json")["patterns"]
    ok &= check("pattern stats with example candidates (P08: 2030 v1 goed); combined question once per pattern, full points for min/max",
                stats["P08"]["examples"][0]["question_number"] == 1 and stats["P08"]["examples"][0]["example_quality"] == "goed"
                and stats["P08"]["n_questions"] == 2 and stats["P08"]["points"] == {"sum": 4.0, "min": 2, "max": 3})
    md = (bank / "profiel/referentieprofiel.md").read_text(encoding="utf-8")
    ok &= check("referentieprofiel.md in Dutch with exam columns and left-out points",
                "| waarde | eindexamen (alle) | 2030-I | 2031-I |" in md and "Weggelaten: 3 p nieuw patroon." in md
                and "Weggelaten: 3 p nieuw patroon, 2 p niet van toepassing." in md and "## Richting" in md)
    ok &= check("noise labelled and in the profile (sources only counts numbered bronnen)",
                lab[f"{E1}-q1"]["noise"] == "nee" and "noise" in pool and set(pool["sources"]) <= {"in vraagtekst", "één bron", "meerdere bronnen"})
    old = tmp / "bank_old"; shutil.copytree(bank, old)
    lf = old / f"labels/{E1}.json"; lj = load(lf)
    lj["questions"][0]["sources"] = "één bron zonder ruis"
    for q in lj["questions"]:
        q.pop("noise", None)
    lf.write_text(json.dumps(lj, ensure_ascii=False), encoding="utf-8")
    ok &= run("profile_build with labels from before the sources/noise change (must fail)", f"{e}/profile_build.py", "fixturevak",
              "--bank", str(old), *S, expect_fail=True)
    ok &= check("PB3 says which exam, the old value and how to relabel",
                f"FAIL  PB3  labels/{E1}.json" in run.last and "'één bron zonder ruis'" in run.last and "--replace" in run.last)
    bad = tmp / "bank_bad"; shutil.copytree(bank, bad)
    lf = bad / f"labels/{E1}.json"; lj = load(lf); lj["questions"][0]["points"] = 4
    lf.write_text(json.dumps(lj, ensure_ascii=False), encoding="utf-8")
    shutil.rmtree(bad / "profiel")
    ok &= run("profile_build with a tampered points value (conservation; must fail)", f"{e}/profile_build.py", "fixturevak",
              "--bank", str(bad), *S, expect_fail=True)
    ok &= check("conservation failure wrote nothing", not (bad / "profiel").exists())
    ok &= run("profile_build for a subject without labels and seed (empty reference)", f"{e}/profile_build.py", "bedrijfseconomie",
              "--bank", str(tmp / "nobank"))
    ok &= check("empty reference says so", load(tmp / "nobank/profiel/referentieprofiel.json")["source"] == "none")

    # ---------------- specs/36 step 2: labels from before specs/36, partial relabelling (--fields) ----------------
    st = tmp / "bank_spec36"; shutil.copytree(bank, st)
    for lf in (st / "labels").glob("vwo-*-tv1.json"):
        lj = load(lf)
        for q in lj["questions"]:
            q.pop("direction", None)
        lf.write_text(json.dumps(lj, ensure_ascii=False), encoding="utf-8")
    ok &= run("profile_build with labels from before specs/36 (no direction): passes, knobs unknown", f"{e}/profile_build.py",
              "fixturevak", "--bank", str(st), *S)
    sp = load(st / "profiel/referentieprofiel.json")
    ok &= check("route and direction 'onbekend' (unknown_knobs), PB3 warning names --fields; other knobs kept (§11 B2)",
                {"route", "direction"} <= set(sp["unknown_knobs"]) and "route" not in sp["pooled"] and "solo" in sp["pooled"]
                and "WARN  PB3" in run.last and "--fields route,direction" in run.last
                and "Onbekend" in (st / "profiel/referentieprofiel.md").read_text(encoding="utf-8").split("## Richting")[1][:40])
    r2 = tmp / "label_run_fields"
    shutil.copytree(r, r2)
    for d in ("26_labels.A", "26_labels.B", "26_labels.R"):
        shutil.rmtree(r2 / d, ignore_errors=True)
    for letter in ("A", "B"):
        (r2 / f"26_labels.{letter}").mkdir()
        for f in (r / f"26_labels.{letter}").glob("*.json"):
            d = load(f)
            items = []
            for it in d["items"]:
                x = {"question_id": it["question_id"], "question_number": it["question_number"], "route": it["route"],
                     "direction": it["direction"], "evidence": {k: v for k, v in it["evidence"].items() if k in ("route", "direction")}}
                if x["question_id"] == f"{E1}-q1":
                    x["route"] = "zelf vinden"
                if x["question_id"] == f"{E2}-q1":
                    x["route"] = "zelf vinden"
                if letter == "B" and x["question_id"] == f"{E1}-q2":
                    x["direction"] = "gegeven"
                items.append(x)
            (r2 / f"26_labels.{letter}" / f.name).write_text(json.dumps(
                {"labeller": letter, "mode": "exam", "opgave_id": d["opgave_id"], "fields": ["route", "direction"],
                 "items": items}, ensure_ascii=False), encoding="utf-8")
    ok &= run("label_merge --fields route,direction", f"{e}/label_merge.py", str(r2), *B, "--fields", "route,direction")
    l2 = {l["question_id"]: l for l in load(r2 / "26_labels.json")["labels"]}
    bank_q = {q["question_id"]: q for q in load(bank / f"labels/{E1}.json")["questions"]}
    ok &= check("--fields: route updated (2031 q1 gegeven → zelf vinden); direction dispute only on 2030 q2",
                l2[f"{E2}-q1"]["route"] == "zelf vinden" and l2[f"{E1}-q2"]["direction"] is None
                and l2[f"{E1}-q2"]["confidence"]["direction"] == "disputed"
                and [f["field"] for f in load(r2 / "26_label_findings.json")["findings"]] == ["direction"])
    ok &= check("--fields: other fields keep the bank's value, confidence, evidence and repairs (q2 solo medium, q1 R pattern)",
                l2[f"{E1}-q2"]["solo"] == bank_q[f"{E1}-q2"]["solo"] and l2[f"{E1}-q2"]["confidence"]["solo"] == "medium"
                and l2[f"{E1}-q1"]["evidence"]["pattern"] == bank_q[f"{E1}-q1"]["evidence"]["pattern"]
                and "pattern" in l2[f"{E1}-q1"]["repaired_fields"] and l2[f"{E1}-q1"]["example_quality"] == "goed"
                and load(r2 / "26_proposed_patterns.json")["questions"] == [])
    ok &= run("check_labels on the partial labellers", f"{e}/check_labels.py", str(r2), *B)
    ok &= check("no LB4 'no evidence for pattern/solo' warnings on partial items", "no evidence for" not in run.last)
    ok &= run("bank_labels_add --replace (partial relabelling)", f"{e}/bank_labels_add.py", str(r2), "--bank", str(bank), "--replace")
    ok &= check("bank labels updated with the new route", next(q for q in load(bank / f"labels/{E2}.json")["questions"]
                                                            if q["question_id"] == f"{E2}-q1")["route"] == "zelf vinden")

    # tasks.py (specs/36 §5.2, §11 B4): counting tasks, the shared instrument of exam_metrics and items_check
    sys.path.insert(0, str(ROOT / "scripts" / "toets"))
    import tasks as T  # noqa: E402
    rules = T.load_rules()
    cases = {"Bereken de winst per week. Gebruik informatiebron 1.": 1,
             "Bereken de omzet en leg uit waarom de omzet stijgt.": 2,
             "Is Spaak een eenmanszaak of een vof? Motiveer je antwoord.": 1,
             "Bereken de verkoopprijs. Bereken hiervoor eerst de kostprijs.": 1,
             "Vind jij dat dit klopt? Licht je antwoord toe.": 1,
             "Leg uit welk beleid de bank voert. Noem de nieuwe rente.": 2,
             "Is er sprake van ruil? Leg je antwoord uit.": 1,
             "Bereken de rente. Ga ervan uit dat er niet wordt geconverteerd.": 1}
    got = {c: T.count_tasks(c, rules) for c in cases}
    ok &= check("count_tasks on the CE forms (helpers never a new task; 'en leg uit' adds one)", got == cases)
    ok &= check("task_form_ok: a statement is not a task", not T.task_form_ok("Kruim verlaagt de prijs.", rules)
                and T.task_form_ok("Welke prijs vraagt Kruim?", rules))
    firsts = set()
    for pf in [ROOT / "data/toets/patterns_base.json", *ROOT.glob("subjects/*/toets/patterns.json"), FX / "subjects/fixturevak/toets/patterns.json"]:
        for p in load(pf)["patterns"]:
            for f in p["stem_forms"]:
                w = f.split()[0].lower().strip("….")
                if w:
                    firsts.add(w)
    ok &= check("every first word of a catalogue stem_form is an asking verb in asking_verbs.json", firsts <= rules["verbs"])
    ok &= check("asking_verbs.json and cue_phrases.json validate against text_rules",
                not __import__("tcommon").validate_def(load(ROOT / "data/toets/asking_verbs.json"), "text_rules.schema.json", "asking_verbs")
                and not __import__("tcommon").validate_def(load(ROOT / "data/toets/cue_phrases.json"), "text_rules.schema.json", "cue_phrases"))

    # ---------------- step 2: toets mode ----------------
    tr = tmp / "toets_run"
    shutil.copytree(FX / "toets_run", tr)
    shutil.copy(FX / "criteria.json", tr / "30_criteria.json")
    shutil.copy(ROOT / "data/toets/knobs.json", tr / "30_knobs.json")
    ok &= run("patterns merged → 30_patterns.json", f"{t}/patterns.py", "merged", "fixturevak", *S, "--base", str(base), "--out", str(tr / "30_patterns.json"))
    ok &= run("label_merge --toets", f"{e}/label_merge.py", str(tr), "--toets", *S)
    tl = {l["question_id"]: l for l in load(tr / "34_labels.json")["labels"]}
    ok &= check("toets mode: steps 1 vs 2 → medium 1; combination from items + criteria; bloom from the blueprint",
                tl["O1-V1"]["steps"] == "1" and tl["O1-V1"]["confidence"]["steps"] == "medium"
                and tl["O1-V2"]["combination"] == 2 and tl["O1-V2"]["bloom"] == "evalueren" and tl["O1-V1"]["example_quality"] is None)
    ok &= run("check_labels --toets", f"{e}/check_labels.py", str(tr), "--toets", *S)

    # ---------------- step 3: order validation ----------------
    O = ["--bank", str(bank), "--toetsbank", str(tb), *S]
    ok &= run("validate_toets order (valid)", f"{t}/validate_toets.py", "order", str(FX / "orders/order_valid.json"), *O)
    ok &= run("validate_toets order (invalid; must fail)", f"{t}/validate_toets.py", "order", str(FX / "orders/order_invalid.json"), *O, expect_fail=True)
    out = run.last
    ok &= check("invalid order: O2, O3 (sum, value, computed knob, creëren), O4 and O5 all reported",
                all(s in out for s in ("FAIL  O2   matrix group X9.9-01", "X1.2-01-z", "shares sum to 0.900", "value '5' not allowed",
                                       "computed knob", "creëren", "FAIL  O4", "FAIL  O5")))
    ok &= run("validate_toets order --draft (missing knobs are questions)", f"{t}/validate_toets.py", "order",
              str(FX / "orders/order_draft.json"), *O, "--draft", "--ask-out", str(tmp / "ask.json"))
    ask = load(tmp / "ask.json")["ask"]
    askf = {a["field"]: a for a in ask}
    ok &= check("draft: 8 knobs (incl. noise, direction) + bloom_mix + duration + reading budget to ask, with reference shares",
                len(ask) == 11 and "knobs.noise" in askf and "knobs.direction" in askf and "duration_minutes" in askf
                and "reading_budget_pct" in askf and "bloom_mix" in askf and askf["knobs.solo"]["reference"]["multistructureel"] == 0.5)
    ok &= check("draft: O6 warnings (all criteria excluded; route without calculation pattern)",
                run.last.count("WARN  O6") == 2)
    ok &= run("validate_toets order on the draft without --draft (incomplete; must fail)", f"{t}/validate_toets.py", "order",
              str(FX / "orders/order_draft.json"), *O, expect_fail=True)

    # O7–O10 with CE house rules (specs/36 §4): a bank with metrics → profile with house_rules
    hb = tmp / "bank_house"; shutil.copytree(bank, hb)
    (hb / "metrics").mkdir(exist_ok=True)
    shutil.copy(FX / "bank_metrics" / f"{E1}.json", hb / "metrics" / f"{E1}.json")
    ok &= run("profile_build with a metrics file (house rules)", f"{e}/profile_build.py", "fixturevak", "--bank", str(hb), *S)
    hr = load(hb / "profiel/referentieprofiel.json").get("house_rules") or {}
    ok &= check("house rules: 3 min/punt (27/9), 4,5 points per opgave, groups per point 0,111",
                hr.get("minutes_per_point") == 3.0 and hr["points_per_opgave"]["mean"] == 4.5 and hr["groups_per_point"]["max"] == 0.111)
    OH = ["--bank", str(hb), "--toetsbank", str(tb), *S]
    ok &= run("validate_toets order with house rules (warnings only)", f"{t}/validate_toets.py", "order",
              str(FX / "orders/order_valid.json"), *OH, "--summary-out", str(tmp / "summary.json"))
    sm = load(tmp / "summary.json")
    ok &= check("O7 warning (5 min per point vs CE 3: > 1.5 ×), O9 warning (0,2 leerdoelen per point > 0,111), no O8 (2 = round(10/4,5))",
                "WARN  O7" in run.last and "WARN  O9" in run.last and "O8" not in run.last)
    ok &= check("pause-1 summary numbers: minutes per point, CE proposal, reading budget in words vs CE",
                sm["minutes_per_point"] == 5.0 and sm["ce_minutes_per_point"] == 3.0 and sm["ce_n_opgaven"] == 2
                and sm["ce_words"] == round(10 * hr["words_per_point"]["pooled"]) and sm["reading_budget_words"] == round(sm["ce_words"] * 0.6)
                and [w["id"] for w in sm["warnings"]] == ["O7", "O9"])
    ov = load(FX / "orders/order_valid.json")
    ov.update(duration_minutes=4, reading_budget_pct=200, n_opgaven=3, n_vragen=4)
    (tmp / "order_house_bad.json").write_text(json.dumps(ov, ensure_ascii=False), encoding="utf-8")
    ok &= run("validate_toets order: 4 minutes for 10 points, budget 200 % (must fail)", f"{t}/validate_toets.py", "order",
              str(tmp / "order_house_bad.json"), *OH, expect_fail=True)
    ok &= check("O7 error (below half a minute per point), O10 error (budget outside 20–150), O8 warning offers both options",
                "FAIL  O7" in run.last and "FAIL  O10" in run.last and "WARN  O8" in run.last and "Zoals eindexamen (2)" in run.last)
    ok &= run("validate_toets without a subcommand prints usage (exit 2)", f"{t}/validate_toets.py", "nothing", expect_code=2)

    # ---------------- step 3: form ----------------
    form = tmp / "form.html"
    ok &= run("form_build", f"{t}/form_build.py", "fixturevak", "--bank", str(bank), "--toetsbank", str(tb), *S,
              "--base", str(base), "--out", str(form))
    text = form.read_text(encoding="utf-8")
    g = ScriptGrab(); g.feed(text)
    data = next((json.loads(s) for a, s in g.scripts if a.get("id") == "toets-data"), None)
    ok &= check("form parses; embedded JSON loads (groups, reference, catalogue, knobs, history, reuse, templates)",
                data is not None and len(data["groups"]) == 2 and data["reference"]["code"] == "bank-2-examens"
                and any(p["code"] == "X01" for p in data["catalogue"]) and not any(p["code"] == "X02" for p in data["catalogue"])
                and len(data["contexts"]) == 1 and len(data["reuse"]) == 1 and data["templates"][0]["name"] == "mijn-5vwo")
    ok &= check("no network references in the form", not re.search(r"(src|href)=[\"']https?:", text) and "fetch(" not in text)
    ok &= check("Dutch UI headings present", all(h in text for h in ("Toetsmatrijs", "Bloom-mix", "Knoppen", "Zet op eindexamen", "Download toetsopdracht.json")))
    stale_bank = tmp / "bank_stale"; shutil.copytree(bank, stale_bank)
    pf = stale_bank / "profiel/referentieprofiel.json"; pj = load(pf)
    pj["pooled"]["sources"] = {"één bron zonder ruis": {"points": 3, "share": 1.0}}
    pj["pooled"].pop("noise", None)
    pf.write_text(json.dumps(pj, ensure_ascii=False), encoding="utf-8")
    ok &= run("form_build with a reference from before the knob change", f"{t}/form_build.py", "fixturevak", "--bank", str(stale_bank),
              "--toetsbank", str(tb), *S, "--base", str(base), "--out", str(tmp / "form_stale.html"))
    g2 = ScriptGrab(); g2.feed((tmp / "form_stale.html").read_text(encoding="utf-8"))
    d2 = next(json.loads(s) for a, s in g2.scripts if a.get("id") == "toets-data")
    ok &= check("stale reference: sources and noise shown as unknown, label says relabel",
                {"sources", "noise"} <= set(d2["reference"]["unknown_knobs"]) and "opnieuw labelen" in d2["reference"]["label"])
    js = next(s for a, s in g.scripts if not a)
    if shutil.which("node"):
        (tmp / "form.js").write_text(js, encoding="utf-8")
        r2 = subprocess.run(["node", "--check", str(tmp / "form.js")], capture_output=True, text=True)
        ok &= check("form JavaScript passes node --check", r2.returncode == 0)
    else:
        print("   --  node not found: JS syntax check skipped")
    b = browser()
    if b:
        try:
            r3 = subprocess.run([b, "--headless=new", "--no-sandbox", "--disable-gpu", "--virtual-time-budget=5000", "--dump-dom",
                                 form.resolve().as_uri() + "#selftest"], capture_output=True, text=True, timeout=90,
                                encoding="utf-8", errors="replace")
            mt = re.search(r'<pre id="selftest">(.*?)</pre>', r3.stdout, re.S)
            st = json.loads(html.unescape(mt.group(1))) if mt and mt.group(1).strip() else None
        except Exception as ex:  # pragma: no cover
            st = None; print(f"   --  browser run failed: {ex}")
        ok &= check("headless browser: page renders 2 matrix rows and 12 knob blocks (incl. noise, direction), self-test order "
                    "has no problems and carries duration and reading budget (specs/36 §4)",
                    st is not None and st["rows"] == 2 and st["knobs"] == 12 and st["problems"] == []
                    and st["order"].get("duration_minutes") == 50 and st["order"].get("reading_budget_pct") == 60)
        if st:
            (tmp / "selftest_order.json").write_text(json.dumps(st["order"], ensure_ascii=False), encoding="utf-8")
            ok &= run("validate_toets order on the order the form built", f"{t}/validate_toets.py", "order", str(tmp / "selftest_order.json"), *O)
    else:
        print("   --  no Chrome/Chromium found: headless form self-test skipped")

    ok &= step4(tmp, subj, bank, S)
    ok &= step5(tmp, subj, bank, S)
    ok &= step6(tmp, subj, bank, S)
    ok &= step_v2(tmp, subj, bank, S)
    ok &= step_kennis(tmp, subj, bank, S)
    ok &= uitwerkbijlage(tmp)
    print("\nALL OK" if ok else "\nSOME CHECKS FAILED")
    sys.exit(0 if ok else 1)


def uitwerkbijlage(tmp: Path) -> bool:
    """exam_text.py picks up a *-u.pdf (E7 run 1 lesson): text file + uitwerkbijlage_ref, used as evidence text."""
    try:
        import pymupdf  # noqa: F401
    except ImportError:
        print("   --  pymupdf not installed: uitwerkbijlage check skipped")
        return True
    sys.path.insert(0, str(ROOT / "tests"))
    from run_examen_fixture import make_pdfs  # noqa: E402
    src = load(ROOT / "tests/fixtures/examen/pdf_src.json")
    src["files"]["vw-9999-a-30-1-u.pdf"] = [["VW-9999-a-30-1-u", "Uitwerkbijlage", "1", "Omzetschema Bakkerij Kruim", "afzet ....", "prijs ....", "omzet ...."]]
    ex, r = tmp / "u_exams", tmp / "u_run"
    make_pdfs(src, ex / src["folder"])
    r.mkdir()
    (r / "run.json").write_text(json.dumps({"run_id": "u", "subject": "fixturevak"}), encoding="utf-8")
    ok = run("exam_text with an uitwerkbijlage (*-u.pdf)", "scripts/exam/exam_text.py", str(r), str(ex))
    u = load(r / "21_exam_units.json")["exams"][0]
    ok &= check("uitwerkbijlage text written and referenced (uitwerkbijlage_ref)",
                u.get("uitwerkbijlage_ref") == "text/vwo-2030-tv1-uitwerkbijlage.txt"
                and "Omzetschema Bakkerij Kruim" in (r / u["uitwerkbijlage_ref"]).read_text(encoding="utf-8")
                and u["files"].get("u"))
    sys.path.insert(0, str(ROOT / "scripts" / "exam"))
    from lcommon import Run  # noqa: E402
    lr = Run(r, "exam")
    ok &= check("labels: the uitwerkbijlage counts as evidence text for every question of the exam",
                lr.evidence_ok("vwo-2030-tv1-q1", "Omzetschema Bakkerij Kruim"))
    ok &= check("labels (LB4): a bron from the opgave fallback (sources_from opgave) is allowed evidence",
                lr.evidence_ok("vwo-2030-tv1-q2", "croissant € 1,20"))
    return ok


def pipeline_run(tmp: Path, subj: Path, bank: Path, S: list[str], name: str) -> Path:
    """A /toets run folder from tests/fixtures/toets/pipeline, with the T0 copies."""
    R = tmp / name
    shutil.copytree(FX / "pipeline", R)
    shutil.copy(FX / "criteria.json", R / "30_criteria.json")
    shutil.copy(ROOT / "data/toets/knobs.json", R / "30_knobs.json")
    shutil.copy(bank / "profiel/referentieprofiel.json", R / "30_reference_profile.json")
    subprocess.run([PY, "-X", "utf8", "scripts/toets/patterns.py", "merged", "fixturevak", *S, "--out", str(R / "30_patterns.json")],
                   cwd=ROOT, capture_output=True)
    return R


def step4(tmp: Path, subj: Path, bank: Path, S: list[str]) -> bool:
    t, ok = "scripts/toets", True
    R = pipeline_run(tmp, subj, bank, S, "toets_t2")
    ok &= run("validate_toets blueprint (schema)", f"{t}/validate_toets.py", "blueprint", str(R))
    ok &= run("blueprint_check (valid) --write", f"{t}/blueprint_check.py", str(R), *S, "--write")
    bp = load(R / "32_blueprint.json")
    ok &= check("planned_shares and coverage written by the script (Bloom toepassen 0.556; X1.2-01-a untested)",
                bp["planned_shares"]["bloom"]["toepassen"] == 0.556
                and next(c for c in bp["coverage"]["per_group"] if c["group_id"] == "X1.2-01")["criteria_not_tested"] == ["X1.2-01-a"])
    ok &= check("check report written", (R / "32_blueprint.check.json").exists())
    ok &= run("blueprint_check (broken blueprint; must fail)", f"{t}/blueprint_check.py", str(R), *S,
              "--file", str(R / "32_blueprint_bad.json"), expect_fail=True)
    out = run.last
    ok &= check("BP3 group points, BP5 Bloom outside pattern and > criterion + 1, BP7 solo and Bloom outside tolerance, BP8 history",
                all(s in out for s in ("FAIL  BP3  group X1.1-01: 6 points", "not in pattern P01", "> criterion X1.1-01-b",
                                       "FAIL  BP7  solo 'relationeel'", "FAIL  BP7  Bloom-mix", "FAIL  BP8  O2: context tags")))
    ok &= run("blueprint_report", f"{t}/blueprint_report.py", str(R), *S)
    md = (R / "output/bouwplan.md").read_text(encoding="utf-8")
    ok &= check("bouwplan.md: opgaven, matrix, Bloom and knobs opdracht vs bouwplan vs centraal examen, coverage",
                "## O1 Schoenmaker Zool" in md and "| leerdoel | opdracht | bouwplan |" in md
                and "| niveau | opdracht | bouwplan | centraal examen |" in md and "X1.2-01-a (onthouden): uitgesloten" in md)
    # teacher review: change not accepted → check fails; accepted → warning; replan → exit 3
    R2 = pipeline_run(tmp, subj, bank, S, "toets_t2_noaccept")
    shutil.copy(R2 / "32_blueprint_review_noaccept.json", R2 / "32_blueprint_review.json")
    ok &= run("blueprint_apply (teacher change without accept)", f"{t}/blueprint_apply.py", str(R2))
    ok &= run("blueprint_check after an unaccepted change (must fail BP7)", f"{t}/blueprint_check.py", str(R2), *S, expect_fail=True)
    ok &= check("BP7 failure names the teacher's change", "FAIL  BP7  solo 'relationeel'" in run.last)
    ok &= run("blueprint_apply (context change + accepted deviation)", f"{t}/blueprint_apply.py", str(R))
    bp = load(R / "32_blueprint.json")
    o2 = next(o for o in bp["opgaven"] if o["opgave_id"] == "O2")
    ok &= check("context replaced and its tags cleared; accepted deviation recorded; previous blueprint kept",
                o2["context"].startswith("bakkerij met een bezorgdienst") and o2["context_tags"] == []
                and bp["accepted_deviations"][0]["field"] == "knobs.solo" and (R / "32_blueprint.round1.json").exists())
    ok &= run("blueprint_check after the accepted deviation (passes, BP7 as warning)", f"{t}/blueprint_check.py", str(R), *S)
    ok &= check("BP7 reported as accepted deviation", "WARN  BP7  solo 'relationeel'" in run.last and "geaccepteerd" in run.last)
    ok &= run("blueprint_report marks the accepted deviation", f"{t}/blueprint_report.py", str(R), *S)
    ok &= check("bouwplan.md lists the accepted deviation",
                "buiten tolerantie (geaccepteerd)" in (R / "output/bouwplan.md").read_text(encoding="utf-8"))
    R3 = pipeline_run(tmp, subj, bank, S, "toets_t2_bloom")
    shutil.copy(R3 / "32_blueprint_review_bloom.json", R3 / "32_blueprint_review.json")
    ok &= run("blueprint_apply (accepted change with Bloom above criterion + 1)", f"{t}/blueprint_apply.py", str(R3))
    ok &= run("blueprint_check: Bloom > criterion + 1 is never accepted (must fail; bouwvraag 13)", f"{t}/blueprint_check.py",
              str(R3), *S, expect_fail=True)
    ok &= check("BP5 'not in pattern' and BP7 accepted as warnings, BP5 '> criterion + 1' still fails",
                "WARN  BP5  O1-V2-s1: Bloom analyseren not in pattern" in run.last
                and "FAIL  BP5  O1-V2-s1: Bloom analyseren > criterion" in run.last and "FAIL  BP7" not in run.last)
    shutil.copy(R / "32_blueprint_review_replan.json", R / "32_blueprint_review.json")
    before = (R / "32_blueprint.json").read_bytes()
    ok &= run("blueprint_apply replan (exit 3, nothing applied)", f"{t}/blueprint_apply.py", str(R), expect_code=3)
    ok &= check("replan left the blueprint untouched", (R / "32_blueprint.json").read_bytes() == before)

    # BP11/BP12 with CE house rules (specs/36 §5.3, §6): reference from the bank with metrics (step 3)
    R5 = pipeline_run(tmp, subj, bank, S, "toets_t2_house")
    shutil.copy(tmp / "bank_house/profiel/referentieprofiel.json", R5 / "30_reference_profile.json")
    ok &= run("blueprint_check with house rules (valid)", f"{t}/blueprint_check.py", str(R5), *S)
    ok &= check("BP11 passes on the fixture blueprint (points per opgave 2-7, leerdoelen per opgave <= 2)", "BP11" not in run.last)
    bp5 = load(R5 / "32_blueprint.json")
    bp5["opgaven"][0].pop("storyline")
    v2 = bp5["opgaven"][1]["vragen"][0]
    v2["n_tasks"] = 2
    bp5["opgaven"][1]["vragen"][1].pop("story_step")
    (R5 / "32_blueprint_bp11.json").write_text(json.dumps(bp5, ensure_ascii=False), encoding="utf-8")
    ok &= run("blueprint_check: no storyline, a double task above max_tasks, a missing story_step (must fail BP11)",
              f"{t}/blueprint_check.py", str(R5), *S, "--file", str(R5 / "32_blueprint_bp11.json"), expect_fail=True)
    ok &= check("BP11: storyline, story_step and n_tasks > max_tasks reported",
                "FAIL  BP11 O1: no storyline" in run.last and f"FAIL  BP11 {v2['vraag_id']}: n_tasks 2 > max_tasks 1" in run.last
                and "no story_step" in run.last)
    od = load(R5 / "31_order.json"); od["knobs"]["route"] = {"gegeven": 0.5, "zelf vinden": 0.5}
    (R5 / "31_order.json").write_text(json.dumps(od, ensure_ascii=False), encoding="utf-8")
    ok &= run("blueprint_check: route 44 % planned vs 50 % ordered (within tolerance, little margin)", f"{t}/blueprint_check.py", str(R5), *S)
    ok &= check("BP12 warns 'weinig marge' for route", "WARN  BP12 route" in run.last and "weinig marge" in run.last)
    ok &= run("blueprint_report with storyline and margin", f"{t}/blueprint_report.py", str(R5), *S)
    md5 = (R5 / "output/bouwplan.md").read_text(encoding="utf-8")
    ok &= check("bouwplan.md: storyline with its steps and vragen above the table; route row marked 'weinig marge'",
                "**Verhaallijn:**" in md5 and "1. " in md5 and "— vraag 1" in md5 and "*weinig marge*" in md5
                and "| taken |" in md5 and "| richting |" in md5)
    return ok


def step_v2(tmp: Path, subj: Path, bank: Path, S: list[str]) -> bool:
    """specs/36 §10 step 7: a two-opgave toets with one term giveaway, one route cue, one double task and one
    over-budget opgave, each caught by its check; plus the warning cases after toets run 3 vraag 2 and 13 and
    'Omschrijf wat X is' (no hit). House rules from the bank with a metrics file (step 3)."""
    t, ok = "scripts/toets", True
    R = tmp / "toets_v2"
    shutil.copytree(FX / "v2", R)
    shutil.copy(FX / "criteria.json", R / "30_criteria.json")
    shutil.copy(ROOT / "data/toets/knobs.json", R / "30_knobs.json")
    shutil.copy(tmp / "bank_house/profiel/referentieprofiel.json", R / "30_reference_profile.json")
    subprocess.run([PY, "-X", "utf8", f"{t}/patterns.py", "merged", "fixturevak", *S, "--out", str(R / "30_patterns.json")],
                   cwd=ROOT, capture_output=True)
    ok &= run("validate_toets items (lead/task schema)", f"{t}/validate_toets.py", "items", str(R))
    ok &= run("house_checks --budget (the writers' limits per opgave)", f"{t}/house_checks.py", str(R), "--budget", *S)
    ok &= check("budget lines: O1 4 p ≤ 54 words, O2 5 p ≤ 67 words, lead ≤ 16 words, task ≤ 13,4 words",
                "O1: 4 p; reading budget ≤ 54 words" in run.last and "O2: 5 p; reading budget ≤ 67 words" in run.last
                and "lead ≤ 16 words" in run.last and "task ≤ 13.4 words" in run.last)
    O1, O2 = ["--opgave", "O1", *S], ["--opgave", "O2", *S]
    ok &= run("items_check O1 (term giveaway; must fail)", f"{t}/items_check.py", str(R), *O1, expect_fail=True)
    out = run.last
    ok &= check("IT10 error: 'filiaal' defined in the lead of O1-V1 (onthouden)",
                "FAIL  IT10 O1-V1 s1: 'filiaal' stands in the lead" in out)
    ok &= check("IT10: 'Omschrijf wat een filiaal is.' (object of the asking verb) is no hit", "O1-V2" not in out)
    ok &= check("IT9 warning: 'Bereken hiervoor eerst' while route = zelf vinden (O1-V3)",
                "WARN  IT9  O1-V3: route planned 'zelf vinden' but the task says 'Bereken hiervoor eerst'" in out)
    ok &= check("O1 has no RB, IT8 or IT11 failure of its own (within its budget; the toets total includes O2)",
                not any(s in out for s in ("FAIL  RB   O1", "FAIL  IT8", "FAIL  IT11")) and "FAIL  RB   toets:" in out)
    ok &= run("items_check O2 (double task, over budget; must fail)", f"{t}/items_check.py", str(R), *O2, expect_fail=True)
    out = run.last
    ok &= check("IT8: 'Bereken … en leg uit …' = 2 tasks, planned 1, max_tasks of P01 = 1",
                "FAIL  IT8  O2-V4: 2 task(s) in the task, the blueprint plans 1" in out and "O2-V4: 2 tasks > max_tasks 1 of P01" in out)
    ok &= check("RB: opgave O2 over its reading budget (and the toets total)", "FAIL  RB   O2:" in out and "FAIL  RB   toets:" in out)
    ok &= check("run 3 vraag 13 shape: direction and route cues are warnings (IT9), the prescribed concept an IT10 warning",
                "WARN  IT9  O2-V5: direction planned 'open' but the task says 'Leg uit dat'" in out
                and "the task says 'toch'" in out and "WARN  IT9  O2-V5: route planned 'zelf vinden' but the task says 'Gebruik in je uitleg het begrip'" in out
                and "WARN  IT10 O2-V5 s1: 'afzet' stands in the task" in out)
    ok &= check("run 3 vraag 2 shape: a concept defined in the lead with a begrijpen scorepunt is an IT10 warning, not an error",
                "WARN  IT10 O2-V6 s1: 'afzet' stands in the lead" in out and "FAIL  IT10 O2-V6" not in out)
    hj = load(R / "33_checks/O2.house.json")
    ok &= check("33_checks/O2.house.json holds words, tasks, cue hits and giveaways for the verantwoording",
                hj["words"]["total"] > 67 and hj["tasks"]["O2-V4"] == 2 and hj["cues"] and hj["giveaways"])
    # IT11 lead limits and IT8 form on a variant
    it = load(R / "33_items/O1.json")
    it["vragen"][2]["lead"] = "In 2030 verkocht Spaak 120 fietsen per week voor 35 euro per stuk aan studenten en forenzen uit de buurt."
    it["vragen"][1]["task"] = "Een filiaal heeft voordelen."
    it["data"] = {"afzet": 120, "prijs": 35}
    (R / "33_items/O1.json").write_text(json.dumps(it, ensure_ascii=False), encoding="utf-8")
    ok &= run("items_check O1 variant (long lead with new numbers, a task without asking verb; must fail)",
              f"{t}/items_check.py", str(R), *O1, expect_fail=True)
    ok &= check("IT11: lead longer than 16 words and 2 new numbers (> 1,7); IT8: task is no question",
                "FAIL  IT11 O1-V3: lead has 20 words" in run.last and "FAIL  IT11 O1-V3: 2 new numbers in the lead" in run.last
                and "FAIL  IT8  O1-V2: the task does not start with an asking verb" in run.last)
    # a legacy vraag with only `stem` (toetsbank before specs/36): read as task, IT8 asks for lead/task
    it["vragen"][1].pop("task"); it["vragen"][1].pop("lead"); it["vragen"][1]["stem"] = "Omschrijf wat een filiaal is."
    (R / "33_items/O1.json").write_text(json.dumps(it, ensure_ascii=False), encoding="utf-8")
    ok &= run("student_build reads a legacy stem as the task", f"{t}/student_build.py", str(R), "--opgave", "O1")
    md = (R / "34_student/O1.md").read_text(encoding="utf-8")
    ok &= check("student version: lead above the points line, '**1p 2** <task>' for the legacy stem",
                "**1p 2** Omschrijf wat een filiaal is." in md and md.index("In 2030 verkocht Spaak") < md.index("**2p 3**"))
    ok &= run("items_check O1 with a legacy stem (must fail IT8)", f"{t}/items_check.py", str(R), *O1, expect_fail=True)
    ok &= check("IT8 asks for lead/task on a non-reused opgave", "FAIL  IT8  O1-V2: no `task`" in run.last)
    # the verifier's proposed decisions use the roles of the decisions schema (specs/36 §7, §11 B18)
    roles_v = load(ROOT / "schemas/toets_verification.schema.json")["$defs"]["proposed_decision"]["properties"]["applies_to"]["items"]["enum"]
    roles_d = load(ROOT / "schemas/decisions.schema.json")["properties"]["decisions"]["items"]["properties"]["applies_to"]["items"]["enum"]
    ok &= check("proposed_decision.applies_to enum = decisions.schema roles", roles_v == roles_d)
    return ok


def step_kennis(tmp: Path, subj: Path, bank: Path, S: list[str]) -> bool:
    """specs/38 step 4: intent objects and BP20-BP24 in blueprint_check; trap, IT13 (items_check) and IT14 (calc_check)."""
    t, ok = "scripts/toets", True
    print("# specs/38 step 4 - knowledge in the blueprint and the items")
    R = pipeline_run(tmp, subj, bank, S, "toets_kennis")
    voc = load(ROOT / "data/toets/mechanisms.json")["mechanisms"]
    card = lambda cid, g: {"card_id": cid, "group_id": g, "criteria": [g + "-a"], "misconception": "De leerling rekent met de verkeerde grondslag.",
                           "typical_wrong_answer": "aantal × variabele kosten", "catching_question": "Bereken-vraag met prijs en kosten per stuk.",
                           "sources": [{"kind": "docent", "ref": "fixture"}], "evidence_strength": "matig", "levels": None,
                           "status": "goedgekeurd", "criteria_version": "x", "proposed_in": "fx", "reviewed_at": "2026-11-29",
                           "review": "r.json", "review_note": None, "replaces": None, "replaced_by": None, "used_in": []}
    grp = lambda g, cards, mech: {"group_id": g, "goal": None, "points": 1, "focus": None, "focus_card": None, "cards": cards,
                                  "rejected": [], "mechanisms": mech, "old_toets": [], "need": "none", "need_reasons": [], "last_review": None}
    mech = {"exam": "vwo-2030-tv1", "vraag": 2, "points": 2, "group_ids": ["X1.2-01"], "criteria": ["X1.2-01-b"], "p_value": 0.8,
            "mechanism": "twee tegengestelde effecten afwegen", "move": "x" * 12, "skeleton": "y" * 12, "why_hard": "z" * 12, "status": "actief"}
    scope = {"subject": "fixturevak", "run_id": R.name, "built_at": "2026-11-29", "criteria_version": "x", "level": "5vwo",
             "vocabulary": [{"name": m["name"], "description": m["description"], "layer": "base"} for m in voc],
             "groups": [grp("X1.1-01", [card("X1.1-01-m1", "X1.1-01")], []), grp("X1.2-01", [card("X1.2-01-m1", "X1.2-01")], [mech])],
             "pause_k": False}
    (R / "30_kennis.json").write_text(json.dumps(scope, ensure_ascii=False), encoding="utf-8")
    bp = load(R / "32_blueprint.json")
    plan = {"O1-V1": ("X1.1-01-m1", "grondslag kiezen", None), "O1-V2": ("X1.1-01-m1", "veranderde voorwaarde doorrekenen", None),
            "O2-V3": ("X1.1-01-m1", "rechtstreekse toepassing", None), "O2-V4": ("X1.2-01-m1", "twee tegengestelde effecten afwegen", "vwo-2030-tv1 v2")}
    for o in bp["opgaven"]:
        for v in o["vragen"]:
            m, me, ex = plan[v["vraag_id"]]
            v["intent"] = {"text": v["intent"], "misconcept": m, "mechanism": me, "mechanism_example": ex, "no_misconcept_reason": None}
    (R / "32_blueprint.json").write_text(json.dumps(bp, ensure_ascii=False), encoding="utf-8")
    ok &= run("blueprint_check with knowledge (intent objects)", f"{t}/blueprint_check.py", str(R), *S)
    ok &= check("BP24 warns: O2-V4 is pittig (evalueren) with an example of p 0,80", "BP24 O2-V4" in run.last)
    ok &= run("blueprint_report shows card and mechanism", f"{t}/blueprint_report.py", str(R), *S)
    ok &= check("bouwplan.md: misconcept X1.2-01-m1; mechanisme (naar vwo-2030-tv1 v2)",
                "misconcept X1.2-01-m1; mechanisme *twee tegengestelde effecten afwegen* (naar vwo-2030-tv1 v2)" in (R / "output/bouwplan.md").read_text(encoding="utf-8"))

    def bp_broken(label, mut, code):
        nonlocal ok
        d = json.loads(json.dumps(bp)); mut(d)
        f = R / f"32_blueprint.{code}.json"; f.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        ok &= run(label, f"{t}/blueprint_check.py", str(R), *S, "--file", str(f), expect_fail=True)
        ok &= check(f"{code} reported", code in run.last)
    vq = lambda d, vid: next(v for o in d["opgaven"] for v in o["vragen"] if v["vraag_id"] == vid)
    bp_broken("BP20: a card of another group", lambda d: vq(d, "O2-V3")["intent"].update({"misconcept": "X1.2-01-m1"}), "BP20")
    bp_broken("BP21: no misconcept (4 vragen allow none)", lambda d: vq(d, "O1-V2")["intent"].update({"misconcept": None, "no_misconcept_reason": "openingsvraag"}), "BP21")
    bp_broken("BP21: a legacy string intent in a knowledge run", lambda d: vq(d, "O1-V1").update({"intent": "tekst"}), "BP21")
    bp_broken("BP22: a mechanism outside the vocabulary", lambda d: vq(d, "O1-V1")["intent"].update({"mechanism": "slim rekenen"}), "BP22")
    order = load(R / "31_order.json")
    keep = json.dumps(order)
    order["matrix"][1]["focus"] = "Leerlingen vergeten de vaste kosten."
    order["matrix"][1]["focus_card"] = "X1.2-01-m2"
    (R / "31_order.json").write_text(json.dumps(order, ensure_ascii=False), encoding="utf-8")
    ok &= run("BP23: the teacher's focus card is used by no vraag", f"{t}/blueprint_check.py", str(R), *S, expect_fail=True)
    ok &= check("BP23 reported", "BP23" in run.last)
    (R / "31_order.json").write_text(keep, encoding="utf-8")

    it = load(R / "33_items/O2.json")
    v3, v4 = it["vragen"]
    v3["cv"]["rules"] = ["Als de omzet is berekend met de variabele kosten per brood, het scorepunt niet toekennen."]
    v3["trap"] = {"card_id": "X1.1-01-m1", "calc": [{"name": "omzet_fout", "expr": "broden * vk_brood", "round": 0}],
                  "wrong_shown": "€ 1.800", "wrong_conclusion": None, "correct_conclusion": None, "cv_rule_index": 0}
    v4["cv"]["rules"].append("Als de vaste kosten niet zijn afgetrokken, het eerste scorepunt niet toekennen.")
    v4["trap"] = {"card_id": "X1.2-01-m1", "calc": [{"name": "winst_fout", "expr": "omzet - vk_tot", "round": 0}],
                  "wrong_shown": "€ 3.200", "wrong_conclusion": "Ja, de drempel wordt gehaald", "correct_conclusion": "ja de drempel wordt gehaald",
                  "cv_rule_index": 1}
    good = json.dumps(it, ensure_ascii=False)
    (R / "33_items/O2.json").write_text(good, encoding="utf-8")
    O = ["--opgave", "O2", *S]
    ok &= run("items_check O2 with traps", f"{t}/items_check.py", str(R), *O)
    ok &= run("calc_check O2 with traps (IT14)", f"{t}/calc_check.py", str(R), *O)
    ok &= check("IT14: 2 traps recomputed; same conclusion by chance is a warning", "2 traps recomputed" in run.last
                and "WARN  IT14 O2-V4" in run.last)
    ok &= check("traps saved in 33_checks/O2.calc.json", load(R / "33_checks/O2.calc.json")["traps"]["O2-V3"]["wrong_value"] == 1800)

    def it_broken(label, mut, script, code):
        nonlocal ok
        d = json.loads(good); mut(d)
        (R / "33_items/O2.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        ok &= run(label, f"{t}/{script}", str(R), *O, expect_fail=True)
        ok &= check(f"{code} reported", f"FAIL  {code}" in run.last)
    it_broken("IT14: the trap gives the correct answer", lambda d: d["vragen"][0]["trap"]["calc"][0].update({"expr": "broden * prijs"}), "calc_check.py", "IT14")
    it_broken("IT14: wrong_shown differs from the computed trap", lambda d: d["vragen"][0]["trap"].update({"wrong_shown": "€ 1.900"}), "calc_check.py", "IT14")
    it_broken("IT14: a trap name that is a data key", lambda d: d["vragen"][0]["trap"]["calc"][0].update({"name": "prijs"}), "calc_check.py", "IT14")
    it_broken("IT13: planned misconcept but no trap", lambda d: d["vragen"][0].pop("trap"), "items_check.py", "IT13")
    it_broken("IT13: trap of another card", lambda d: d["vragen"][0]["trap"].update({"card_id": "X1.2-01-m1"}), "items_check.py", "IT13")
    it_broken("IT13: rule not in CvTE form", lambda d: d["vragen"][0]["cv"].update({"rules": ["Let op de variabele kosten."]}), "items_check.py", "IT13")
    it_broken("IT13: the word misconcept in a rule", lambda d: d["vragen"][1]["cv"]["rules"].__setitem__(1, "Als het misconcept is gebruikt, het eerste scorepunt niet toekennen."), "items_check.py", "IT13")
    (R / "33_items/O2.json").write_text(good, encoding="utf-8")

    print("# specs/38 step 5 - misconception check, cv-only repair shortcut")
    ok &= run("misconcept_cards", f"{t}/misconcept_cards.py", str(R))
    mc = load(R / "34_misconcept_cards/O2.json")
    ok &= check("cards file: per vraag only misconception and typical wrong answer",
                [sorted(v) for v in mc["vragen"]] == [["card_id", "misconception", "typical_wrong_answer", "vraag"]] * 2)
    ans = lambda n, nums: {"vraag": n, "answer_text": "…", "numbers": [{"label": "x", "value": x} for x in nums],
                           "confidence": "medium", "ambiguity_notes": []}
    def misc(answers):
        (R / "34_misconcept").mkdir(exist_ok=True)
        (R / "34_misconcept/O2.json").write_text(json.dumps({"opgave_id": "O2", "answers": answers}), encoding="utf-8")
        run("misconcept_check", f"{t}/misconcept_check.py", str(R), "--opgave", "O2")
        return {r["vraag_id"]: r for r in load(R / "34_misconcept_check.json")["opgaven"][0]["vragen"]}
    m = misc([ans(3, [1800]), ans(4, [5000, 1800, 3200])])
    ok &= check("V3 caught at the trap value; V4 deels (the trap reaches the correct conclusion by chance)",
                m["O2-V3"]["catches"] == "ja" and m["O2-V3"]["trap_realised"] and m["O2-V4"]["catches"] == "deels")
    m = misc([ans(3, [5000]), ans(4, [800])])
    ok &= check("the misconception answer holds the correct value -> nee (warning)", m["O2-V3"]["catches"] == "nee"
                and "not caught" in run.last and m["O2-V4"]["catches"] == "nee")
    d = json.loads(good); d["vragen"][1]["trap"].update({"wrong_conclusion": "nee", "correct_conclusion": "ja"})
    (R / "33_items/O2.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    m = misc([ans(3, [1800]), ans(4, [800])])
    ok &= check("same number, other conclusion -> deels with a note", m["O2-V4"]["catches"] == "deels" and "conclusion" in m["O2-V4"]["note"])
    m = misc([ans(3, [1800])])
    ok &= check("no answer for V4 -> missing", m["O2-V4"]["status"] == "missing")
    (R / "33_items/O2.json").write_text(good, encoding="utf-8")

    SB = f"{t}/student_build.py"
    run("student_build O2 (writes the scoring fingerprint)", SB, str(R), "--opgave", "O2")
    ok &= run("check-unchanged after no change: exit 0", SB, str(R), "--opgave", "O2", "--check-unchanged")
    d = json.loads(good); d["vragen"][0]["cv"]["rules"][0] = "Als de omzet is berekend zonder de prijs, het scorepunt niet toekennen."
    d["vragen"][0]["cv"]["model_answer"] += " (Aangevuld.)"
    (R / "33_items/O2.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    ok &= run("a cv-only repair: exit 0 (no full T4)", SB, str(R), "--opgave", "O2", "--check-unchanged")
    d2 = json.loads(json.dumps(d)); sp = d2["vragen"][1]["cv"]["scorepunten"]; sp[0]["points"] += 1; sp[1]["points"] -= 1
    (R / "33_items/O2.json").write_text(json.dumps(d2, ensure_ascii=False), encoding="utf-8")
    ok &= run("scorepunt points moved: exit 1 (full T4)", SB, str(R), "--opgave", "O2", "--check-unchanged", expect_fail=True)
    ok &= check("names the scoring structure", "scoring structure" in run.last)
    d3 = json.loads(json.dumps(d)); d3["vragen"][0]["task"] = d3["vragen"][0].get("task", "") + " Rond af op hele euro's."
    (R / "33_items/O2.json").write_text(json.dumps(d3, ensure_ascii=False), encoding="utf-8")
    run("re-sync after the scorepunt test", SB, str(R), "--opgave", "O2")
    (R / "33_items/O2.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    ok &= run("student text changed: exit 1 (full T4)", SB, str(R), "--opgave", "O2", "--check-unchanged", expect_fail=True)
    ok &= check("names the student text", "student text" in run.last)
    (R / "33_items/O2.json").write_text(good, encoding="utf-8")

    print("# specs/38 step 6 - variants (--file on the checks, variants_report, keuze schema)")
    VD = R / "33_varianten"; VD.mkdir(exist_ok=True)
    A = json.loads(good)
    for v in A["vragen"]:
        v["variant_mechanism"] = intent_of_(v["vraag_id"], bp)["mechanism"]
    B = json.loads(json.dumps(A))
    B["vragen"][0]["variant_mechanism"] = "terugredeneren vanuit een uitkomst"
    B["vragen"][0]["task"] = B["vragen"][0].get("task", "") + " Laat zien hoe je aan je antwoord komt."
    (VD / "O2.A.json").write_text(json.dumps(A, ensure_ascii=False), encoding="utf-8")
    (VD / "O2.B.json").write_text(json.dumps(B, ensure_ascii=False), encoding="utf-8")
    before = (R / "33_items/O2.json").read_bytes()
    for x in ("A", "B"):
        F = ["--opgave", "O2", "--file", str(VD / f"O2.{x}.json"), *S]
        ok &= run(f"items_check --file O2.{x}", f"{t}/items_check.py", str(R), *F)
        ok &= run(f"calc_check --file O2.{x}", f"{t}/calc_check.py", str(R), *F)
        ok &= run(f"figures --file O2.{x}", f"{t}/figures.py", str(R), *F)
        ok &= run(f"overlap_check --file O2.{x}", f"{t}/overlap_check.py", str(R), *F)
    ok &= check("variant reports under 33_checks/O2.A.* and O2.B.*; 33_items/O2.json untouched",
                all((R / "33_checks" / f"O2.{x}{e}").exists() for x in "AB" for e in (".json", ".calc.json", ".figures.json", ".overlap.json"))
                and (R / "33_items/O2.json").read_bytes() == before)
    d = json.loads(json.dumps(bp))
    d["opgaven"] = [o for o in d["opgaven"] if o["opgave_id"] == "O2"]
    keep_bp = (R / "32_blueprint.json").read_text(encoding="utf-8")
    (R / "32_blueprint.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    ok &= run("variants_report", f"{t}/variants_report.py", str(R))
    vm = (R / "output/varianten.md").read_text(encoding="utf-8")
    ok &= check("varianten.md: misconcept, A and B mechanisms, the trap's wrong value next to the correct one",
                "*Misconcept X1.1-01-m1:*" in vm and "**Variant B** — mechanisme *terugredeneren vanuit een uitkomst*" in vm
                and "*Fout antwoord van het misconcept:* € 1.800 (goed: € 5.000)" in vm and "dezelfde intro en bronnen" in vm)
    (VD / "O2.B.json").unlink()
    ok &= run("variants_report without a B file fails", f"{t}/variants_report.py", str(R), expect_fail=True)
    (R / "32_blueprint.json").write_text(keep_bp, encoding="utf-8")
    sys.path.insert(0, str(ROOT / "scripts"))
    from common import validate_schema  # noqa: E402
    k_ok = {"reviewed_at": "2026-11-29", "read_back": True, "keuzes": [{"vraag": "O2-V3", "keuze": "B"}, {"vraag": "O2-V4", "keuze": "geen", "opmerking": "Te makkelijk."}]}
    k_bad = {"reviewed_at": "2026-11-29", "read_back": True, "keuzes": [{"vraag": "O2-V4", "keuze": "geen"}]}
    ok &= check("variant_choice: 'geen' needs a remark", not validate_schema(k_ok, "variant_choice.schema.json")
                and validate_schema(k_bad, "variant_choice.schema.json"))

    print("# specs/38 step 7 - kennis.py record-use, blind_compare.py")
    kd = subj / "fixturevak/kennis"; kd.mkdir(parents=True, exist_ok=True)
    (kd / "misconcepten.json").write_text(json.dumps({"subject": "fixturevak", "criteria_version": "x",
        "cards": [scope["groups"][0]["cards"][0], scope["groups"][1]["cards"][0]]}, ensure_ascii=False), encoding="utf-8")
    (R / "output").mkdir(exist_ok=True)
    (R / "output/toets.json").write_text(json.dumps({"toets_id": "fx-toets"}), encoding="utf-8")
    misc([ans(3, [1800]), ans(4, [5000, 1800, 3200])])
    K = ["scripts/toets/kennis.py"]
    ok &= run("record-use", *K, "record-use", "fixturevak", str(R), *S)
    cards = {c["card_id"]: c for c in load(kd / "misconcepten.json")["cards"]}
    ok &= check("used_in per vraag with the catch result", [(u["vraag_id"], u["catches"]) for u in cards["X1.1-01-m1"]["used_in"]]
                == [("O1-V1", None), ("O1-V2", None), ("O2-V3", "ja")] and cards["X1.2-01-m1"]["used_in"][0]["catches"] == "deels")
    tf = R / "teacher.json"
    tf.write_text(json.dumps({"items": [{"vraag_id": "O2-V3", "oordeel": "weg", "opmerking": "te makkelijk"}]}), encoding="utf-8")
    ok &= run("record-use --teacher (idempotent per toets and vraag)", *K, "record-use", "fixturevak", str(R), *S, "--teacher", str(tf))
    u = [u for u in load(kd / "misconcepten.json")["cards"][0]["used_in"] if u["vraag_id"] == "O2-V3"]
    ok &= check("one entry, teacher verdict added, catch kept", len(u) == 1 and u[0]["teacher"] == "weg" and u[0]["catches"] == "ja")

    R2 = pipeline_run(tmp, subj, bank, S, "toets_kennis_oud")
    ok &= run("blind_compare build", f"{t}/blind_compare.py", "build", str(R), "--against", str(R2))
    key = load(R / "blind-sleutel.json")["items"]
    bv = (R / "output/blind-vergelijking.md").read_text(encoding="utf-8")
    ok &= check("8 vragen, 4 per origin; no origin and no cv rule in the teacher's file",
                len(key) == 8 and sum(1 for k_ in key if k_["origin"] == "nieuw") == 4
                and "nieuw" not in bv.lower().replace("nieuwe", "") and "niet toekennen" not in bv)
    verdict = {"items": [{"nr": k_["nr"], "oordeel": "goed" if k_["origin"] == "nieuw" else "weg"} for k_ in key]}
    (R / "oordeel.json").write_text(json.dumps(verdict), encoding="utf-8")
    ok &= run("blind_compare tally", f"{t}/blind_compare.py", "tally", str(R), str(R / "oordeel.json"))
    tel = (R / "output/blind-telling.md").read_text(encoding="utf-8")
    ok &= check("tally per origin and the mechanisms of the good new vragen", "| nieuw | 4 | 0 | 0 | 4 |" in tel and "| oud | 0 | 0 | 4 | 4 |" in tel
                and "grondslag kiezen: 1×" in tel)
    verdict["items"] = verdict["items"][1:]
    (R / "oordeel.json").write_text(json.dumps(verdict), encoding="utf-8")
    ok &= run("tally refuses a missing verdict", f"{t}/blind_compare.py", "tally", str(R), str(R / "oordeel.json"), expect_fail=True)
    return ok


def intent_of_(vid, bp):
    sys.path.insert(0, str(ROOT / "scripts" / "toets"))
    from kcommon import intent_of  # noqa: E402
    return intent_of(next(v for o in bp["opgaven"] for v in o["vragen"] if v["vraag_id"] == vid))


def step5(tmp: Path, subj: Path, bank: Path, S: list[str]) -> bool:
    t, ok = "scripts/toets", True
    sys.path.insert(0, str(ROOT / "scripts" / "toets"))
    import nlnum  # noqa: E402
    ok &= check("nlnum: '1.250,50' → 1250.5; 28320 → '28.320'; 2,675 half-up → 2,68; up/down",
                nlnum.parse_nl("1.250,50") == 1250.5 and nlnum.format_nl(28320, 0) == "28.320"
                and nlnum.round_mode(2.675, 2, None) == 2.68 and nlnum.round_mode(468.2, 0, "up") == 469
                and nlnum.round_mode(468.9, 0, "down") == 468)
    bad_exprs = 0
    for e in ("__import__('os').system('x')", "a.b", "x[0]", "open('f')", "(lambda: 1)()"):
        try:
            nlnum.safe_eval(e, {"a": 1, "x": 2})
        except nlnum.EvalError:
            bad_exprs += 1
    ok &= check("safe evaluator refuses calls, attributes, subscripts and lambdas", bad_exprs == 5
                and nlnum.safe_eval("max(a, x) * 2 ** 2 - round(1.25, 1)", {"a": 1, "x": 2}) == 6.7)
    ok &= check("number scanner skips references ('informatiebron 1 en 2', 'vraag 3') and reads '21%' and '€ 2.400'",
                [(l, v, p) for l, v, p in nlnum.scan_numbers("Gebruik informatiebron 1 en 2 en vraag 3: 21% van € 2.400")]
                == [("21%", 21.0, True), ("2.400", 2400.0, False)])

    R = pipeline_run(tmp, subj, bank, S, "toets_t3")
    ok &= run("exam_examples", f"{t}/exam_examples.py", str(R), "--bank", str(bank), *S)
    p01 = (R / "33_examples/P01.md").read_text(encoding="utf-8")
    ok &= check("examples: P01 holds exam question 2 with its cv; the missing exam is listed in run.json",
                "Leg uit hoe een lagere prijs" in p01 and "maximumscore 2" in p01 and "Alleen voor de vorm" in p01
                and load(R / "run.json")["examples_missing"] == ["vwo-2099-tv1 v1"])
    ok &= run("validate_toets items", f"{t}/validate_toets.py", "items", str(R))
    O = ["--opgave", "O1", *S]
    ok &= run("items_check O1 (untraceable number; must fail)", f"{t}/items_check.py", str(R), *O, expect_fail=True)
    ok &= check("IT3 finds '15' in informatiebron 1 and nothing else", "number '15' is not in data" in run.last
                and run.last.count("FAIL") == 1)
    ok &= run("calc_check O1 (calc error; must fail)", f"{t}/calc_check.py", str(R), *O, expect_fail=True)
    ok &= check("CC: 23,60 × 1.200 = 28.320, cv shows 28.230", "→ '€ 28.320', but the cv shows '€ 28.230'" in run.last)
    ok &= run("figures O1 (coordinate not in data; must fail)", f"{t}/figures.py", str(R), *O, expect_fail=True)
    ok &= check("FG: bar 'februari' 1250 is not a data value or calc result", "coordinate 1250 is not a data value" in run.last)
    (R / "text" / "zz-allow.txt").write_text("Bereken hiervoor eerst de prijs exclusief btw en de winst.\n", encoding="utf-8")
    ok &= run("overlap_check O1 (copied exam sentence; must fail)", f"{t}/overlap_check.py", str(R), *O, expect_fail=True)
    ok &= check("OV: O1-V2 shares 8 words with the exam text and the P01 example; the allowlisted phrase in O1-V1 does not count",
                "O1-V2 task: shares 'leg uit hoe een lagere prijs tot een'" in run.last and "33_examples/P01.md" in run.last
                and "O1-V1" not in run.last)
    conv = subj / "fixturevak/toets/conventions.md"
    keep = conv.read_text(encoding="utf-8")
    conv.write_text("# Conventies\n", encoding="utf-8")
    run("overlap_check O1 without the allowlist", f"{t}/overlap_check.py", str(R), *O, expect_fail=True)
    ok &= check("without the allowlist the same phrase is a hit", "O1-V1 task: shares 'bereken hiervoor eerst" in run.last)
    conv.write_text(keep, encoding="utf-8")
    # IT5 for a vraag without calc (bouwvraag 17): O1-V2 builds on vraag 1
    R5 = pipeline_run(tmp, subj, bank, S, "toets_it5")
    bpj, itj = load(R5 / "32_blueprint.json"), load(R5 / "33_items/O1.json")
    bv = bpj["opgaven"][0]["vragen"][1]; bv["knobs"]["builds_on"] = "ja"; bv["builds_on_vragen"] = [1]
    iv = itj["vragen"][1]; iv["builds_on_vragen"] = [1]; iv["cv"]["follow_through"] = "Een doorrekenfout uit vraag 1 niet opnieuw aanrekenen."
    iv["task"] = iv["task"] + " Gebruik je antwoord op vraag 1."
    (R5 / "32_blueprint.json").write_text(json.dumps(bpj, ensure_ascii=False), encoding="utf-8")
    (R5 / "33_items/O1.json").write_text(json.dumps(itj, ensure_ascii=False), encoding="utf-8")
    run("items_check: explanation vraag naming 'vraag 1'", f"{t}/items_check.py", str(R5), *O, expect_fail=True)
    ok &= check("IT5 passes for a vraag without calc that names 'vraag 1' (only IT3 '15' fails)", "IT5" not in run.last)
    iv["task"] = iv["task"].replace(" Gebruik je antwoord op vraag 1.", "")
    (R5 / "33_items/O1.json").write_text(json.dumps(itj, ensure_ascii=False), encoding="utf-8")
    run("items_check: explanation vraag without 'vraag n'", f"{t}/items_check.py", str(R5), *O, expect_fail=True)
    ok &= check("IT5 fails when the stem names no earlier vraag", "FAIL  IT5  O1-V2: builds_on = ja, no calc" in run.last)
    R6 = pipeline_run(tmp, subj, bank, S, "toets_it4")
    bpj = load(R6 / "32_blueprint.json"); bpj["opgaven"][1]["vragen"][1]["knobs"]["noise"] = "nee"
    (R6 / "32_blueprint.json").write_text(json.dumps(bpj, ensure_ascii=False), encoding="utf-8")
    ok &= run("items_check O2 with noise_data but noise = nee (must fail IT4)", f"{t}/items_check.py", str(R6), "--opgave", "O2", *S,
              expect_fail=True)
    ok &= check("IT4: noise_data only when a vraag has noise = ja", "but no vraag of O2 has noise = ja" in run.last)
    # IT4 with sources = in vraagtekst (bedrijfsecon-064/067): noise in the intro (opgave) or the stem (vraag)
    for name, where, noise, expect_fail, needle in (
            ("toets_it4_opgave", "opgave", "ja", False, None),
            ("toets_it4_vraag", "vraag", "ja", False, None),
            ("toets_it4_vraag_nee", "vraag", "nee", True, "O2-V3: noise = nee but the vraag has noise_data"),
            ("toets_it4_none", None, "ja", True, "O2-V3: noise = ja but no noise item")):
        Rn = pipeline_run(tmp, subj, bank, S, name)
        bpj, itj = load(Rn / "32_blueprint.json"), load(Rn / "33_items/O2.json")
        bpj["opgaven"][1]["vragen"][0]["knobs"]["noise"] = noise
        itj["data"]["medewerkers"] = 6
        if where == "opgave":
            itj["intro"] += " Er werken 6 medewerkers."
            itj["noise_data"] = ["medewerkers"]
        elif where == "vraag":
            itj["vragen"][0]["lead"] = ("Er werken 6 medewerkers. " + itj["vragen"][0]["lead"]).strip()
            itj["vragen"][0]["noise_data"] = ["medewerkers"]
        (Rn / "32_blueprint.json").write_text(json.dumps(bpj, ensure_ascii=False), encoding="utf-8")
        (Rn / "33_items/O2.json").write_text(json.dumps(itj, ensure_ascii=False), encoding="utf-8")
        ok &= run(f"items_check O2-V3 sources = in vraagtekst, noise = {noise}, noise_data on {where or "no opgave or vraag"}"
                  + (" (must fail IT4)" if expect_fail else ""), f"{t}/items_check.py", str(Rn), "--opgave", "O2", *S,
                  expect_fail=expect_fail)
        ok &= check(f"IT4 {name}: " + (needle or "passes"), (needle in run.last) if needle else "IT4" not in run.last)
    O2 = ["--opgave", "O2", *S]
    for s in ("items_check", "calc_check", "figures", "overlap_check"):
        ok &= run(f"{s} O2 (clean opgave)", f"{t}/{s}.py", str(R), *O2)
        if s == "items_check":
            ok &= check("the year 1998 in the intro needs no data name (bouwvraag 11)", "1998" not in run.last)
    ok &= check("figures rendered: f2.png and f2-cv.png", (R / "figures/f2.png").stat().st_size > 1000
                and (R / "figures/f2-cv.png").stat().st_size > 1000)
    ok &= check("check reports in 33_checks/", (R / "33_checks/O2.json").exists() and (R / "33_checks/O2.calc.json").exists())
    ok &= run("student_build", f"{t}/student_build.py", str(R))
    st = (R / "34_student/O2.md").read_text(encoding="utf-8")
    ok &= check("student version: vragen and sources, no cv, no data names, no notes",
                "**3p 4**" in st and "Informatiebron 2 Kosten" in st and "€ 800" not in st and "doorrekenfout" not in st
                and "vk_tot" not in st and "fixture met bewuste fouten" not in (R / "34_student/O1.md").read_text(encoding="utf-8"))
    ok &= run("solver_compare", f"{t}/solver_compare.py", str(R))
    sc = {v["vraag_id"]: v for o in load(R / "34_solver_compare.json")["opgaven"] for v in o["vragen"]}
    ok &= check("solver: O2-V4 mismatch (winst 900 vs 800), O2-V3 match, O1-V1 match without the helper 1,21 (bouwvraag 16), "
                "O1-V2 explanation with the ambiguity note",
                sc["O2-V4"]["status"] == "mismatch" and sc["O2-V3"]["status"] == "match" and sc["O1-V1"]["status"] == "match"
                and "factor" not in sc["O1-V1"]["calcs"]
                and sc["O1-V2"]["status"] == "explanation" and sc["O1-V2"]["ambiguity_notes"])
    ok &= run("label_merge --toets (pipeline)", "scripts/exam/label_merge.py", str(R), "--toets", *S)
    ok &= run("validate_toets verification (valid)", f"{t}/validate_toets.py", "verification", str(R))
    ok &= run("validate_toets verification (invalid; must fail)", f"{t}/validate_toets.py", "verification", str(R),
              "--file", str(R / "35_verification_bad.json"), expect_fail=True)
    ok &= check("verification: pass with a must finding, a missing verdict and an incomplete proposed decision are caught",
                all(s in run.last for s in ("pass with a 'must' finding", "O2-V4: no verdict", "proposed_decisions[0]")))
    ok &= run("realized", f"{t}/realized.py", str(R))
    rz = load(R / "34_realized.json")
    ok &= check("realised: matrix exact; solo outside tolerance from the labels; label ≠ plan for O1-V1; V3 Bloom correction used",
                all(m["ok"] for m in rz["matrix"]) and any(d["what"] == "solo" for d in rz["outside_tolerance"])
                and any(x["vraag_id"] == "O1-V1" and "solo" in x["differences"] for x in rz["label_vs_plan"])
                and next(v for v in rz["per_vraag"] if v["vraag_id"] == "O1-V2")["bloom_changed_by_verifier"] == [2])
    return ok


def step6(tmp: Path, subj: Path, bank: Path, S: list[str]) -> bool:
    t, ok = "scripts/toets", True
    R = pipeline_run(tmp, subj, bank, S, "toets_t6")
    for o in ("O1", "O2"):
        for s in ("items_check", "calc_check", "figures", "overlap_check"):
            subprocess.run([PY, "-X", "utf8", f"{t}/{s}.py", str(R), "--opgave", o, *S], cwd=ROOT, capture_output=True)
    for args in ([f"{t}/student_build.py", str(R)], [f"{t}/solver_compare.py", str(R)],
                 ["scripts/exam/label_merge.py", str(R), "--toets", *S], [f"{t}/realized.py", str(R)]):
        subprocess.run([PY, "-X", "utf8", *args], cwd=ROOT, capture_output=True)
    (R / "32_blueprint_review.json").write_text(json.dumps({"approved": True, "reviewed_at": "2030-10-02", "entries": []}), encoding="utf-8")
    ok &= run("export_toets --pdf", f"{t}/export_toets.py", str(R), *S, "--pdf")
    pdf_line = run.last
    out, slug = R / "output", "fixture-toets-kosten-en-winst"
    names = [f"{slug}-{k}.{x}" for k in ("leerling", "correctievoorschrift", "verantwoording") for x in ("md", "docx")]
    ok &= check("outputs: leerling, correctievoorschrift, verantwoording (md + docx), bouwplan, twijfellijst, figuren, toets.json",
                all((out / n).exists() for n in names) and (out / "bouwplan.md").exists() and (out / "twijfellijst.md").exists()
                and (out / "figuren/f2.png").exists() and (out / "toets.json").exists())
    try:
        import docx
        txt = {k: "\n".join(p.text for p in docx.Document(str(out / f"{slug}-{k}.docx")).paragraphs)
               for k in ("leerling", "correctievoorschrift", "verantwoording")}
        tables = len(docx.Document(str(out / f"{slug}-verantwoording.docx")).tables)
        ok &= check("docx files re-open with python-docx and hold the content (lead above '3p 4', maximumscore 3, 8 sections incl. Huisregels, tables)",
                    "De eigenaar gaat alleen door" in txt["leerling"] and "3p 4 Bereken met je antwoord op vraag 3" in txt["leerling"]
                    and txt["leerling"].index("De eigenaar gaat alleen door") < txt["leerling"].index("3p 4 Bereken")
                    and "Informatiebronnen" in txt["leerling"]
                    and "maximumscore 3" in txt["correctievoorschrift"] and "Een doorrekenfout uit vraag 3" in txt["correctievoorschrift"]
                    and all(f"{i}. " in txt["verantwoording"] for i in range(1, 9)) and tables >= 11)
    except ImportError:
        ok &= check("python-docx installed", False)
    if shutil.which("soffice") or shutil.which("libreoffice"):
        ok &= check("LibreOffice converts all three docx to PDF with pages", pdf_line.count("PDF with") == 3 and "PDF with 0" not in pdf_line)
    else:
        print("   --  LibreOffice not found: PDF check skipped")
    md = (out / f"{slug}-verantwoording.md").read_text(encoding="utf-8")
    rz, order = load(R / "34_realized.json"), load(R / "31_order.json")
    P = lambda x: f"{x * 100:.0f} %"  # noqa: E731
    N = lambda x: (f"{x:.1f}".rstrip("0").rstrip(".") if x != int(x) else str(int(x))).replace(".", ",")  # noqa: E731
    rows_ok = all(f"| {lv} | {P(order['bloom_mix'][lv])} | {N(d['planned_points'])} p · {P(d['planned'])} | "
                  f"{N(d['realised_points'])} p · {P(d['realised'])}" in md for lv, d in rz["bloom"].items())
    knob_ok = all(f" | {P(order['knobs'][k][v])} | {N(d['planned_points'])} p · {P(d['planned'])} | {N(d['realised_points'])} p · "
                  f"{P(d['realised'])}" in md for k in ("solo", "route", "steps", "sources", "builds_on")
                  for v, d in rz["knobs"][k]["values"].items())
    mat_ok = all(f"| {m['group_id']} | {m['points']} | {m['points']} | gelijk |" in md for m in order["matrix"])
    ok &= check("verantwoording: Bloom mix and knobs = order · bouwplan · gerealiseerd from 34_realized.json; matrix exact",
                rows_ok and knob_ok and mat_ok)
    ok &= check("verantwoording marks solo outside tolerance and shows the central exam with the spread over exams",
                "**buiten tolerantie**" in md and "(2030-I " in md and "| gerealiseerd (gelabeld) | centraal examen |" in md)
    tw = (out / "twijfellijst.md").read_text(encoding="utf-8")
    ok &= check("twijfellijst: the open must findings (O1-V1, O2-V4) and the IT7 warning", "| O1-V1 | V2 (must)" in tw
                and "| O2-V4 | V2 (must)" in tw and "IT7" in tw)
    from common import validate_schema as vs  # noqa: E402
    sys.path.insert(0, str(ROOT / "scripts" / "toets"))
    from tcommon import validate_def  # noqa: E402
    rec = load(out / "toets.json")
    ok &= check("toets.json is a valid toetsbank record (items, labels, realised, findings left)",
                not validate_def(rec, "toetsbank.schema.json", "toets_file") and rec["opgaven"][1]["vragen"][0]["label"]["pattern"] == "P07"
                and len(rec["findings_left"]) == 2)
    # toetsbank
    tb = tmp / "toetsbank_new"
    ok &= run("toetsbank_add (new toetsbank)", f"{t}/toetsbank_add.py", str(R), "--toetsbank", str(tb))
    reg, ctx = load(tb / "register.json"), load(tb / "contexts.json")
    ok &= check("register with 1 toets, contexts.json with both opgaven, overzicht.md per criterion",
                len(reg["toetsen"]) == 1 and reg["toetsen"][0]["max_score"] == 9 and len(ctx["contexts"]) == 2
                and "X1.1-01-a" in (tb / "output/overzicht.md").read_text(encoding="utf-8") and not vs(reg, "toetsbank.schema.json"))
    before = (tb / "toetsen/fixture-pipeline.json").read_bytes()
    ok &= run("toetsbank_add again without --replace (must fail)", f"{t}/toetsbank_add.py", str(R), "--toetsbank", str(tb), expect_fail=True)
    ok &= check("refused add left the toetsbank untouched", (tb / "toetsen/fixture-pipeline.json").read_bytes() == before)
    ok &= run("toetsbank_add --replace", f"{t}/toetsbank_add.py", str(R), "--toetsbank", str(tb), "--replace")
    ok &= check("replace kept a dated copy; still 1 toets and 2 contexts", len(list((tb / "toetsen").glob("fixture-pipeline.*.json"))) == 1
                and len(load(tb / "register.json")["toetsen"]) == 1 and len(load(tb / "contexts.json")["contexts"]) == 2)
    R2 = tmp / "toets_t6_second"; shutil.copytree(R, R2)
    rj = load(R2 / "run.json"); rj["run_id"] = "fixture-pipeline-2"; (R2 / "run.json").write_text(json.dumps(rj), encoding="utf-8")
    ok &= run("export a second toets", f"{t}/export_toets.py", str(R2), *S)
    ok &= run("toetsbank_add appends the second toets", f"{t}/toetsbank_add.py", str(R2), "--toetsbank", str(tb))
    ok &= check("register 2 toetsen, contexts 4", len(load(tb / "register.json")["toetsen"]) == 2 and len(load(tb / "contexts.json")["contexts"]) == 4)
    ok &= run("toetsbank_add --history (T0 context history, 24 months)", f"{t}/toetsbank_add.py", "--history", str(R2), "--toetsbank", str(tb))
    ok &= check("30_context_history.json holds the 4 recent contexts", len(load(R2 / "30_context_history.json")["contexts"]) == 4)
    # reuse of O2 from the toetsbank
    R3 = pipeline_run(tmp, subj, bank, S, "toets_reuse")
    bp = load(R3 / "32_blueprint.json")
    bp["opgaven"][1]["reused_from"] = {"toets_id": "fixture-pipeline", "opgave_id": "O2"}
    (R3 / "32_blueprint.json").write_text(json.dumps(bp, ensure_ascii=False), encoding="utf-8")
    od = load(R3 / "31_order.json"); od["reuse"] = [{"toets_id": "fixture-pipeline", "opgave_id": "O2"}]
    (R3 / "31_order.json").write_text(json.dumps(od, ensure_ascii=False), encoding="utf-8")
    (R3 / "33_items/O2.json").unlink()
    for L in "AB":
        (R3 / f"34_labels.{L}/O2.json").unlink()
    ok &= run("reuse_copy", f"{t}/reuse_copy.py", str(R3), "--toetsbank", str(tb), *S)
    o2 = load(R3 / "33_items/O2.json")
    orig = load(FX / "pipeline/33_items/O2.json")
    ok &= check("reused opgave copied verbatim (lead, task, cv) with its labels for A and B",
                [(v["lead"], v["task"]) for v in o2["vragen"]] == [(v["lead"], v["task"]) for v in orig["vragen"]]
                and o2["vragen"][1]["cv"] == orig["vragen"][1]["cv"] and load(R3 / "34_labels.A/O2.json")["items"][1]["pattern"] == "P15")
    tb2 = tmp / "toetsbank_renum"; shutil.copytree(tb, tb2)
    tf = tb2 / "toetsen/fixture-pipeline.json"; tj = load(tf)
    og2 = next(o for o in tj["opgaven"] if o["opgave_id"] == "O2")
    for v, n in zip(og2["vragen"], (5, 6)):
        v["number"] = n
    og2["vragen"][1]["builds_on_vragen"] = [5]
    og2["vragen"][1]["task"] = og2["vragen"][1]["task"].replace("vraag 3", "vraag 5")
    og2["vragen"][1]["cv"]["follow_through"] = "Een doorrekenfout uit vraag 5 niet opnieuw aanrekenen."
    tf.write_text(json.dumps(tj, ensure_ascii=False), encoding="utf-8")
    R4 = pipeline_run(tmp, subj, bank, S, "toets_reuse_renum")
    shutil.copy(R3 / "32_blueprint.json", R4 / "32_blueprint.json"); shutil.copy(R3 / "31_order.json", R4 / "31_order.json")
    ok &= run("reuse_copy from a toets where the opgave had vragen 5 and 6", f"{t}/reuse_copy.py", str(R4), "--toetsbank", str(tb2), *S)
    v4 = load(R4 / "33_items/O2.json")["vragen"][1]
    ok &= check("decision 18: 'vraag 5' rewritten to 'vraag 3' in task and follow-through; builds_on_vragen [3]",
                "vraag 3" in v4["task"] and "vraag 5" not in v4["task"] and "uit vraag 3" in v4["cv"]["follow_through"]
                and v4["builds_on_vragen"] == [3] and v4["number"] == 4)
    ok &= run("blueprint_check with a reused opgave (BP4 passes)", f"{t}/blueprint_check.py", str(R3), *S, "--toetsbank", str(tb))
    bp["opgaven"][1]["vragen"][0]["scorepunten"][0]["criterion_id"] = "X1.1-01-b"
    (R3 / "32_blueprint.json").write_text(json.dumps(bp, ensure_ascii=False), encoding="utf-8")
    ok &= run("blueprint_check with a changed reused opgave (must fail BP4)", f"{t}/blueprint_check.py", str(R3), *S,
              "--toetsbank", str(tb), expect_fail=True)
    ok &= check("BP4 names the reused opgave", "reused opgave differs from the toetsbank" in run.last)
    return ok


if __name__ == "__main__":
    main()
