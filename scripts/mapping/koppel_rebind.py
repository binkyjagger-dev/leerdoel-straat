#!/usr/bin/env python3
"""Rebind a finished /koppel run to a revision run of its criteria (specs/13 §6).

Usage:
  koppel_rebind.py prepare <run_dir> <prev_run_dir> --to <revision_run_id> [--top 6]
        K0: new run R from P with the revised criteria; candidates; 12_rebind_scope.json (part A pairs);
        13_judgements.{A,B,R} and 15_verification (-> .prev) copied without the scope pairs
  koppel_rebind.py scope-b <run_dir> [--top 5]
        K3: ex_candidates.py; 17_rebind_scope.json (part B sub-questions); 18_ex_judgements.{A,B,R} and
        19_ex_verification (-> .prev) copied from P without the scope sub-questions
  koppel_rebind.py report <run_dir>
        K4: output/herkoppeling.md — per scope pair / sub-question the link in P and in R, moved 'leert'
"""
from __future__ import annotations

import datetime
import glob
import json
import shutil
import subprocess
import sys
from pathlib import Path

from mcommon import Report, load_json, save_json

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
COPY_DIRS = ("text", "input")
DROP_RUN = ("status", "started_at", "finished_at", "extend", "rounds_completed")


def _status(rev: Path) -> dict[str, str]:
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


def _in_scope(cid: str, scope_units: list[str] | None, excl: list[str] | None) -> bool:
    gid = cid.rsplit("-", 1)[0]
    uid = gid.rsplit("-", 1)[0]
    if excl and gid in excl:
        return False
    return not scope_units or uid in scope_units


def _copy_judges(prev: Path, run_dir: Path, folder: str, drop, rep: Report) -> int:
    """Copy prev/<folder>.{A,B,R} to run_dir, dropping entries for which drop(file_doc, entry) is True."""
    n = 0
    for j in "ABR":
        src = prev / f"{folder}.{j}"
        if not src.exists():
            continue
        dst = run_dir / f"{folder}.{j}"
        if dst.exists():
            shutil.rmtree(dst)
        dst.mkdir(parents=True)
        for f in sorted(src.glob("*.json")):
            d = load_json(f)
            key = "judgements" if "judgements" in d else "items"
            keep = [e for e in d[key] if not drop(d, e)]
            n += len(d[key]) - len(keep)
            if not keep:
                continue
            d[key] = keep
            save_json(dst / f.name, d)
    return n


def _copy_verification(prev: Path, run_dir: Path, base: str, drop) -> int:
    src = prev / f"{base}.json"
    if not src.exists():
        return 0
    v = load_json(src)
    n = 0
    for k in ("links", "missing_links", "gradation_findings"):
        if k in v:
            keep = [e for e in v[k] if not drop(e)]
            n += len(v[k]) - len(keep)
            v[k] = keep
    save_json(run_dir / f"{base}.prev.json", v)
    return n


def prepare(argv: list[str], rep: Report) -> None:
    run_dir, prev = Path(argv[2]), Path(argv[3])
    to = argv[argv.index("--to") + 1]
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 6
    prun = load_json(prev / "run.json")
    rev = ROOT / "runs" / to
    rrun = load_json(rev / "run.json")
    if prun.get("status") != "done":
        rep.fail("K0", f"{prev.name} is not finished")
    if rrun.get("mode") != "revision" or rrun.get("base_run") != prun.get("from_run"):
        rep.fail("K0", f"{to} is not a revision of {prun.get('from_run')} (mode {rrun.get('mode')}, base {rrun.get('base_run')})")
    if run_dir.exists() and any(run_dir.iterdir()):
        rep.fail("K0", f"{run_dir} is not empty")
    if rep.failed:
        return
    run_dir.mkdir(parents=True, exist_ok=True)
    for d in COPY_DIRS:
        if (prev / d).exists():
            shutil.copytree(prev / d, run_dir / d)
    for f in ("11_method_units.json", "11_ingest_notes.md", "16_teacher_review.json"):
        if (prev / f).exists():
            shutil.copy2(prev / f, run_dir / f)
    shutil.copy2(rev / "04_groups_student.json", run_dir / "10_criteria.json")
    run = {k: v for k, v in prun.items() if k not in DROP_RUN}
    run.update({"run_id": run_dir.name, "from_run": to,
                "rebind": {"prev_run": prev.name, "from_run_was": prun["from_run"], "revision_run": to},
                "status": "running", "started_at": datetime.datetime.now().isoformat(timespec="seconds")})
    save_json(run_dir / "run.json", run)
    py = sys.executable
    subprocess.run([py, str(SCRIPTS / "decisions.py"), "snapshot", run["subject"], str(run_dir)], check=True)
    subprocess.run([py, str(SCRIPTS / "mapping" / "candidates.py"), str(run_dir)], check=True)

    status = _status(rev)
    hit = {c for c, s in status.items() if s in ("changed", "retired")}
    new = {c for c, s in status.items() if s == "new"
           and _in_scope(c, run.get("scope_criteria"), run.get("scope_exclude_groups"))}
    judged: set[tuple[str, str]] = set()
    for j in "ABR":
        for f in glob.glob(str(prev / f"13_judgements.{j}" / "*.json")):
            d = load_json(f)
            for jd in d["judgements"]:
                judged.add((jd["criterion_id"], d["unit_id"]))
    pairs: dict[tuple[str, str], str] = {}
    for cid, uid in judged:
        if cid in hit:
            pairs[(cid, uid)] = f"RK-a {cid} {status[cid]}"
    cand = load_json(run_dir / "12_candidates.json")
    for row in cand["per_paragraph"]:
        for rank, c in enumerate(row["criteria"][:top], 1):
            if c["criterion_id"] in new:
                pairs.setdefault((c["criterion_id"], row["unit_id"]), f"RK-b {c['criterion_id']} new, rank {rank}")
    for row in cand["per_criterion"]:
        if row["criterion_id"] in new:
            for rank, c in enumerate(row["candidates"][:3], 1):
                pairs.setdefault((row["criterion_id"], c["unit_id"]), f"RK-b {row['criterion_id']} new, paragraph rank {rank}")
    per_para: dict[str, list[str]] = {}
    for (cid, uid) in sorted(pairs):
        per_para.setdefault(uid, []).append(cid)
    save_json(run_dir / "12_rebind_scope.json", {
        "revision_run": to, "prev_run": prev.name, "criteria": status, "new_in_scope": sorted(new),
        "pairs": [{"criterion_id": c, "unit_id": u, "reason": r} for (c, u), r in sorted(pairs.items())],
        "per_paragraph": per_para})
    dropped = _copy_judges(prev, run_dir, "13_judgements", lambda d, e: (e["criterion_id"], d["unit_id"]) in pairs, rep)
    vdrop = _copy_verification(prev, run_dir, "15_verification",
                               lambda e: (e.get("criterion_id"), e.get("unit_id")) in pairs)
    rep.info("K0", f"{run_dir.name}: {len(pairs)} part-A pairs in {len(per_para)} paragraphs "
                   f"({sum(1 for r in pairs.values() if r.startswith('RK-a'))} RK-a, "
                   f"{sum(1 for r in pairs.values() if r.startswith('RK-b'))} RK-b); "
                   f"{dropped} old judgements and {vdrop} verdicts left out; new criteria in scope: {sorted(new) or 'none'}")
    for uid, cids in per_para.items():
        rep.info("K0", f"  {uid}: {', '.join(cids)}")


def scope_b(argv: list[str], rep: Report) -> None:
    run_dir = Path(argv[2])
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 5
    run = load_json(run_dir / "run.json")
    if "B" not in (run.get("part") or "AB"):
        rep.info("K3", "run has no part B")
        return
    prev = ROOT / "runs" / run["rebind"]["prev_run"]
    rev = ROOT / "runs" / run["rebind"]["revision_run"]
    status = _status(rev)
    hit = {c for c, s in status.items() if s in ("changed", "retired")}
    new = {c for c, s in status.items() if s == "new"}
    subprocess.run([sys.executable, str(SCRIPTS / "mapping" / "ex_candidates.py"), str(run_dir)], check=True)
    sq: dict[str, list[str]] = {}
    para_of: dict[str, str] = {}
    for j in "ABR":
        for f in glob.glob(str(prev / f"18_ex_judgements.{j}" / "*.json")):
            d = load_json(f)
            for it in d["items"]:
                para_of[it["unit_id"]] = d["paragraph_id"]
                for l in it["links"]:
                    if l["criterion_id"] in hit:
                        sq.setdefault(it["unit_id"], []).append(f"RK-a {l['criterion_id']} {status[l['criterion_id']]} ({j})")
    for row in load_json(run_dir / "17_ex_candidates.json")["per_subquestion"]:
        para_of.setdefault(row["unit_id"], row["paragraph_id"])
        for rank, c in enumerate(row["candidates"][:top], 1):
            if c["criterion_id"] in new:
                sq.setdefault(row["unit_id"], []).append(f"RK-b {c['criterion_id']} new, rank {rank}")
    per_para: dict[str, list[str]] = {}
    for u in sorted(sq):
        per_para.setdefault(para_of[u], []).append(u)
    save_json(run_dir / "17_rebind_scope.json", {"subquestions": [{"unit_id": u, "paragraph_id": para_of[u], "reasons": sorted(set(r))}
                                                                  for u, r in sorted(sq.items())],
                                                 "per_paragraph": per_para})
    dropped = _copy_judges(prev, run_dir, "18_ex_judgements", lambda d, e: e["unit_id"] in sq, rep)
    vdrop = _copy_verification(prev, run_dir, "19_ex_verification", lambda e: e.get("unit_id") in sq)
    rep.info("K3", f"{len(sq)} sub-questions in {len(per_para)} paragraphs to re-judge; {dropped} old items and "
                   f"{vdrop} verdicts left out")
    for p, us in per_para.items():
        rep.info("K3", f"  {p}: {', '.join(us)}")


def report(argv: list[str], rep: Report) -> None:
    run_dir = Path(argv[2])
    run = load_json(run_dir / "run.json")
    prev = ROOT / "runs" / run["rebind"]["prev_run"]
    L = [f"# Herkoppeling {run.get('method_id')} naar {run['from_run']}", "",
         f"Vorige run: `{prev.name}` (criteria `{run['rebind']['from_run_was']}`).", ""]
    old = {(l["criterion_id"], l["unit_id"]): l for l in load_json(prev / "14_mappings.json")["links"]}
    cur = {(l["criterion_id"], l["unit_id"]): l for l in load_json(run_dir / "14_mappings.json")["links"]}
    scope = {(p["criterion_id"], p["unit_id"]) for p in load_json(run_dir / "12_rebind_scope.json")["pairs"]}
    fmt = lambda l: f"{l.get('treatment')} / {l.get('gradation') or '-'} [{l.get('confidence')}]" if l else "geen koppeling"
    L += ["## Deel A — paragrafen", "", "| Criterium | Paragraaf | Was | Wordt |", "|---|---|---|---|"]
    for k in sorted(scope):
        L.append(f"| {k[0]} | {k[1]} | {fmt(old.get(k))} | {fmt(cur.get(k))} |")
    lo = {c: u for (c, u), l in old.items() if l.get("gradation") == "leert"}
    ln = {c: u for (c, u), l in cur.items() if l.get("gradation") == "leert"}
    moved = sorted(c for c in set(lo) | set(ln) if lo.get(c) != ln.get(c))
    L += ["", "**Verschoven *leert*:** " + (", ".join(f"{c} ({lo.get(c, '—')} → {ln.get(c, '—')})" for c in moved) or "geen"), ""]
    bs = run_dir / "17_rebind_scope.json"
    if bs.exists() and (run_dir / "18_ex_mappings.json").exists():
        sqs = {s["unit_id"] for s in load_json(bs)["subquestions"]}
        def links_of(path):
            out: dict[str, list[str]] = {}
            for l in load_json(path)["links"]:
                if l["unit_id"] in sqs:
                    out.setdefault(l["unit_id"], []).append(f"{l['criterion_id']} [{l.get('bloom')}]")
            return out
        ob, nb = links_of(prev / "18_ex_mappings.json"), links_of(run_dir / "18_ex_mappings.json")
        L += ["## Deel B — opgaven", ""]
        if not sqs:
            L.append("Geen deelvragen opnieuw beoordeeld; deel B is ongewijzigd overgenomen.")
        else:
            L += ["| Deelvraag | Was | Wordt |", "|---|---|---|"]
        for u in sorted(sqs):
            L.append(f"| {u} | {', '.join(ob.get(u, [])) or 'geen'} | {', '.join(nb.get(u, [])) or 'geen'} |")
    tr = run_dir / "16_teacher_review.json"
    if tr.exists():
        hits = [r for r in load_json(tr)["reviews"] if (r["criterion_id"], r["unit_id"]) in scope]
        if hits:
            L += ["", "**Docentbeoordelingen op herbeoordeelde paren** (gelden nog, maar betroffen de oude tekst): " +
                  ", ".join(f"{r['criterion_id']} × {r['unit_id']} ({r['verdict']})" for r in hits)]
    (run_dir / "output").mkdir(exist_ok=True)
    (run_dir / "output" / "herkoppeling.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    rep.info("K4", f"{len(scope)} pairs, {len(moved)} moved leert -> {run_dir / 'output' / 'herkoppeling.md'}")


def main(argv: list[str]) -> None:
    if len(argv) < 3:
        print(__doc__)
        sys.exit(2)
    rep = Report(f"koppel_rebind {argv[1]}")
    {"prepare": prepare, "scope-b": scope_b, "report": report}.get(argv[1], lambda a, r: (print(__doc__), sys.exit(2)))(argv, rep)
    rep.print_and_exit()


if __name__ == "__main__":
    main(sys.argv)
