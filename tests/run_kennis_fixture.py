#!/usr/bin/env python3
"""Exercise the specs/38 knowledge scripts on a synthetic subject. Usage: python tests/run_kennis_fixture.py

Step 1: kennis.py — validate on an empty subject; review (approve/reject a voorstel, approve/edit a proposal, add a
teacher card, edit an approved card → new id + vervallen, retire, approve a retire-proposal), a review applied twice
and a review with a bad entry (both refused, nothing written); merge (p-values from the TIA); validate catching KN2
(criterion of another group), KN3 (8-word overlap with a text), KN5 (unknown mechanism), KN6 (stale merge), KN7 (p
differs from the TIA); mechanism-add (open decision refused, base clash refused, answered decision accepted, the new
name then valid); report (subject and --run scoped).
Step 2: tia_import.py (header-based columns, Totaal rows, bank points, tijdvak 2 / other subject / changed values /
max score refused, --force) and check_mechanisms.py (MC2 missing card, MC3 NIEUW with and without a proposal, MC4 copied
exam text, MC5 p and criteria).
Step 3: kennis.py scope (need propose: < 2 cards, focus without card, new exam since the group's review; level filter;
focus_card of another group refused), check-proposals (KP3 for_focus/criterion, KP4 repeat/retire, KP5 focus without
proposal), review with groups_reviewed (exams_seen), set-focus. The real subjects/ are only read: validate on bedrijfseconomie.
Everything else runs in a temp dir.
"""
from __future__ import annotations

import json, shutil, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass
PY = sys.executable
K = str(ROOT / "scripts" / "toets" / "kennis.py")
RESULTS: list[bool] = []


def run(label, *args, expect_fail=False):
    print(f"== {label}")
    r = subprocess.run([PY, "-X", "utf8", *args], cwd=ROOT, text=True, capture_output=True, encoding="utf-8", errors="replace")
    print(r.stdout, end="")
    ok = (r.returncode != 0) == expect_fail
    if not ok:
        print(r.stderr, end="")
        print(f"!! {'FAILED' if r.returncode else 'UNEXPECTEDLY PASSED'} (exit {r.returncode}): {label}")
    elif expect_fail:
        print("   (expected failure) " + (r.stderr.strip().splitlines() or [""])[0][:160])
    run.last = r.stdout + r.stderr
    RESULTS.append(ok)
    return ok


def check(label, cond):
    print(f"   {'ok ' if cond else 'NOK'} {label}")
    RESULTS.append(bool(cond))
    return bool(cond)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save(p, d):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def make_xlsx(path, vak, items):
    """A minimal Cito 'Booklet Tia': toets_info + item_info with a Totaal row per question and a Populatie row."""
    import openpyxl
    wb = openpyxl.Workbook()
    ti = wb.active; ti.title = "toets_info"
    ti.append(["ne-code", "vaknaam", "schoolsoort", "versie", "tijdvak", "categorie", "soort", "omschrijving", "max. score",
               "aantal items", "aantal kandidaten", "p-waarde", "gem. score", "sd score", "SEM", "betrouwbaarheid"])
    ti.append(["99122", vak, "VWO", "regulier", 1, "Totaal", "Alle kandidaten", "Hele examen", 6, 3, 1234, 0.5, 3, 1, 1, 0.7])
    ti.append(["99122", vak, "VWO", "regulier", 1, "Populatie", "geslacht", "M", 6, 3, 600, 0.52, 3.1, 1, 1, 0.7])
    it = wb.create_sheet("item_info")
    it.append(["ne-code", "vaknaam", "schoolsoort", "versie", "tijdvak", "categorie", "soort", "omschrijving", "vraagnummer",
               "aantal kandidaten", "max. score", "perc. missing", "p-waarde", "rir-waarde", "gem. score"])
    for label, mx, p, rir in items:
        it.append(["99122", vak, "VWO", "regulier", 1, "Totaal", "Alle kandidaten", "Hele examen", label, 1234, mx, 1.0, p, rir, p * mx])
        it.append(["99122", vak, "VWO", "regulier", 1, "Populatie", "geslacht", "M", label, 600, mx, 1.0, 0.99, 0.1, mx])
    wb.save(path)


def subject(tmp: Path) -> Path:
    subj = tmp / "subjects"
    v = subj / "fixturevak"
    crit = {"groups": [
        {"group_id": "G1.1-01", "goal": {"text_student": "Ik kan afschrijvingskosten berekenen."},
         "criteria": [{"criterion_id": "G1.1-01-a"}, {"criterion_id": "G1.1-01-b"}]},
        {"group_id": "G2.1-01", "goal": {"text_student": "Ik kan de btw-afdracht berekenen."},
         "criteria": [{"criterion_id": "G2.1-01-a"}]}]}
    save(v / "examenbank/criteria.json", crit)
    save(v / "examenbank/register.json", {"subject": "fixturevak", "criteria_run": "crit-run-1",
                                          "exams": [{"exam_id": "vwo-2030-tv1"}, {"exam_id": "vwo-2032-tv1"}]})
    save(v / "examenbank/labels/vwo-2032-tv1.json", {"exam_id": "vwo-2032-tv1", "questions": [
        {"question_number": 1, "points": 2}, {"question_number": 2, "points": 1}, {"question_number": 3, "points": 3}]})
    save(v / "decisions.json", {"subject": "fixturevak", "decisions": [
        {"id": "fixturevak-001", "status": "open"}, {"id": "fixturevak-002", "status": "answered"}]})
    save(v / "examenbank/tia/vwo-2030-tv1.json", {
        "exam": "vwo-2030-tv1", "source": "booklet_tia_fixture.xlsx", "imported_at": "2026-11-29",
        "vragen": [{"vraag": 1, "max": 2, "p": 0.31, "rit": None, "rir": 0.4}, {"vraag": 2, "max": 1, "p": 0.8}]})
    pv = {1: 0.31, 2: 0.8}
    card = lambda n, g, m, st="actief": {
        "vraag": n, "points": 2 if n != 2 else 1, "group_ids": [g], "criteria": [g + "-a"], "p_value": pv.get(n), "mechanism": m,
        "move": "De leerling moet eerst de grondslag bepalen.", "skeleton": "Gegeven: een bedrag inclusief btw. Gevraagd: de afschrijving.",
        "why_hard": "Een zwakke leerling rekent met het bedrag inclusief btw.", "status": st}
    save(v / "examenbank/mechanismen/vwo-2030-tv1.json", {
        "exam": "vwo-2030-tv1", "in_bank": True, "source": "fixture", "cards": [card(1, "G1.1-01", "grondslag kiezen"),
                                                                              card(2, "G2.1-01", "tijdsafbakening", "randgeval")],
        "skipped": [3], "proposed_mechanisms": [], "notes": None})
    sp = lambda q, s_, pts, crit: {"scorepunt_id": f"vwo-2030-tv1-q{q}-s{s_}", "question_number": q, "points": pts, "criterion_id": crit}
    save(v / "examenbank/links/vwo-2030-tv1.json", {"exam_id": "vwo-2030-tv1", "criteria_run": "crit-run-1", "run_id": "fx",
        "scorepunten": [sp(1, 1, 1, "G1.1-01-a"), sp(1, 2, 1, None), sp(2, 1, 1, "G2.1-01-a"), sp(3, 1, 1, None)]})
    save(v / "examenbank/mechanismen/vwo-2031-tv2.json", {
        "exam": "vwo-2031-tv2", "in_bank": False, "source": "fixture", "cards": [card(4, "G2.1-01", "terugredeneren vanuit een uitkomst")],
        "skipped": [], "proposed_mechanisms": [], "notes": None})
    return subj


BODY = {"group_id": "G1.1-01", "criteria": ["G1.1-01-a"], "misconception": "De leerling schrijft af over het bedrag inclusief btw.",
        "typical_wrong_answer": "(prijs incl. btw − restwaarde) / n", "catching_question": "Bereken-vraag met een factuur inclusief btw en installatiekosten.",
        "sources": [{"kind": "docent", "ref": "focus G1.1-01"}], "evidence_strength": "sterk"}


def review(tmp, name, entries, proposals_file=None):
    p = tmp / "reviews_in" / name
    save(p, {"subject": "fixturevak", "reviewed_at": "2026-11-29", "occasion": "fixture", "run_id": "run-fx",
             "proposals_file": str(proposals_file) if proposals_file else None, "read_back": True, "entries": entries})
    return str(p)


def main():
    tmp = Path(tempfile.mkdtemp())
    try:
        subj = subject(tmp)
        S = ["--subjects", str(subj)]
        kdir = subj / "fixturevak/kennis"
        print("# step 1 — kennis.py")
        run("validate the real bedrijfseconomie knowledge", K, "validate", "bedrijfseconomie")
        run("validate an empty fixture subject", K, "validate", "fixturevak", *S)

        # proposals as a proposer would write them (one retire proposal comes later)
        props = tmp / "run-fx/30_kennis.proposals.json"
        save(props, {"subject": "fixturevak", "run_id": "run-fx", "proposals": [
            {"proposal_id": "P1", **BODY},
            {"proposal_id": "P2", **{**BODY, "misconception": "De leerling telt de sloopkosten bij de restwaarde op."}},
            {"proposal_id": "P3", **{**BODY, "group_id": "G2.1-01", "criteria": ["G2.1-01-a"],
                                     "misconception": "De leerling berekent de btw als 21 % van het bedrag inclusief btw."}}]})
        r1 = review(tmp, "r1.json", [
            {"action": "approve", "proposal_id": "P1", "note": "goed"},
            {"action": "reject", "proposal_id": "P2", "note": "komt niet voor"},
            {"action": "edit", "proposal_id": "P3", "changes": {"evidence_strength": "matig"}},
            {"action": "add", "card": {**BODY, "misconception": "De leerling schrijft het eerste jaar een vol jaar af.",
                                       "sources": [{"kind": "docent", "ref": "pauze K fixture"}]}, "note": "eigen kaartje"}],
            proposals_file=props)
        run("review r1: approve, reject, edit a proposal, add a teacher card", K, "review", "fixturevak", r1, *S)
        cards = {c["card_id"]: c for c in load(kdir / "misconcepten.json")["cards"]}
        check("ids per group: G1.1-01-m1 (P1), -m2 (P2 afgewezen), -m3 (teacher), G2.1-01-m1 (P3)",
              sorted(cards) == ["G1.1-01-m1", "G1.1-01-m2", "G1.1-01-m3", "G2.1-01-m1"])
        check("statuses", [cards[c]["status"] for c in sorted(cards)] == ["goedgekeurd", "afgewezen", "goedgekeurd", "goedgekeurd"])
        check("edit applied and review recorded", cards["G2.1-01-m1"]["evidence_strength"] == "matig"
              and cards["G1.1-01-m1"]["review"] == "r1.json" and cards["G1.1-01-m3"]["proposed_in"] == "run-fx")
        check("criteria_version from the register", load(kdir / "misconcepten.json")["criteria_version"] == "crit-run-1")
        check("review file kept in kennis/reviews/", (kdir / "reviews/r1.json").exists())
        run("the same review again is refused", K, "review", "fixturevak", r1, *S, expect_fail=True)
        before = (kdir / "misconcepten.json").read_bytes()
        r2 = review(tmp, "r2.json", [{"action": "retire", "card_id": "G1.1-01-m1"},
                                     {"action": "approve", "card_id": "G1.1-01-m2"}])
        run("approving an afgewezen card refuses the whole review", K, "review", "fixturevak", r2, *S, expect_fail=True)
        check("nothing written after a refused review", (kdir / "misconcepten.json").read_bytes() == before)
        r3 = review(tmp, "r3.json", [{"action": "edit", "card_id": "G1.1-01-m1",
                                      "changes": {"typical_wrong_answer": "(prijs incl. btw − restwaarde) / n, of zonder installatiekosten"}},
                                     {"action": "retire", "card_id": "G1.1-01-m3", "note": "dubbel"}])
        run("review r3: edit an approved card, retire one", K, "review", "fixturevak", r3, *S)
        cards = {c["card_id"]: c for c in load(kdir / "misconcepten.json")["cards"]}
        check("edit of an approved card: new id G1.1-01-m4, old one vervallen with replaced_by",
              cards["G1.1-01-m4"]["replaces"] == "G1.1-01-m1" and cards["G1.1-01-m1"]["status"] == "vervallen"
              and cards["G1.1-01-m1"]["replaced_by"] == "G1.1-01-m4" and cards["G1.1-01-m4"]["status"] == "goedgekeurd")
        check("retired card vervallen", cards["G1.1-01-m3"]["status"] == "vervallen")
        props2 = tmp / "run-fx2/30_kennis.proposals.json"
        save(props2, {"subject": "fixturevak", "run_id": "run-fx2", "proposals": [
            {"proposal_id": "P1", **{**BODY, "group_id": "G2.1-01", "criteria": ["G2.1-01-a"]}, "retire": "G2.1-01-m1",
             "misconception": "Wordt al gevangen door een ander kaartje."}]})
        r4 = review(tmp, "r4.json", [{"action": "approve", "proposal_id": "P1"}], proposals_file=props2)
        run("approving a retire proposal", K, "review", "fixturevak", r4, *S)
        check("retire proposal sets vervallen", {c["card_id"]: c for c in load(kdir / "misconcepten.json")["cards"]}["G2.1-01-m1"]["status"] == "vervallen")
        run("validate after the reviews (KN6 warns: no merge yet)", K, "validate", "fixturevak", *S)
        check("KN6 stale/missing merge warned", "KN6" in run.last)
        check("KN8 info for the exam outside the register", "KN8" in run.last and "vwo-2031-tv2" in run.last)

        run("merge", K, "merge", "fixturevak", *S)
        m = load(kdir / "mechanismen.json")
        c1 = next(c for c in m["cards"] if c["exam"] == "vwo-2030-tv1" and c["vraag"] == 1)
        check("merge takes p and rir from the TIA", c1["p_value"] == 0.31 and c1["rir"] == 0.4)
        check("merge flags in_bank and tia per exam", m["exams"] == [
            {"exam": "vwo-2030-tv1", "n_cards": 2, "in_bank": True, "tia": True},
            {"exam": "vwo-2031-tv2", "n_cards": 1, "in_bank": False, "tia": False}])
        run("validate after merge", K, "validate", "fixturevak", *S)

        # broken copies
        def broken(mut):
            b = tmp / f"subjects_{mut.__name__}"
            if b.exists(): shutil.rmtree(b)
            shutil.copytree(subj, b)
            mut(b / "fixturevak")
            return ["--subjects", str(b)]

        def wrong_criterion(v):
            d = load(v / "kennis/misconcepten.json"); d["cards"][0]["criteria"] = ["G2.1-01-a"]; save(v / "kennis/misconcepten.json", d)

        def unknown_mechanism(v):
            d = load(v / "examenbank/mechanismen/vwo-2030-tv1.json"); d["cards"][0]["mechanism"] = "slim rekenen"
            save(v / "examenbank/mechanismen/vwo-2030-tv1.json", d)

        def wrong_p(v):
            d = load(v / "examenbank/mechanismen/vwo-2030-tv1.json"); d["cards"][0]["p_value"] = 0.55
            save(v / "examenbank/mechanismen/vwo-2030-tv1.json", d)

        def status_by_hand(v):
            d = load(v / "kennis/misconcepten.json"); d["cards"].append({**d["cards"][0], "card_id": "G1.1-01-m9",
                                                                         "reviewed_at": None, "status": "goedgekeurd"})
            save(v / "kennis/misconcepten.json", d)

        run("KN2: a criterion of another group", K, "validate", "fixturevak", *broken(wrong_criterion), expect_fail=True)
        check("KN2 reported", "KN2" in run.last)
        run("KN5: mechanism outside the vocabulary", K, "validate", "fixturevak", *broken(unknown_mechanism), expect_fail=True)
        check("KN5 reported", "KN5" in run.last and "slim rekenen" in run.last)
        run("KN7: p_value differs from the TIA", K, "validate", "fixturevak", *broken(wrong_p), expect_fail=True)
        check("KN7 reported", "KN7" in run.last)
        run("KN2: approved without reviewed_at (status set by hand)", K, "validate", "fixturevak", *broken(status_by_hand), expect_fail=True)
        texts = tmp / "text"
        texts.mkdir()
        (texts / "vwo-2030-tv1-q1.txt").write_text(
            "Een zwakke leerling rekent met het bedrag inclusief btw en vergeet de installatiekosten bij de aanschaf.", encoding="utf-8")
        run("KN3: a card text shares an 8-word run with an exam text", K, "validate", "fixturevak", *S, "--texts", str(texts), expect_fail=True)
        check("KN3 names the text file", "KN3" in run.last and "vwo-2030-tv1-q1.txt" in run.last)

        new = tmp / "mech_new.json"
        save(new, [{"name": "rekenen met een tussenstand", "description": "De leerling moet een tussenstand zelf afleiden.",
                    "example_skeleton": "Gegeven: begin- en eindstand. Gevraagd: de tussenstand."}])
        run("mechanism-add against an open decision is refused", K, "mechanism-add", "fixturevak", "fixturevak-001", str(new), *S, expect_fail=True)
        clash = tmp / "mech_clash.json"
        save(clash, [{"name": "grondslag kiezen", "description": "dubbel met de basislijst", "example_skeleton": "Gegeven: …. Gevraagd: …."}])
        run("mechanism-add of a base name is refused", K, "mechanism-add", "fixturevak", "fixturevak-002", str(clash), *S, expect_fail=True)
        run("mechanism-add against an answered decision", K, "mechanism-add", "fixturevak", "fixturevak-002", str(new), *S)
        run("vocabulary lists the subject mechanism", K, "vocabulary", "fixturevak", *S)
        check("subject layer listed", "rekenen met een tussenstand   [fixturevak]" in run.last)
        def uses_new(v):
            d = load(v / "examenbank/mechanismen/vwo-2030-tv1.json"); d["cards"][0]["mechanism"] = "rekenen met een tussenstand"
            save(v / "examenbank/mechanismen/vwo-2030-tv1.json", d)
        b = broken(uses_new)
        run("a card may use the new subject mechanism (merge first)", K, "merge", "fixturevak", *b)
        run("… and validates", K, "validate", "fixturevak", *b)

        run("report (subject)", K, "report", "fixturevak", *S)
        md = (kdir / "output/kennis-kaartjes.md").read_text(encoding="utf-8")
        check("report lists approved cards and skips randgeval mechanisms",
              "G1.1-01-m4" in md and "Afgewezen of vervallen" in md and "| vwo-2030-tv1 | 1 | 0,31 |" in md and "| 2 |" not in md)
        save(tmp / "run-fx2/31_order.json", {"matrix": [{"group_id": "G2.1-01", "points": 3}]})
        run("report --run (scoped to the matrix, with proposals)", K, "report", "fixturevak", *S, "--run", str(tmp / "run-fx2"))
        rmd = (tmp / "run-fx2/output/kennis-kaartjes.md").read_text(encoding="utf-8")
        check("run report has only G2.1-01 and the retire proposal", "## G2.1-01" in rmd and "## G1.1-01" not in rmd
              and "laat G2.1-01-m1 vervallen" in rmd)

        print("# step 3 - kennis.py scope, check-proposals, set-focus (T1b, pause K)")
        R = tmp / "run-fx3"
        save(R / "31_order.json", {"level": "5vwo", "matrix": [
            {"group_id": "G1.1-01", "points": 4, "focus": "Leerlingen vergeten de installatiekosten.", "focus_card": None},
            {"group_id": "G2.1-01", "points": 3}]})
        run("scope: both groups need proposals", K, "scope", "fixturevak", str(R), *S)
        sc = {g["group_id"]: g for g in load(R / "30_kennis.json")["groups"]}
        check("G1.1-01: 1 approved card, focus without card -> propose",
              sc["G1.1-01"]["need"] == "propose" and len(sc["G1.1-01"]["cards"]) == 1
              and any("focus" in x for x in sc["G1.1-01"]["need_reasons"]))
        check("G2.1-01: 0 cards -> propose; rejected/vervallen listed for the proposer",
              sc["G2.1-01"]["need"] == "propose" and sc["G2.1-01"]["cards"] == [] and sc["G2.1-01"]["rejected"])
        check("pause_k true; mechanisms only actief (randgeval left out)", load(R / "30_kennis.json")["pause_k"]
              and [m["vraag"] for m in sc["G2.1-01"]["mechanisms"]] == [4])
        good = {"subject": "fixturevak", "run_id": "run-fx3", "proposals": [
            {"proposal_id": "P1", **{**BODY, "misconception": "Leerlingen vergeten de installatiekosten bij de aanschafwaarde."}, "for_focus": True},
            {"proposal_id": "P2", **{**BODY, "group_id": "G2.1-01", "criteria": ["G2.1-01-a"],
                                     "misconception": "De leerling trekt de btw op de inkopen niet af van de btw op de omzet."}}]}
        save(R / "30_kennis.proposals.json", good)
        run("check-proposals passes", K, "check-proposals", "fixturevak", str(R), *S)

        def bad_props(mut, label):
            d = json.loads(json.dumps(good)); mut(d); save(R / "30_kennis.proposals.json", d)
            run(label, K, "check-proposals", "fixturevak", str(R), *S, expect_fail=True)
        bad_props(lambda d: d["proposals"].append({"proposal_id": "P3", **{**BODY, "misconception": "De leerling telt de sloopkosten bij de restwaarde op."}}),
                  "KP4: a proposal repeats a rejected card")
        check("KP4 reported", "KP4" in run.last)
        bad_props(lambda d: d["proposals"][1].update({"for_focus": True}), "KP3: for_focus on a group without focus")
        bad_props(lambda d: d["proposals"][0].update({"for_focus": False}), "KP5: the focus has no for_focus proposal")
        bad_props(lambda d: d["proposals"][1].update({"criteria": ["G1.1-01-a"]}), "KP3: criterion of another group")
        bad_props(lambda d: d["proposals"][1].update({"retire": "G2.1-01-m1"}), "KP4: retire of a card that is not approved")
        save(R / "30_kennis.proposals.json", good)
        save(R / "31_order.backup.json", load(R / "31_order.json"))
        run("set-focus before the review: no approved focus card", K, "set-focus", "fixturevak", str(R), *S, expect_fail=True)
        rk = review(tmp, "rk.json", [{"action": "approve", "proposal_id": "P1"}, {"action": "approve", "proposal_id": "P2"}],
                    proposals_file=R / "30_kennis.proposals.json")
        d = load(rk); d["groups_reviewed"] = ["G1.1-01", "G2.1-01"]; d["run_id"] = "run-fx3"; save(rk, d)
        run("pause K review: approve both proposals", K, "review", "fixturevak", rk, *S)
        cards = {c["card_id"]: c for c in load(kdir / "misconcepten.json")["cards"]}
        check("cards remember their proposal", cards["G1.1-01-m5"].get("from_proposal") == "run-fx3:P1")
        rgs = load(kdir / "misconcepten.json")["reviewed_groups"]
        check("reviewed_groups records the exams seen", rgs["G1.1-01"]["exams_seen"] == ["vwo-2030-tv1"] and rgs["G1.1-01"]["review"] == "rk.json")
        run("set-focus", K, "set-focus", "fixturevak", str(R), *S)
        check("focus_card set in 31_order.json", load(R / "31_order.json")["matrix"][0]["focus_card"] == "G1.1-01-m5")
        run("scope after pause K", K, "scope", "fixturevak", str(R), *S)
        sc = {g["group_id"]: g for g in load(R / "30_kennis.json")["groups"]}
        check("G1.1-01 none (2 cards, no new exam); G2.1-01 still propose (1 card)",
              sc["G1.1-01"]["need"] == "none" and sc["G2.1-01"]["need"] == "propose")
        o = load(R / "31_order.json"); o["matrix"][0]["focus_card"] = "G2.1-01-m2"; save(R / "31_order.json", o)
        run("scope refuses a focus_card of another group", K, "scope", "fixturevak", str(R), *S, expect_fail=True)
        o["matrix"][0]["focus_card"] = "G1.1-01-m5"; o["level"] = "6vwo"; save(R / "31_order.json", o)
        r6 = review(tmp, "r6.json", [{"action": "add", "card": {**BODY, "misconception": "Alleen in 5 vwo: de leerling deelt door het verkeerde aantal jaren.",
                                                               "levels": ["5vwo"]}}])
        run("a level-bound teacher card", K, "review", "fixturevak", r6, *S)
        run("scope for 6vwo leaves the 5vwo card out", K, "scope", "fixturevak", str(R), *S)
        sc = {g["group_id"]: g for g in load(R / "30_kennis.json")["groups"]}
        check("level filter", all(c.get("levels") in (None, []) or "6vwo" in c["levels"] for c in sc["G1.1-01"]["cards"])
              and len(sc["G1.1-01"]["cards"]) == 2)
        r7 = review(tmp, "r7.json", [])
        run("an empty review without groups_reviewed is refused", K, "review", "fixturevak", r7, *S, expect_fail=True)

        print("# step 2 - tia_import.py, check_mechanisms.py (E8)")
        TI, CM = str(ROOT / "scripts/exam/tia_import.py"), str(ROOT / "scripts/exam/check_mechanisms.py")
        xlsx = tmp / "booklet_tia_fx.xlsx"
        make_xlsx(xlsx, "bedrijfseconomie", [("1#", 2, 0.42, 0.31), ("2", 1, 0.9, 0.12), ("03", 3, 0.25, 0.44)])
        tsubj = tmp / "subjects_tia"; shutil.copytree(subj, tsubj)
        (tsubj / "fixturevak").rename(tsubj / "bedrijfseconomie")
        T = ["--subjects", str(tsubj)]
        run("tia_import of a tijdvak-2 exam is refused", TI, "bedrijfseconomie", "vwo-2032-tv2", str(xlsx), *T, expect_fail=True)
        run("tia_import (header-based columns, Totaal rows only, bank points checked)", TI, "bedrijfseconomie", "vwo-2032-tv1", str(xlsx), "--source", "https://cito.example/tia.xlsx", *T)
        t = load(tsubj / "bedrijfseconomie/examenbank/tia/vwo-2032-tv1.json")
        check("vragen, p, rir, cito_label and stats read", [(v["vraag"], v["max"], v["p"], v["rir"], v["cito_label"]) for v in t["vragen"]]
              == [(1, 2, 0.42, 0.31, "1#"), (2, 1, 0.9, 0.12, "2"), (3, 3, 0.25, 0.44, "03")] and t["p_toets"] == 0.5 and t["n_kandidaten"] == 1234
              and t["vragen"][0]["rit"] is None and t["source"] == "https://cito.example/tia.xlsx")
        run("tia_import again: unchanged", TI, "bedrijfseconomie", "vwo-2032-tv1", str(xlsx), *T)
        make_xlsx(xlsx, "bedrijfseconomie", [("1", 2, 0.5, 0.3), ("2", 1, 0.9, 0.12), ("3", 3, 0.25, 0.44)])
        run("tia_import with other values refuses to overwrite", TI, "bedrijfseconomie", "vwo-2032-tv1", str(xlsx), *T, expect_fail=True)
        make_xlsx(xlsx, "bedrijfseconomie", [("1", 2, 0.5, 0.3), ("2", 2, 0.9, 0.12), ("3", 3, 0.25, 0.44)])
        run("tia_import with a max score that differs from the bank is refused", TI, "bedrijfseconomie", "vwo-2034-tv1", str(xlsx), *T, expect_fail=False)
        ts2 = tmp / "subjects_tia2"; shutil.copytree(tsubj, ts2)
        lab = ts2 / "bedrijfseconomie/examenbank/labels/vwo-2032-tv1.json"
        run("tia_import: max score differs from the bank -> refused", TI, "bedrijfseconomie", "vwo-2032-tv1", str(xlsx), "--subjects", str(ts2), expect_fail=True)
        check("refusal names v2", "v2: TIA max 2, bank 1" in run.last)
        run("... --force overrides and warns", TI, "bedrijfseconomie", "vwo-2032-tv1", str(xlsx), "--subjects", str(ts2), "--force")
        check("--force warns", "WARN" in run.last)
        make_xlsx(xlsx, "economie", [("1", 2, 0.5, 0.3)])
        run("tia_import of another subject's file is refused", TI, "bedrijfseconomie", "vwo-2033-tv1", str(xlsx), *T, expect_fail=True)

        texts2 = tmp / "text2"; texts2.mkdir()
        (texts2 / "vwo-2030-tv1-q1.txt").write_text("Bereken de afschrijvingskosten van de machine over het eerste jaar van gebruik.", encoding="utf-8")
        run("check_mechanisms passes on the fixture exam", CM, "fixturevak", "vwo-2030-tv1", "--texts", str(texts2), *S)

        def cm_broken(name, mut):
            d = load(kdir.parent / "examenbank/mechanismen/vwo-2030-tv1.json"); mut(d)
            f = tmp / f"cm_{name}.json"; save(f, d); return ["--file", str(f)]

        def no_card(d): d["cards"] = [c for c in d["cards"] if c["vraag"] != 2]
        run("MC2: a linked vraag without a card", CM, "fixturevak", "vwo-2030-tv1", *cm_broken("mc2", no_card), *S, expect_fail=True)
        check("MC2 names v2", "MC2" in run.last and "v2 tests a criterion" in run.last)

        def nieuw(d): d["cards"][0]["mechanism"] = "NIEUW"
        run("MC3: NIEUW without a proposal", CM, "fixturevak", "vwo-2030-tv1", *cm_broken("mc3", nieuw), *S, expect_fail=True)

        def nieuw_ok(d):
            d["cards"][0].update({"mechanism": "NIEUW", "mechanism_detail": "een verhouding omkeren"})
            d["proposed_mechanisms"] = [{"name": "een verhouding omkeren", "description": "x" * 12, "example_skeleton": "y" * 12, "vragen": [1]}]
        run("MC3: NIEUW with a proposal is fine", CM, "fixturevak", "vwo-2030-tv1", *cm_broken("mc3ok", nieuw_ok), *S)

        def leak(d): d["cards"][0]["skeleton"] = "Bereken de afschrijvingskosten van de machine over het eerste jaar."
        run("MC4: skeleton copies the exam text", CM, "fixturevak", "vwo-2030-tv1", *cm_broken("mc4", leak), "--texts", str(texts2), *S, expect_fail=True)

        def p_off(d): d["cards"][0]["p_value"] = None
        run("MC5: p_value missing although the TIA has it", CM, "fixturevak", "vwo-2030-tv1", *cm_broken("mc5", p_off), *S, expect_fail=True)

        def crit_off(d): d["cards"][0]["criteria"] = ["G2.1-01-a"]
        run("MC5: criterion outside the card's groups", CM, "fixturevak", "vwo-2030-tv1", *cm_broken("mc5b", crit_off), *S, expect_fail=True)
        run("check_mechanisms on a tijdvak-2 exam without links: scope info, p must be null", CM, "fixturevak", "vwo-2031-tv2", *S)
        check("no-links info", "scope not checked" in run.last)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n_ok = sum(RESULTS)
    print(f"\n{n_ok}/{len(RESULTS)} checks passed")
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
