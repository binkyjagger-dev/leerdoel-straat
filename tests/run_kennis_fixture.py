#!/usr/bin/env python3
"""Exercise the specs/38 knowledge scripts on a synthetic subject. Usage: python tests/run_kennis_fixture.py

Step 1: kennis.py — validate on an empty subject; review (approve/reject a voorstel, approve/edit a proposal, add a
teacher card, edit an approved card → new id + vervallen, retire, approve a retire-proposal), a review applied twice
and a review with a bad entry (both refused, nothing written); merge (p-values from the TIA); validate catching KN2
(criterion of another group), KN3 (8-word overlap with a text), KN5 (unknown mechanism), KN6 (stale merge), KN7 (p
differs from the TIA); mechanism-add (open decision refused, base clash refused, answered decision accepted, the new
name then valid); report (subject and --run scoped). The real subjects/ are only read: validate on bedrijfseconomie.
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
                                          "exams": [{"exam_id": "vwo-2030-tv1"}]})
    save(v / "decisions.json", {"subject": "fixturevak", "decisions": [
        {"id": "fixturevak-001", "status": "open"}, {"id": "fixturevak-002", "status": "answered"}]})
    save(v / "examenbank/tia/vwo-2030-tv1.json", {
        "exam": "vwo-2030-tv1", "source": "booklet_tia_fixture.xlsx", "imported_at": "2026-11-29",
        "vragen": [{"vraag": 1, "max": 2, "p": 0.31, "rit": None, "rir": 0.4}, {"vraag": 2, "max": 1, "p": 0.8}]})
    card = lambda n, g, m, st="actief": {
        "vraag": n, "points": 2, "group_ids": [g], "criteria": [g + "-a"], "p_value": None, "mechanism": m,
        "move": "De leerling moet eerst de grondslag bepalen.", "skeleton": "Gegeven: een bedrag inclusief btw. Gevraagd: de afschrijving.",
        "why_hard": "Een zwakke leerling rekent met het bedrag inclusief btw.", "status": st}
    save(v / "examenbank/mechanismen/vwo-2030-tv1.json", {
        "exam": "vwo-2030-tv1", "in_bank": True, "source": "fixture", "cards": [card(1, "G1.1-01", "grondslag kiezen"),
                                                                              card(2, "G2.1-01", "tijdsafbakening", "randgeval")],
        "skipped": [3], "proposed_mechanisms": [], "notes": None})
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
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    n_ok = sum(RESULTS)
    print(f"\n{n_ok}/{len(RESULTS)} checks passed")
    sys.exit(0 if n_ok == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
