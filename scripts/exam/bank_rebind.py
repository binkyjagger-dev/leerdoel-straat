#!/usr/bin/env python3
"""Rebind the exam bank to a revision run of its criteria (specs/23 §6).

Usage:
  bank_rebind.py prepare <subject> --to <revision_run_id> <run_dir> [--top 5]
      checks that the revision run's base_run is the bank's criteria_run; writes run.json, 20_criteria.json,
      20_source_units.json, the units + text/ of every bank exam, 22_candidates.json (all exams),
      rebind_scope.json (scorepunten to re-judge, with reason) and 21_exam_units.json cut to the opgaven
      that hold a scope scorepunt (the full set stays in 21_exam_units.all.json)
  bank_rebind.py apply <run_dir>
      copies the bank to examenbank.<old criteria_run>/, takes the new link for every scope scorepunt from
      24_mappings.json and keeps every other link; moves criteria_run in register, links and labels files;
      replaces criteria.json / source_units.json; mechanism cards of re-judged vragen take the vraag's new
      primary criteria (RB3). RB1 exam sums, RB2 linked ids exist.
"""
from __future__ import annotations

import datetime
import json
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ecommon import ROOT, Report, load_json  # noqa: E402

sys.path.insert(0, str(ROOT / "scripts"))
from common import save_json  # noqa: E402

LINK_FIELDS = ["criterion_id", "group_id", "also_touches", "bloom", "bloom_verb", "quote", "confidence", "verifier", "note"]


def _bank(subject: str) -> Path:
    return ROOT / "subjects" / subject / "examenbank"


def _crit_status(rev: Path) -> dict[str, str]:
    """criterion id -> changed | new | retired, from the revision run."""
    st: dict[str, str] = {}
    for m in load_json(rev / "05_revision_meaning.json")["criteria"]:
        if m["meaning"] in ("changed", "new"):
            st[m["criterion_id"]] = m["meaning"]
    fb = rev / "00_feedback.json"
    if fb.exists():
        for it in load_json(fb)["items"]:
            for r in it.get("retire", []):
                st[r] = "retired"
    return st


def prepare(argv: list[str]) -> None:
    subject = argv[2]
    to = argv[argv.index("--to") + 1]
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 5
    rest = [a for i, a in enumerate(argv[3:], 3) if not a.startswith("--") and argv[i - 1] not in ("--to", "--top")]
    run_dir = Path(rest[0])
    bank = _bank(subject)
    reg = load_json(bank / "register.json")
    rev = ROOT / "runs" / to
    rrun = load_json(rev / "run.json")
    if rrun.get("mode") != "revision":
        sys.exit(f"[rebind] {to} is not a revision run (mode {rrun.get('mode')!r}); use /examen --rebuild")
    if rrun.get("base_run") != reg["criteria_run"]:
        sys.exit(f"[rebind] {to} revises {rrun.get('base_run')}, the bank is bound to {reg['criteria_run']}")
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "text").mkdir(exist_ok=True)
    shutil.copy2(rev / "04_groups_student.json", run_dir / "20_criteria.json")
    shutil.copy2(rev / "01_source_units.json", run_dir / "20_source_units.json")

    # units + text of every bank exam, from the runs that added them
    exams, units, seen_runs = [], [], set()
    want = {e["exam_id"] for e in reg["exams"]}
    for e in reg["exams"]:
        seen_runs.add(e["added_by_run"])
    for rid in sorted(seen_runs):
        src = ROOT / "runs" / rid
        u = load_json(src / "21_exam_units.json")
        exams += [x for x in u["exams"] if x["exam_id"] in want]
        units += [x for x in u["units"] if x["exam_id"] in want]
        for f in (src / "text").glob("*.txt"):
            if any(f.name.startswith(eid) for eid in want):
                shutil.copy2(f, run_dir / "text" / f.name)
    got = {x["exam_id"] for x in exams}
    if got != want:
        sys.exit(f"[rebind] units missing for {sorted(want - got)}")
    all_units = {"run_id": run_dir.name, "exams": exams, "units": units, "parse_issues": []}
    save_json(run_dir / "21_exam_units.all.json", all_units)
    save_json(run_dir / "21_exam_units.json", all_units)
    save_json(run_dir / "run.json", {
        "run_id": run_dir.name, "subject": subject, "criteria_run": to, "rebind_from": reg["criteria_run"],
        "exams": sorted(want), "judge_batch": 6, "max_repair_rounds": 1, "status": "running",
        "started_at": datetime.datetime.now().astimezone().isoformat(timespec="seconds")})
    py = sys.executable
    subprocess.run([py, str(ROOT / "scripts" / "exam" / "exam_candidates.py"), str(run_dir)], check=True)
    subprocess.run([py, str(ROOT / "scripts" / "decisions.py"), "snapshot", subject, str(run_dir)], check=True)

    status = _crit_status(rev)
    new = {c for c, s in status.items() if s == "new"}
    hit = {c for c, s in status.items() if s in ("changed", "retired")}
    scope: dict[str, list[str]] = {}
    for f in sorted((bank / "links").glob("*.json")):
        lf = load_json(f)
        if "scorepunten" not in lf:
            continue
        for sp in lf["scorepunten"]:
            ids = [sp.get("criterion_id")] + list(sp.get("also_touches") or [])
            for c in ids:
                if c in hit:
                    scope.setdefault(sp["scorepunt_id"], []).append(f"RB-a {c} {status[c]}")
    for row in load_json(run_dir / "22_candidates.json")["per_scorepunt"]:
        for rank, c in enumerate(row["candidates"][:top], 1):
            if c["criterion_id"] in new:
                scope.setdefault(row["scorepunt_id"], []).append(f"RB-b {c['criterion_id']} new, rank {rank}")
    by_id = {u["unit_id"]: u for u in units}
    qs = {by_id[s]["question_id"] for s in scope}
    for u in units:
        if u["kind"] == "scorepunt" and u["question_id"] in qs and u["unit_id"] not in scope:
            scope[u["unit_id"]] = [f"RB-c same question {u['question_id']}"]
    opgaven = sorted({by_id[by_id[s]["question_id"]]["opgave_id"] for s in scope})
    keep = set(opgaven)
    cut = [u for u in units if (u["unit_id"] in keep) or (u["kind"] == "question" and u["opgave_id"] in keep)
           or (u["kind"] == "scorepunt" and by_id[u["question_id"]]["opgave_id"] in keep)]
    cut_exams = sorted({u["exam_id"] for u in cut})
    save_json(run_dir / "21_exam_units.json",
              {"run_id": run_dir.name, "exams": [e for e in exams if e["exam_id"] in cut_exams], "units": cut,
               "parse_issues": []})
    save_json(run_dir / "rebind_scope.json", {
        "revision_run": to, "base_run": reg["criteria_run"], "top": top,
        "criteria": status,
        "scorepunten": [{"scorepunt_id": s, "opgave_id": by_id[by_id[s]["question_id"]]["opgave_id"], "reasons": r}
                        for s, r in sorted(scope.items())],
        "opgaven": opgaven})
    # candidates file cut to the same opgaven, so judges and merge see only these
    cand = load_json(run_dir / "22_candidates.json")
    save_json(run_dir / "22_candidates.all.json", cand)
    save_json(run_dir / "22_candidates.json",
              {"per_scorepunt": [r for r in cand["per_scorepunt"] if r["opgave_id"] in keep]})
    print(f"[rebind] {len(scope)} scorepunten in {len(opgaven)} opgaven ({len(cut_exams)} exams) to re-judge: "
          f"{sum(1 for r in scope.values() if any(x.startswith('RB-a') for x in r))} RB-a, "
          f"{sum(1 for r in scope.values() if any(x.startswith('RB-b') for x in r))} RB-b, "
          f"{sum(1 for r in scope.values() if r[0].startswith('RB-c'))} RB-c -> {run_dir / 'rebind_scope.json'}")


def apply(argv: list[str]) -> None:
    run_dir = Path(argv[2])
    rep = Report("bank_rebind")
    run = load_json(run_dir / "run.json")
    subject, new_run, old_run = run["subject"], run["criteria_run"], run["rebind_from"]
    bank = _bank(subject)
    reg = load_json(bank / "register.json")
    if reg["criteria_run"] != old_run:
        rep.fail("RB0", f"bank is bound to {reg['criteria_run']}, this rebind starts from {old_run}")
        rep.print_and_exit()
    scope = {s["scorepunt_id"] for s in load_json(run_dir / "rebind_scope.json")["scorepunten"]}
    links = {l["scorepunt_id"]: l for l in load_json(run_dir / "24_mappings.json")["links"]}
    missing = scope - set(links)
    if missing:
        rep.fail("RB0", f"no new link for scope scorepunten {sorted(missing)[:5]}")
        rep.print_and_exit()
    crit_ids = {c["criterion_id"] for g in load_json(run_dir / "20_criteria.json")["groups"] for c in g["criteria"]}
    max_score = {e["exam_id"]: e["max_score"] for e in reg["exams"]}

    pending, changed = {}, []
    for f in sorted((bank / "links").glob("*.json")):
        lf = load_json(f)
        if "scorepunten" not in lf or lf["exam_id"] + ".json" != f.name:
            continue  # dated backups
        for sp in lf["scorepunten"]:
            if sp["scorepunt_id"] in scope:
                n = links[sp["scorepunt_id"]]
                before = (sp.get("criterion_id"), tuple(sp.get("also_touches") or []), sp.get("bloom"))
                for k in LINK_FIELDS:
                    sp[k] = n.get(k)
                sp["note"] = ((n.get("note") or "") + f" [rebind {run_dir.name}]").strip()
                after = (sp.get("criterion_id"), tuple(sp.get("also_touches") or []), sp.get("bloom"))
                if before != after:
                    changed.append((sp["scorepunt_id"], before, after))
            for c in [sp.get("criterion_id")] + list(sp.get("also_touches") or []):
                if c and c not in crit_ids:
                    rep.fail("RB2", f"{sp['scorepunt_id']}: {c} does not exist in {new_run}")
        total = sum(sp["points"] for sp in lf["scorepunten"])
        if total != max_score.get(lf["exam_id"]):
            rep.fail("RB1", f"{lf['exam_id']}: scorepunten sum to {total}, max_score {max_score.get(lf['exam_id'])}")
        lf["criteria_run"] = new_run
        lf["rebind_run"] = run_dir.name
        pending[f.name] = lf
    if rep.failed:
        rep.print_and_exit()

    snap = bank.parent / f"examenbank.{old_run}"
    if snap.exists():
        rep.fail("RB0", f"{snap} already exists; a rebind from {old_run} was applied before")
        rep.print_and_exit()
    shutil.copytree(bank, snap)
    for name, lf in pending.items():
        save_json(bank / "links" / name, lf)
    for f in sorted((bank / "labels").glob("*.json")):
        d = load_json(f)
        if f.name != f"{d.get('exam_id')}.json":
            continue  # dated backups keep their history
        if d.get("criteria_run") == old_run:
            d["criteria_run"] = new_run
            save_json(f, d)
    # mechanism cards (E8) of re-judged vragen: criteria/group_ids follow the vraag's new primary links
    scope_q = {(sid.rsplit("-q", 1)[0], int(sid.rsplit("-q", 1)[1].split("-s")[0])) for sid in scope}
    n_cards = 0
    for f in sorted((bank / "mechanismen").glob("*.json")) if (bank / "mechanismen").exists() else []:
        d = load_json(f)
        lf = pending.get(f"{d['exam']}.json")
        if not lf:
            continue
        touched = False
        for c in d.get("cards", []):
            if (d["exam"], c["vraag"]) not in scope_q:
                continue
            crits = sorted({sp["criterion_id"] for sp in lf["scorepunten"]
                            if sp["question_number"] == c["vraag"] and sp.get("criterion_id")})
            if crits and crits != sorted(c["criteria"]):
                rep.info("RB3", f"{d['exam']} v{c['vraag']}: mechanism card criteria {c['criteria']} -> {crits}")
                c["criteria"] = crits
                c["group_ids"] = sorted({x.rsplit("-", 1)[0] for x in crits})
                touched = True
                n_cards += 1
        if touched:
            save_json(f, d)
    rep.info("RB3", f"{n_cards} mechanism cards follow the new links (run kennis.py merge)")
    shutil.copy2(run_dir / "20_criteria.json", bank / "criteria.json")
    shutil.copy2(run_dir / "20_source_units.json", bank / "source_units.json")
    reg["criteria_run"] = new_run
    reg["rebound_from"] = {"criteria_run": old_run, "run_id": run_dir.name,
                           "at": datetime.date.today().isoformat(), "snapshot": snap.name}
    save_json(bank / "register.json", reg)
    rep.info("RB", f"bank {bank.name} now bound to {new_run}; snapshot of {old_run} in {snap.name}")
    rep.info("RB", f"{len(scope)} scorepunten re-judged, {len(changed)} with a different link:")
    for sid, b, a in changed:
        rep.info("RB", f"  {sid}: {b[0]} {list(b[1])} [{b[2]}] -> {a[0]} {list(a[1])} [{a[2]}]")
    lines = [f"# Examenbank overgezet naar {new_run}", "",
             f"Van `{old_run}` (bewaard in `{snap.name}/`). Opnieuw beoordeeld: {len(scope)} scorepunten; "
             f"{len(changed)} kregen een andere koppeling.", "",
             "| Scorepunt | Was | Wordt |", "|---|---|---|"]
    for sid, b, a in changed:
        fmt = lambda x: f"{x[0] or 'geen criterium'}" + (f" (raakt ook {', '.join(x[1])})" if x[1] else "") + f" [{x[2]}]"
        lines.append(f"| {sid} | {fmt(b)} | {fmt(a)} |")
    (run_dir / "output").mkdir(exist_ok=True)
    (run_dir / "output" / "herkoppeling.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    rep.print_and_exit()


def main(argv: list[str]) -> None:
    if len(argv) < 3 or argv[1] not in ("prepare", "apply"):
        print(__doc__)
        sys.exit(2)
    prepare(argv) if argv[1] == "prepare" else apply(argv)


if __name__ == "__main__":
    main(sys.argv)
