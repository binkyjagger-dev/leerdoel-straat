#!/usr/bin/env python3
"""Import Cito's toets- en itemanalyse (TIA) of one exam into the bank (specs/38 D4, §4 step 1).

Usage:
  tia_import.py <subject> <exam_id> <booklet_tia.xlsx> [--source <url>] [--subjects <dir>] [--force]
        -> subjects/<subject>/examenbank/tia/<exam_id>.json (schema tia)

The teacher downloads the Excel 'Booklet Tia' from cito.nl (centrale examens vo > voor docenten > examengegevens >
<level> <year> tijdvak 1). Values come from sheet item_info, rows categorie 'Totaal' / soort 'Alle kandidaten';
the exam statistics from sheet toets_info, same row selection. p = column 'p-waarde' as Cito rounds it (a
proportion); Cito publishes the Rir only ('rir-waarde'), so `rit` stays null. A '#' after Cito's question
number is kept in `cito_label`. Columns are found by their header, not their position.
Refuses when the file has a different subject (vaknaam), when the question numbers do not match the exam units in
the bank (labels/ or links/ of a registered exam: same numbers and max scores) unless --force, and never overwrites a
file with other values unless --force.
"""
from __future__ import annotations

import re
import sys
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE.parent))
from common import ROOT, load_json, save_json, validate_schema  # noqa: E402


def read_sheet(wb, name: str) -> list[dict]:
    ws = wb[name]
    try:
        ws.reset_dimensions()  # Cito's files carry a wrong dimension record
    except AttributeError:
        pass
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return []
    # Cito writes "max. score" in some years and "max.score" in others: one spelling, with ". "
    head = [re.sub(r"\.\s*", ". ", str(h).strip().lower()) if h is not None else "" for h in rows[0]]
    return [dict(zip(head, r)) for r in rows[1:] if r and any(c is not None for c in r)]


def totaal(rows: list[dict]) -> list[dict]:
    return [r for r in rows if str(r.get("categorie", "")).strip() == "Totaal"
            and str(r.get("soort", "")).strip() == "Alle kandidaten"]


def num(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return v
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


def parse(xlsx: Path) -> tuple[dict, list[dict], str]:
    import openpyxl  # read-only: Cito's files reference a drawing that is not in the archive
    wb = openpyxl.load_workbook(xlsx, read_only=True, data_only=True)
    info = totaal(read_sheet(wb, "toets_info"))
    items = totaal(read_sheet(wb, "item_info"))
    if not items:
        sys.exit(f"[tia_import] {xlsx.name}: no item_info rows with categorie Totaal / soort Alle kandidaten")
    t = info[0] if info else {}
    vak = str((t or items[0]).get("vaknaam", "")).strip()
    vragen = []
    for r in items:
        label = str(r.get("vraagnummer", "")).strip()
        m = re.match(r"^0*([0-9]+)", label)
        if not m:
            sys.exit(f"[tia_import] {xlsx.name}: cannot read question number {label!r}")
        p = num(r.get("p-waarde"))
        vragen.append({"vraag": int(m.group(1)), "max": int(num(r.get("max. score")) or 0), "p": p,
                       "rit": num(r.get("rit-waarde")), "rir": num(r.get("rir-waarde")),
                       "gem_score": num(r.get("gem. score")), "perc_missing": num(r.get("perc. missing")),
                       "cito_label": label})
    vragen.sort(key=lambda v: v["vraag"])
    stats = {"ne_code": str(t.get("ne-code")) if t.get("ne-code") is not None else None,
             "n_kandidaten": int(num(t.get("aantal kandidaten"))) if num(t.get("aantal kandidaten")) is not None else None,
             "max_score": int(num(t.get("max. score"))) if num(t.get("max. score")) is not None else None,
             "p_toets": num(t.get("p-waarde")), "betrouwbaarheid": num(t.get("betrouwbaarheid"))}
    return stats, vragen, vak


def exam_points(bank: Path, exam: str) -> dict[int, int] | None:
    """question number -> max points from the bank (labels/, else the sum of the links' scorepunten);
    None when the exam is not registered."""
    reg = load_json(bank / "register.json") if (bank / "register.json").exists() else {"exams": []}
    if not any(x["exam_id"] == exam for x in reg.get("exams", [])):
        return None
    lab = bank / "labels" / f"{exam}.json"
    if lab.exists():
        return {q["question_number"]: q["points"] for q in load_json(lab)["questions"]}
    lp = bank / "links" / f"{exam}.json"
    if not lp.exists():
        return None
    out: dict[int, int] = {}
    for sp in load_json(lp)["scorepunten"]:
        out[sp["question_number"]] = out.get(sp["question_number"], 0) + sp["points"]
    return out


def main(argv: list[str]) -> None:
    if len(argv) < 4:
        print(__doc__)
        sys.exit(2)
    subject, exam, xlsx = argv[1], argv[2], Path(argv[3])
    rest = argv[4:]
    opt = lambda f: rest[rest.index(f) + 1] if f in rest else None  # noqa: E731
    force = "--force" in rest
    subjects = Path(opt("--subjects")) if opt("--subjects") else ROOT / "subjects"
    bank = subjects / subject / "examenbank"
    if not re.fullmatch(r"[a-z]+-[0-9]{4}-tv1", exam):
        sys.exit(f"[tia_import] {exam}: Cito publishes a TIA for tijdvak 1 only (exam id <level>-<year>-tv1)")
    stats, vragen, vak = parse(xlsx)
    if vak and vak.lower().replace(" ", "") != subject.lower().replace("-", "").replace(" ", ""):
        sys.exit(f"[tia_import] {xlsx.name} is for '{vak}', not {subject}")
    pts = exam_points(bank, exam)
    problems = []
    if pts:
        got = {v["vraag"]: v["max"] for v in vragen}
        if set(got) != set(pts):
            problems.append(f"question numbers differ from the bank: TIA {sorted(set(got) - set(pts))} extra, "
                            f"bank {sorted(set(pts) - set(got))} extra")
        for n in sorted(set(got) & set(pts)):
            if got[n] != pts[n]:
                problems.append(f"v{n}: TIA max {got[n]}, bank {pts[n]} points")
    if problems and not force:
        sys.exit("[tia_import] refusing (use --force when the bank is wrong):\n  " + "\n  ".join(problems))
    doc = {"exam": exam, "source": opt("--source") or xlsx.name,
           "imported_at": datetime.now(timezone.utc).strftime("%Y-%m-%d"), **stats, "vragen": vragen}
    errs = validate_schema(doc, "tia.schema.json")
    if errs:
        sys.exit("[tia_import] invalid result:\n  " + "\n  ".join(errs[:10]))
    out = bank / "tia" / f"{exam}.json"
    if out.exists() and not force:
        old = load_json(out)
        if old.get("vragen") != vragen:
            sys.exit(f"[tia_import] {out} exists with other values; use --force to replace it")
        print(f"[tia_import] {exam}: unchanged ({len(vragen)} vragen)")
        return
    save_json(out, doc)
    bank_note = "checked against the bank" if pts else "exam not in the bank: numbers not checked"
    print(f"[tia_import] {exam}: {len(vragen)} vragen, p toets {stats['p_toets']}, {bank_note} -> {out}")
    for p in problems:
        print(f"  WARN {p}")


if __name__ == "__main__":
    main(sys.argv)
