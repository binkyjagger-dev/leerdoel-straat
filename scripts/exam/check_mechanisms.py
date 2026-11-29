#!/usr/bin/env python3
"""Check one exam's mechanism cards after the exam-mechanist (specs/38 §4 step 3, /examen E8).

Usage:
  check_mechanisms.py <subject> <exam_id> [--texts <dir>] [--file <cards.json>] [--subjects <dir>] [--base <vocabulary>]
        default file: subjects/<subject>/examenbank/mechanismen/<exam_id>.json; --texts: the run's text/ (exam text)

MC1 schema (mechanism_cards) and exam id · MC2 every in-scope vraag has a card or is skipped with a reason; a vraag is
in scope when one of its scorepunten links a criterion in B/links/<exam>.json (exam not in the bank → info, not
checked); no card for a vraag that does not exist, no vraag twice · MC3 mechanism in the vocabulary, or NIEUW with a
proposal · MC4 move/skeleton/why_hard/cv_signal share no 8-word run with the exam text · MC5 p_value equals the TIA
(B/tia/<exam>.json) when there is one; cards' group_ids/criteria exist in criteria.json and the criteria belong to
the groups.
"""
from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
sys.path.insert(0, str(_HERE.parent / "toets"))
from common import ROOT, Report, load_json, validate_schema  # noqa: E402
from kennis import Kennis, _overlaps, _shingle_index, vocabulary  # noqa: E402


def main(argv: list[str]) -> None:
    if len(argv) < 3:
        print(__doc__)
        sys.exit(2)
    subject, exam = argv[1], argv[2]
    rest = argv[3:]
    opt = lambda f: rest[rest.index(f) + 1] if f in rest else None  # noqa: E731
    k = Kennis(subject, Path(opt("--subjects")) if opt("--subjects") else None,
               Path(opt("--base")) if opt("--base") else None)
    path = Path(opt("--file")) if opt("--file") else k.mech_dir / f"{exam}.json"
    r = Report(f"check_mechanisms {exam}")
    if not path.exists():
        r.fail("MC1", f"{path} not found")
        r.print_and_exit()
    d = load_json(path)
    for e in validate_schema(d, "mechanism_cards.schema.json")[:15]:
        r.fail("MC1", e)
    if r.failed:
        r.print_and_exit()
    if d["exam"] != exam:
        r.fail("MC1", f"file is for {d['exam']}, not {exam}")

    cards = d["cards"]
    nums = Counter(c["vraag"] for c in cards)
    for n, c in nums.items():
        if c > 1:
            r.fail("MC2", f"v{n} has {c} cards")
    skipped = {s if isinstance(s, int) else s["vraag"] for s in d["skipped"]}
    for n in sorted(skipped & set(nums)):
        r.fail("MC2", f"v{n} has a card and is also skipped")
    lp = k.bank / "links" / f"{exam}.json"
    if lp.exists():
        sps = load_json(lp)["scorepunten"]
        all_q = {sp["question_number"] for sp in sps}
        in_scope = {sp["question_number"] for sp in sps if sp.get("criterion_id")}
        for n in sorted(in_scope - set(nums) - skipped):
            r.fail("MC2", f"v{n} tests a criterion (links) but has no card and is not skipped")
        for n in sorted(set(nums) - all_q):
            r.fail("MC2", f"card for v{n}, which is not a question of {exam}")
        for s in d["skipped"]:
            n = s if isinstance(s, int) else s["vraag"]
            if n in in_scope and isinstance(s, int):
                r.warn("MC2", f"v{n} tests a criterion but is skipped without a reason")
        r.info("MC2", f"{len(nums)} cards, {len(skipped)} skipped, {len(in_scope)} vragen with a criterion link")
    else:
        r.info("MC2", f"{exam} has no links in the bank: scope not checked ({len(nums)} cards, {len(skipped)} skipped)")

    voc = vocabulary(k)
    proposed = {p["name"] for p in d["proposed_mechanisms"]}
    for c in cards:
        w = f"v{c['vraag']}"
        if c["mechanism"] == "NIEUW":
            if not proposed:
                r.fail("MC3", f"{w}: NIEUW without a proposed mechanism")
            elif c.get("mechanism_detail") not in proposed:
                r.warn("MC3", f"{w}: NIEUW, but mechanism_detail does not name one of the proposals")
        elif c["mechanism"] not in voc:
            r.fail("MC3", f"{w}: mechanism '{c['mechanism']}' is not in the vocabulary (use a listed name or NIEUW)")
        for n in c.get("mechanism_also") or []:
            if n not in voc and n not in proposed:
                r.warn("MC3", f"{w}: mechanism_also '{n}' is not in the vocabulary")
    for p in sorted(proposed & set(voc)):
        r.fail("MC3", f"proposed mechanism '{p}' already exists in the vocabulary")

    texts = Path(opt("--texts")) if opt("--texts") else None
    if texts and texts.exists():
        own = [p for p in texts.glob(f"{exam}*.txt")]
        if not own:
            r.warn("MC4", f"no text files {exam}*.txt in {texts}")
        else:
            import tempfile, shutil
            tmp = Path(tempfile.mkdtemp())
            try:
                for p in own:
                    shutil.copy(p, tmp / p.name)
                idx, sh, tk = _shingle_index(tmp)
            finally:
                shutil.rmtree(tmp, ignore_errors=True)
            hits = 0
            for c in cards:
                for f in ("move", "skeleton", "why_hard", "cv_signal"):
                    if c.get(f):
                        src = _overlaps(c[f], idx, sh, tk)
                        if src:
                            hits += 1
                            r.fail("MC4", f"v{c['vraag']}.{f}: shares an 8-word run with {', '.join(src[:3])}")
            r.info("MC4", f"{len(own)} exam texts checked; {hits} overlaps")
    else:
        r.warn("MC4", "no --texts dir: overlap with the exam text not checked")

    tia = k.tia(exam)
    groups = k.criteria()
    if tia:
        tv = {v["vraag"]: v for v in tia["vragen"]}
        for c in cards:
            t = tv.get(c["vraag"])
            if t is None:
                r.fail("MC5", f"v{c['vraag']}: not in the TIA of {exam}")
            elif (c["p_value"] is None) != (t["p"] is None) or (
                    c["p_value"] is not None and abs(c["p_value"] - t["p"]) > 0.005):
                r.fail("MC5", f"v{c['vraag']}: p_value {c['p_value']} differs from the TIA ({t['p']})")
            if t is not None and t["max"] != c["points"]:
                r.fail("MC5", f"v{c['vraag']}: points {c['points']}, TIA max {t['max']}")
    else:
        for c in cards:
            if c["p_value"] is not None:
                r.fail("MC5", f"v{c['vraag']}: p_value {c['p_value']} without a TIA for {exam}")
        r.info("MC5", f"no TIA for {exam}: p-values must be null")
    for c in cards:
        for gid in c["group_ids"]:
            g = groups.get(gid)
            if groups and g is None:
                r.fail("MC5", f"v{c['vraag']}: group {gid} not in criteria.json")
        if groups:
            own = {x["criterion_id"] for gid in c["group_ids"] if gid in groups for x in groups[gid]["criteria"]}
            for crit in c["criteria"]:
                if crit not in own:
                    r.fail("MC5", f"v{c['vraag']}: criterion {crit} is not in its groups {c['group_ids']}")
    r.print_and_exit()


if __name__ == "__main__":
    main(sys.argv)
