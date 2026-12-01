#!/usr/bin/env python3
"""Revision of a finished /generate run from teacher feedback (specs/03 §6).

Usage:
  revise.py prepare  <base_run_dir> <run_dir> --subject <s>
        copy 01_source_units.json, 01_ingest_notes.md and 04_groups_student.json (-> .base.json),
        write run.json (mode: revision), decisions snapshot and effective verb table
  revise.py validate <run_dir>
        schema-check 00_feedback.json and its targets against the base groups
  revise.py merge    <run_dir>
        base groups + 03_groups_raw/<unit_id>.json of revised units -> 03_groups_raw.json,
        03_groups_raw.changed.json (changed/new groups only) and redo_student.rev.json
  revise.py assemble <run_dir>
        04_groups_student.json = base student groups with 04_groups_student.changed.json replacing/adding
  revise.py check    <run_dir>
        RV1 untouched groups equal base · RV2 base ids kept unless retired · RV3 new ids · RV4 items honoured
  revise.py report   <run_dir>
        output/revisie_verwerking.md: per feedback item the base and new texts
  revise.py ripple   <run_dir> --subject <s>
        output/revisie_gevolgen.md: exam links, koppel links, kennis cards and toetsbank files that use
        criteria whose meaning changed, that are new, or that were retired
"""
from __future__ import annotations

import csv
import glob
import json
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from common import ROOT, Report, load_json, save_json, validate_schema

SCRIPTS = Path(__file__).resolve().parent
CID = re.compile(r"^(?P<gid>(?P<uid>.+)-(?P<n>\d{2}))-(?P<l>[a-z])$")
GID = re.compile(r"^(?P<uid>.+)-(?P<n>\d{2})$")


def _arg(argv: list[str], flag: str) -> str | None:
    return argv[argv.index(flag) + 1] if flag in argv else None


def _groups(path: Path) -> list[dict]:
    return load_json(path)["groups"]


def _feedback(run_dir: Path) -> dict:
    return load_json(run_dir / "00_feedback.json")


def _retired(fb: dict) -> set[str]:
    return {r for it in fb["items"] for r in it.get("retire", [])}


def _content(g: dict, student: bool) -> dict:
    """Comparable content of a group (expert or student side)."""
    key = "text_student" if student else "text_expert"
    return {
        "goal": g["goal"].get(key),
        "criteria": [(c["criterion_id"], c.get(key), c["bloom"], c["bloom_verb"]) for c in g["criteria"]],
        "source_quote": g.get("source_quote"),
    }


# ---------------------------------------------------------------- prepare
def prepare(argv: list[str]) -> None:
    base, run_dir, subject = Path(argv[2]), Path(argv[3]), _arg(argv, "--subject")
    if not subject:
        sys.exit("--subject is required")
    run_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(base / "01_source_units.json", run_dir / "01_source_units.json")
    if (base / "01_ingest_notes.md").exists():
        shutil.copy(base / "01_ingest_notes.md", run_dir / "01_ingest_notes.md")
    shutil.copy(base / "04_groups_student.json", run_dir / "04_groups_student.base.json")
    base_run = load_json(base / "run.json")
    run = {
        "run_id": run_dir.name, "subject": subject, "mode": "revision", "base_run": base.name,
        "input": base_run.get("input"), "source_type": base_run.get("source_type", "syllabus"),
        "source_id": base_run.get("source_id"), "max_repair_rounds": 2,
        "models": base_run.get("models", {}), "rounds_completed": 0, "status": "running",
        "started_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    save_json(run_dir / "run.json", run)
    py = sys.executable
    subprocess.run([py, str(SCRIPTS / "decisions.py"), "snapshot", subject, str(run_dir)], check=True)
    subprocess.run([py, str(SCRIPTS / "verb_table.py"), "effective", subject, "--out",
                    str(run_dir / "bloom_verbs_effective.json")], check=True)
    n = len(_groups(run_dir / "04_groups_student.base.json"))
    print(f"[prepare] {run_dir.name}: base {base.name}, {n} groups; write 00_feedback.json next")


# ---------------------------------------------------------------- validate
def validate(argv: list[str]) -> Report:
    run_dir = Path(argv[2])
    rep = Report("revise:validate")
    fb = _feedback(run_dir)
    for e in validate_schema(fb, "feedback.schema.json"):
        rep.fail("FB0", e)
    if rep.failed:
        return rep
    base = _groups(run_dir / "04_groups_student.base.json")
    gids = {g["group_id"] for g in base}
    cids = {c["criterion_id"] for g in base for c in g["criteria"]}
    seen = set()
    for it in fb["items"]:
        if it["fb_id"] in seen:
            rep.fail("FB0", f"duplicate {it['fb_id']}")
        seen.add(it["fb_id"])
        for t in it["targets"] + it.get("retire", []):
            if t not in gids and t not in cids:
                rep.fail("FB0", f"{it['fb_id']}: target {t} is not a group or criterion of the base run")
        for t in it.get("add", []):
            if t in gids or t in cids:
                rep.fail("FB0", f"{it['fb_id']}: new id {t} already exists in the base run")
        if it["action"] == "change" and not it.get("instruction"):
            rep.fail("FB0", f"{it['fb_id']}: action change needs an instruction for the generator")
    units = sorted({_unit_of(t) for it in fb["items"] if it["action"] == "change" for t in it["targets"] + it.get("add", [])})
    rep.info("FB0", f"{len(fb['items'])} items; units to revise: {', '.join(units)}")
    return rep


def _unit_of(id_: str) -> str:
    m = CID.match(id_)
    if m:
        return m["uid"]
    m = GID.match(id_)
    return m["uid"] if m else id_


# ---------------------------------------------------------------- merge
def merge(argv: list[str]) -> None:
    run_dir = Path(argv[2])
    base = _groups(run_dir / "04_groups_student.base.json")
    base_by = {g["group_id"]: g for g in base}
    order = {u["unit_id"]: i for i, u in enumerate(load_json(run_dir / "01_source_units.json")["units"])}
    revised: dict[str, list[dict]] = {}
    for f in sorted(glob.glob(str(run_dir / "03_groups_raw" / "*.json"))):
        if re.search(r"\.round\d+\.json$", f):
            continue
        for g in load_json(f)["groups"]:
            revised.setdefault(g["unit_id"], []).append(g)
    out, changed = [], []
    for g in base:
        if g["unit_id"] not in revised:
            out.append(g)
    for uid, gs in revised.items():
        for g in gs:
            out.append(g)
            b = base_by.get(g["group_id"])
            if b is None or _content(b, False) != _content(g, False):
                changed.append(g["group_id"])
    out.sort(key=lambda g: (order.get(g["unit_id"], 10**6), g["group_id"]))
    save_json(run_dir / "03_groups_raw.json", {"groups": out})
    save_json(run_dir / "03_groups_raw.changed.json", {"groups": [g for g in out if g["group_id"] in changed]})
    save_json(run_dir / "redo_student.rev.json", {"round": "rev", "group_ids": sorted(changed)})
    print(f"[merge] {len(out)} groups; revised units {sorted(revised)}; changed groups {sorted(changed)}")


# ---------------------------------------------------------------- assemble
def assemble(argv: list[str]) -> None:
    run_dir = Path(argv[2])
    raw = _groups(run_dir / "03_groups_raw.json")
    base_by = {g["group_id"]: g for g in _groups(run_dir / "04_groups_student.base.json")}
    new_by = {g["group_id"]: g for g in _groups(run_dir / "04_groups_student.changed.json")}
    redo = set(load_json(run_dir / "redo_student.rev.json")["group_ids"])
    missing = redo - set(new_by)
    if missing:
        sys.exit(f"[assemble] student text missing for {sorted(missing)}")
    out = []
    for g in raw:
        gid = g["group_id"]
        if gid in new_by:
            out.append(new_by[gid])
        elif gid in base_by and g["unit_id"] in {x["unit_id"] for x in new_by.values()}:
            # unchanged sibling inside a revised unit: keep raw (expert may carry new concepts) + base student text
            s = json.loads(json.dumps(g))
            b = base_by[gid]
            s["goal"]["text_student"] = b["goal"]["text_student"]
            bc = {c["criterion_id"]: c for c in b["criteria"]}
            for c in s["criteria"]:
                c["text_student"] = bc[c["criterion_id"]]["text_student"]
            out.append(s)
        else:
            out.append(base_by[gid])
    save_json(run_dir / "04_groups_student.json", {"groups": out})
    print(f"[assemble] {len(out)} groups, {len(new_by)} with new student text -> 04_groups_student.json")


# ---------------------------------------------------------------- check
def check(argv: list[str]) -> Report:
    run_dir = Path(argv[2])
    rep = Report("revise:check")
    fb = _feedback(run_dir)
    retired = _retired(fb)
    base = _groups(run_dir / "04_groups_student.base.json")
    cur = _groups(run_dir / "04_groups_student.json")
    base_by = {g["group_id"]: g for g in base}
    cur_by = {g["group_id"]: g for g in cur}
    redo = set(load_json(run_dir / "redo_student.rev.json")["group_ids"])
    revised_units = {g["unit_id"] for g in cur if g["group_id"] in redo}
    # RV1
    for gid, b in base_by.items():
        if b["unit_id"] in revised_units:
            continue
        c = cur_by.get(gid)
        if c is None or _content(b, False) != _content(c, False) or _content(b, True) != _content(c, True):
            rep.fail("RV1", f"{gid}: outside the revised units but differs from the base run")
    # RV2
    base_c = {c["criterion_id"] for g in base for c in g["criteria"]}
    cur_c = {c["criterion_id"] for g in cur for c in g["criteria"]}
    for gid in set(base_by) - set(cur_by) - retired:
        rep.fail("RV2", f"group {gid} disappeared without a ruling that retires it")
    for cid in base_c - cur_c - retired:
        rep.fail("RV2", f"criterion {cid} disappeared without a ruling that retires it")
    for r in retired:
        if r in cur_by or r in cur_c:
            rep.fail("RV2", f"{r} is retired by a ruling but still present")
    # RV3
    for g in cur:
        gid = g["group_id"]
        if gid not in base_by:
            if not GID.match(gid) or not gid.startswith(g["unit_id"] + "-"):
                rep.fail("RV3", f"new group id {gid} breaks the convention <unit_id>-<nn>")
            if gid in retired:
                rep.fail("RV3", f"new group reuses retired id {gid}")
            rep.info("RV3", f"new group {gid}")
        for c in g["criteria"]:
            cid = c["criterion_id"]
            if cid not in base_c:
                m = CID.match(cid)
                if not m or m["gid"] != gid:
                    rep.fail("RV3", f"new criterion id {cid} breaks the convention <group_id>-<a..d>")
                if cid in retired:
                    rep.fail("RV3", f"new criterion reuses retired id {cid}")
                rep.info("RV3", f"new criterion {cid}")
    # RV4
    for it in fb["items"]:
        if it["action"] != "change":
            continue
        groups = {(_group_of(t)) for t in it["targets"] + it.get("add", [])}
        if not groups & redo:
            rep.fail("RV4", f"{it['fb_id']}: none of its target groups {sorted(groups)} changed")
    rep.info("RV", f"{len(redo)} changed/new groups; {len(retired)} retired ids; base {len(base)} groups, now {len(cur)}")
    return rep


def _group_of(id_: str) -> str:
    m = CID.match(id_)
    return m["gid"] if m else id_


# ---------------------------------------------------------------- report
def report(argv: list[str]) -> None:
    run_dir = Path(argv[2])
    fb = _feedback(run_dir)
    base_by = {g["group_id"]: g for g in _groups(run_dir / "04_groups_student.base.json")}
    cur_by = {g["group_id"]: g for g in _groups(run_dir / "04_groups_student.json")}
    meaning = {}
    mp = run_dir / "05_revision_meaning.json"
    if mp.exists():
        meaning = {m["criterion_id"]: m for m in load_json(mp)["criteria"]}
    L = [f"# Verwerking feedback — {run_dir.name}", "",
         f"Basis: `{fb['base_run']}` · feedback: `{Path(fb['source_file']).name}` · {len(fb['items'])} opmerkingen", ""]
    for it in fb["items"]:
        L += [f"## {it['fb_id']} — {', '.join(it['targets'])} ({it['from']})", "",
              f"> {it['quote']}", "", f"**Besluit docent:** {it['ruling']}"]
        if it.get("decision_ids"):
            L.append(f"  (vastgelegd als {', '.join(it['decision_ids'])})")
        L.append("")
        gids = sorted({_group_of(t) for t in it["targets"] + it.get("add", [])})
        for gid in gids:
            b, c = base_by.get(gid), cur_by.get(gid)
            L.append(f"**{gid}**" + (" (nieuw)" if b is None else ""))
            L.append("")
            if b:
                L.append(f"- vóór: {b['goal']['text_student']}")
            if c:
                L.append(f"- na: {c['goal']['text_student']}  *[{c['goal'].get('bloom')}]*")
            bc = {x["criterion_id"]: x for x in (b or {"criteria": []})["criteria"]}
            for x in (c or {"criteria": []})["criteria"]:
                old = bc.get(x["criterion_id"])
                if old and old["text_student"] == x["text_student"]:
                    continue
                m = meaning.get(x["criterion_id"])
                tag = f" — betekenis: {m['meaning']} ({m['note']})" if m else ""
                if old:
                    L.append(f"  - {x['criterion_id']} vóór: {old['text_student']}")
                L.append(f"  - {x['criterion_id']} na: {x['text_student']} *[{x['bloom']}]*{tag}")
            for r in it.get("retire", []):
                if _group_of(r) == gid:
                    L.append(f"  - {r}: vervallen")
            L.append("")
    out = run_dir / "output" / "revisie_verwerking.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"[report] {out}")


# ---------------------------------------------------------------- ripple
def ripple(argv: list[str]) -> None:
    run_dir, subject = Path(argv[2]), _arg(argv, "--subject")
    if not subject:
        sys.exit("--subject is required")
    fb = _feedback(run_dir)
    base_run = fb["base_run"]
    base_c = {c["criterion_id"] for g in _groups(run_dir / "04_groups_student.base.json") for c in g["criteria"]}
    cur = _groups(run_dir / "04_groups_student.json")
    cur_c = {c["criterion_id"] for g in cur for c in g["criteria"]}
    mp = run_dir / "05_revision_meaning.json"
    meaning = {m["criterion_id"]: m for m in load_json(mp)["criteria"]} if mp.exists() else {}
    status: dict[str, str] = {}
    for cid in base_c - cur_c:
        status[cid] = "vervallen"
    for cid in cur_c - base_c:
        status[cid] = "nieuw"
    for cid, m in meaning.items():
        if m["meaning"] == "changed" and cid in base_c:
            status[cid] = "betekenis gewijzigd"
    same = sorted(c for c, m in meaning.items() if m["meaning"] == "same")
    subj = ROOT / "subjects" / subject

    exam: dict[str, list[str]] = {}
    for f in sorted((subj / "examenbank" / "links").glob("*.json")):
        d = load_json(f)
        if d.get("criteria_run") not in (None, base_run):
            continue
        for sp in d.get("scorepunten", []):
            for cid in [sp.get("criterion_id")] + list(sp.get("also_touches") or []):
                if cid in status:
                    exam.setdefault(cid, []).append(sp["scorepunt_id"] + ("" if cid == sp.get("criterion_id") else " (raakt ook)"))
    koppel: dict[str, dict[str, int]] = {}
    for rj in sorted(glob.glob(str(ROOT / "runs" / "*" / "run.json"))):
        r = load_json(rj)
        if r.get("subject") != subject or r.get("from_run") != base_run:
            continue
        rd = Path(rj).parent
        for name in ("koppelingen_paragraaf.csv", "koppelingen_opgaven.csv"):
            p = rd / "output" / name
            if not p.exists():
                continue
            with open(p, encoding="utf-8-sig", newline="") as fh:
                for row in csv.DictReader(fh, delimiter=";"):
                    cid = row.get("criterium_id")
                    if cid in status:
                        koppel.setdefault(cid, {}).setdefault(f"{rd.name}/{name}", 0)
                        koppel[cid][f"{rd.name}/{name}"] += 1
    kennis: dict[str, list[str]] = {}
    mc = subj / "kennis" / "misconcepten.json"
    if mc.exists():
        for card in load_json(mc).get("cards", []):
            for cid in card.get("criteria", []):
                if cid in status:
                    kennis.setdefault(cid, []).append(card["card_id"])
    other: dict[str, list[str]] = {}
    for f in sorted(list((subj / "kennis").glob("*.json")) + list((subj / "toetsbank").rglob("*.json"))):
        if f.name == "misconcepten.json":
            continue
        text = f.read_text(encoding="utf-8")
        for cid in status:
            n = len(re.findall(rf"(?<![\w.-]){re.escape(cid)}(?![\w-])", text))
            if n:
                other.setdefault(cid, []).append(f"{f.relative_to(subj).as_posix()} ({n}×)")

    L = [f"# Gevolgen van de revisie — {run_dir.name}", "",
         f"Basis: `{base_run}`. Examenbank, koppel-runs en kennisbestanden blijven aan de basis-run gebonden",
         "tot de docent per afnemer besluit om opnieuw te koppelen (specs/03 §6).", "",
         "| Criterium | Status | Examen-scorepunten | Koppel-runs | Misconceptiekaarten | Overig |",
         "|---|---|---|---|---|---|"]
    for cid in sorted(status):
        L.append("| {} | {} | {} | {} | {} | {} |".format(
            cid, status[cid], "<br>".join(exam.get(cid, [])) or "—",
            "<br>".join(f"{k} ({v})" for k, v in koppel.get(cid, {}).items()) or "—",
            ", ".join(kennis.get(cid, [])) or "—", "<br>".join(other.get(cid, [])) or "—"))
    if same:
        L += ["", f"Alleen anders geformuleerd (betekenis gelijk, geen herbeoordeling nodig): {', '.join(same)}."]
    if not meaning:
        L += ["", "**Let op:** `05_revision_meaning.json` ontbreekt; alleen nieuwe en vervallen criteria staan hierboven."]
    out = run_dir / "output" / "revisie_gevolgen.md"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(L) + "\n", encoding="utf-8")
    print(f"[ripple] {len(status)} criteria with downstream status; {sum(len(v) for v in exam.values())} exam links -> {out}")


def main(argv: list[str]) -> None:
    if len(argv) < 3:
        print(__doc__)
        sys.exit(2)
    cmd = argv[1]
    if cmd == "prepare":
        prepare(argv)
    elif cmd == "validate":
        validate(argv).print_and_exit()
    elif cmd == "merge":
        merge(argv)
    elif cmd == "assemble":
        assemble(argv)
    elif cmd == "check":
        check(argv).print_and_exit()
    elif cmd == "report":
        report(argv)
    elif cmd == "ripple":
        ripple(argv)
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
