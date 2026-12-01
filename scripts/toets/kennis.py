#!/usr/bin/env python3
"""Subject knowledge for the knowledge-driven toets (specs/38 §3): misconception cards, mechanism cards, old-toets notes.

Usage:
  kennis.py validate <subject> [--texts <dir>]
        KN1 schema of every kennis file · KN2 card ids, groups and criteria against the bank's criteria.json ·
        KN3 no 8-word shingle with the exam/old-toets texts in <dir> (a run's text/) · KN4 replaces/replaced_by ·
        KN5 mechanism names in the vocabulary · KN6 merged mechanismen.json up to date · KN7 p-values equal the TIA ·
        KN8 mechanism exams in the bank register
  kennis.py review <subject> <review.json>
        apply a transcribed teacher review (schema kennis_review) — the only way a card's status changes (D1)
  kennis.py merge <subject>          B/mechanismen/*.json + B/tia/*.json -> kennis/mechanismen.json
  kennis.py report <subject> [--run <run_dir>]
        -> kennis/output/kennis-kaartjes.md (with --run: R/output/kennis-kaartjes.md, scoped to the run's matrix,
           with the proposals of R/30_kennis.proposals.json)
  kennis.py scope <subject> <run_dir>
        -> R/30_kennis.json (schema kennis_scope): per matrix group the approved cards (level-filtered), active
           mechanism cards, old-toets notes and need none|propose (< 2 cards, or a new exam since the group's last
           review, or a matrix focus without focus_card); refuses a focus_card that is not an approved card of its group
  kennis.py record-use <subject> <run_dir> [--teacher <oordeel.json>]
        after T6: append used_in (toets_id, vraag_id, catches from 34_misconcept_check.json) to every card the toets used;
        --teacher adds the teacher's verdict per vraag (items with vraag_id, oordeel goed|aanpassen|weg, opmerking)
  kennis.py set-focus <subject> <run_dir>
        after pause K: set focus_card in R/31_order.json from the approved card of a for_focus proposal (D10)
  kennis.py check-proposals <subject> <run_dir>
        check R/30_kennis.proposals.json (misconcept-proposer output): KP1 schema, KP2 ids and run, KP3 groups and
        criteria, KP4 retire targets an approved card and no repeat of an existing card, KP5 groups without proposals
  kennis.py vocabulary <subject>     list the mechanism vocabulary (base + subject layer)
  kennis.py mechanism-add <subject> <decision_id> <entries.json>
        add subject mechanisms (schema mechanisms#/$defs/mechanism records) against an *answered* decision (D2)
  kennis.py mechanism-resolve <subject> <decision_id> <map.json>
        rebind NIEUW mechanism cards ({"<proposal name>": "<vocabulary name>"}) against an answered decision
  kennis.py rebind <subject>
        after the bank moved to another criteria run (specs/23 §6): set criteria_version to the bank's; a live card
        whose group or criteria no longer exist becomes vervallen; cards on criteria whose meaning changed in the
        revision run are listed for review (not changed)

Options: --subjects <dir> replaces subjects/, --base <file> replaces data/toets/mechanisms.json (fixture test).
B = subjects/<subject>/examenbank.
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

_HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(_HERE))
from tcommon import DATA, ROOT, Report, load_json, save_json, validate_def, validate_schema  # noqa: E402

BASE_MECHANISMS = DATA / "toets" / "mechanisms.json"
STATUSES = ["goedgekeurd", "voorstel", "afgewezen", "vervallen"]
BODY_FIELDS = ["group_id", "criteria", "misconception", "typical_wrong_answer", "catching_question", "sources",
               "evidence_strength", "levels"]
EDITABLE = {"criteria", "misconception", "typical_wrong_answer", "catching_question", "levels", "evidence_strength",
            "sources"}


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


class Kennis:
    """Paths of one subject's knowledge files."""

    def __init__(self, subject: str, subjects: Path | None = None, base: Path | None = None):
        self.subject = subject
        self.subjects = subjects or ROOT / "subjects"
        self.base = base or BASE_MECHANISMS
        self.dir = self.subjects / subject / "kennis"
        self.bank = self.subjects / subject / "examenbank"
        self.cards_path = self.dir / "misconcepten.json"
        self.merged_path = self.dir / "mechanismen.json"
        self.vak_path = self.dir / "mechanismen_vak.json"
        self.old_path = self.dir / "oude_toetsen.json"
        self.reviews = self.dir / "reviews"
        self.mech_dir = self.bank / "mechanismen"
        self.tia_dir = self.bank / "tia"

    # -- loading --------------------------------------------------------------------------------------------------
    def register(self) -> dict:
        p = self.bank / "register.json"
        return load_json(p) if p.exists() else {"exams": [], "criteria_run": None}

    def criteria(self) -> dict[str, dict]:
        p = self.bank / "criteria.json"
        return {g["group_id"]: g for g in load_json(p)["groups"]} if p.exists() else {}

    def cards_doc(self) -> dict:
        if self.cards_path.exists():
            return load_json(self.cards_path)
        return {"subject": self.subject, "criteria_version": self.register().get("criteria_run") or "", "cards": []}

    def exam_files(self) -> list[Path]:
        return sorted(self.mech_dir.glob("*.json")) if self.mech_dir.exists() else []

    def tia(self, exam: str) -> dict | None:
        p = self.tia_dir / f"{exam}.json"
        return load_json(p) if p.exists() else None


def vocabulary(k: Kennis, active_only: bool = True) -> dict[str, dict]:
    """name -> record, base layer plus subject layer (specs/38 D2)."""
    out = {}
    for m in load_json(k.base)["mechanisms"]:
        if m["status"] == "active" or not active_only:
            out[m["name"]] = {**m, "layer": "base"}
    if k.vak_path.exists():
        for m in load_json(k.vak_path)["entries"]:
            if m["status"] == "active" or not active_only:
                out[m["name"]] = {**m, "layer": k.subject}
    return out


# ---------------------------------------------------------------------------------------------------------------
# merge
# ---------------------------------------------------------------------------------------------------------------

def build_merged(k: Kennis) -> tuple[dict, list[str]]:
    in_reg = {e["exam_id"] for e in k.register().get("exams", [])}
    exams, cards, notes = [], [], []
    for f in k.exam_files():
        d = load_json(f)
        tia = k.tia(d["exam"])
        tv = {v["vraag"]: v for v in (tia or {}).get("vragen", [])}
        for c in d["cards"]:
            c = {"exam": d["exam"], **{x: y for x, y in c.items() if x != "exam"}}
            t = tv.get(c["vraag"])
            if t is not None:
                if c.get("p_value") is not None and t.get("p") is not None and abs(c["p_value"] - t["p"]) > 0.005:
                    notes.append(f"{d['exam']} v{c['vraag']}: p {c['p_value']} replaced by TIA {t['p']}")
                c["p_value"] = t.get("p")
                c["rit"] = t.get("rit")
                c["rir"] = t.get("rir")
            cards.append(c)
        exams.append({"exam": d["exam"], "n_cards": len(d["cards"]), "in_bank": d["exam"] in in_reg,
                      "tia": tia is not None})
    cards.sort(key=lambda c: (c["exam"], c["vraag"]))
    return {"subject": k.subject, "built_at": today(), "exams": exams, "cards": cards}, notes


def cmd_merge(k: Kennis) -> None:
    merged, notes = build_merged(k)
    errs = validate_def(merged, "mechanism_cards.schema.json", "merged")
    if errs:
        sys.exit("[kennis merge] refusing to write an invalid mechanismen.json:\n  " + "\n  ".join(errs[:20]))
    save_json(k.merged_path, merged)
    for n in notes:
        print(f"  note {n}")
    act = sum(1 for c in merged["cards"] if c["status"] == "actief")
    print(f"[kennis merge] {k.subject}: {len(merged['cards'])} mechanism cards ({act} actief) from "
          f"{len(merged['exams'])} exams -> {k.merged_path}")


# ---------------------------------------------------------------------------------------------------------------
# validate
# ---------------------------------------------------------------------------------------------------------------

def _shingle_index(text_dir: Path):
    from overlap_check import shingles, tokens  # noqa: WPS433 (same shingler as the item check, specs/34 §3)
    idx = {}
    for p in sorted(text_dir.glob("*.txt")):
        for s in shingles(tokens(p.read_text(encoding="utf-8", errors="replace"))):
            idx.setdefault(s, p.name)
    return idx, shingles, tokens


def _overlaps(text: str, idx, shingles, tokens) -> list[str]:
    return sorted({idx[s] for s in shingles(tokens(text)) if s in idx and sum(1 for t in s if t != "#") >= 4})


def cmd_validate(k: Kennis, texts: Path | None) -> None:
    r = Report("kennis validate")
    groups = k.criteria()
    reg = k.register()
    voc = vocabulary(k, active_only=False)
    active_voc = {n for n, m in voc.items() if m["status"] == "active"}
    seen_files = 0

    # KN1 schema
    def schema(path: Path, name: str, definition: str | None = None):
        nonlocal seen_files
        if not path.exists():
            return None
        seen_files += 1
        d = load_json(path)
        errs = validate_def(d, name, definition) if definition else validate_schema(d, name)
        for e in errs[:10]:
            r.fail("KN1", f"{path.name}: {e}")
        return None if errs else d

    base = load_json(k.base)
    for e in validate_schema(base, "mechanisms.schema.json")[:10]:
        r.fail("KN1", f"{k.base.name}: {e}")
    cards_doc = schema(k.cards_path, "misconception_cards.schema.json")
    schema(k.vak_path, "mechanisms.schema.json", "subject_layer")
    old = schema(k.old_path, "old_toets_notes.schema.json")
    merged = schema(k.merged_path, "mechanism_cards.schema.json", "merged")
    exam_docs = []
    for f in k.exam_files():
        d = schema(f, "mechanism_cards.schema.json")
        if d is not None:
            if d["exam"] != f.stem:
                r.fail("KN1", f"{f.name}: exam '{d['exam']}' differs from the file name")
            exam_docs.append(d)
    for f in sorted(k.tia_dir.glob("*.json")) if k.tia_dir.exists() else []:
        schema(f, "tia.schema.json")
    for f in sorted(k.reviews.glob("*.json")) if k.reviews.exists() else []:
        schema(f, "kennis_review.schema.json")
    vak_names = {m["name"] for m in load_json(k.vak_path)["entries"]} if k.vak_path.exists() else set()
    base_names = {m["name"] for m in base["mechanisms"]}
    for n in sorted(vak_names & base_names):
        r.fail("KN5", f"subject mechanism '{n}' also exists in the base vocabulary")

    # KN2 cards
    if cards_doc is not None:
        if reg.get("criteria_run") and cards_doc["criteria_version"] != reg["criteria_run"]:
            r.warn("KN2", f"cards are bound to criteria {cards_doc['criteria_version']}, the bank to {reg['criteria_run']} "
                          f"(kennis.py rebind, specs/38 §3.2)")
        ids = Counter(c["card_id"] for c in cards_doc["cards"])
        for cid, n in ids.items():
            if n > 1:
                r.fail("KN2", f"card id {cid} occurs {n}×")
        by_id = {c["card_id"]: c for c in cards_doc["cards"]}
        for c in cards_doc["cards"]:
            cid = c["card_id"]
            if not cid.startswith(c["group_id"] + "-m"):
                r.fail("KN2", f"{cid}: id does not start with its group {c['group_id']}-m")
            if groups:
                g = groups.get(c["group_id"])
                if g is None:
                    r.fail("KN2", f"{cid}: group {c['group_id']} not in the bank's criteria.json")
                else:
                    own = {x["criterion_id"] for x in g["criteria"]}
                    for crit in c["criteria"]:
                        if crit not in own:
                            r.fail("KN2", f"{cid}: criterion {crit} is not a criterion of {c['group_id']}")
            if c["status"] != "voorstel" and not c.get("reviewed_at"):
                r.fail("KN2", f"{cid}: status {c['status']} without reviewed_at (only kennis.py review sets a status)")
            # KN4
            rb = c.get("replaced_by")
            if rb:
                if rb not in by_id:
                    r.fail("KN4", f"{cid}: replaced_by {rb} does not exist")
                elif by_id[rb].get("replaces") != cid:
                    r.fail("KN4", f"{cid}: replaced_by {rb}, but {rb} does not name {cid} in replaces")
                if c["status"] != "vervallen":
                    r.fail("KN4", f"{cid}: replaced_by set but status {c['status']}")
            rp = c.get("replaces")
            if rp and (rp not in by_id or by_id[rp].get("replaced_by") != cid):
                r.fail("KN4", f"{cid}: replaces {rp}, which does not point back")
        st = Counter(c["status"] for c in cards_doc["cards"])
        r.info("KN2", f"{len(cards_doc['cards'])} cards: " + ", ".join(f"{s} {st[s]}" for s in STATUSES if st[s]))

    # KN5 vocabulary · KN7 TIA · KN8 register
    in_reg = {e["exam_id"] for e in reg.get("exams", [])}
    for d in exam_docs:
        tia = k.tia(d["exam"])
        tv = {v["vraag"]: v for v in (tia or {}).get("vragen", [])}
        for c in d["cards"]:
            where = f"{d['exam']} v{c['vraag']}"
            if c["mechanism"] != "NIEUW" and c["mechanism"] not in active_voc:
                r.fail("KN5", f"{where}: mechanism '{c['mechanism']}' is not in the vocabulary")
            for n in c.get("mechanism_also") or []:
                if n not in active_voc:
                    r.warn("KN5", f"{where}: mechanism_also '{n}' is not in the vocabulary")
            if c["mechanism"] == "NIEUW" and not d["proposed_mechanisms"]:
                r.fail("KN5", f"{where}: NIEUW without a proposed mechanism")
            if groups:
                for gid in c["group_ids"]:
                    if gid not in groups:
                        r.fail("KN2", f"{where}: group {gid} not in criteria.json")
            t = tv.get(c["vraag"])
            if t is not None and c.get("p_value") is not None and t.get("p") is not None and abs(c["p_value"] - t["p"]) > 0.005:
                r.fail("KN7", f"{where}: p_value {c['p_value']} differs from the TIA ({t['p']})")
            if tia is not None and t is None:
                r.warn("KN7", f"{where}: vraag not in the TIA of {d['exam']}")
        if d["exam"] not in in_reg:
            if d.get("in_bank", True):
                r.warn("KN8", f"{d['exam']}: not in the bank register but in_bank is not false")
            else:
                r.info("KN8", f"{d['exam']}: not in the bank register (in_bank: false; run /examen to add it)")

    # KN6 merged up to date
    if exam_docs:
        fresh, _ = build_merged(k)
        if merged is None:
            r.warn("KN6", "kennis/mechanismen.json missing: run kennis.py merge")
        elif [dict(c) for c in merged["cards"]] != fresh["cards"] or merged["exams"] != fresh["exams"]:
            r.warn("KN6", "kennis/mechanismen.json is out of date: run kennis.py merge")

    # KN3 shingles
    if texts:
        if not texts.exists():
            r.fail("KN3", f"text dir {texts} not found")
        else:
            idx, sh, tk = _shingle_index(texts)
            fields = []
            for c in (cards_doc or {}).get("cards", []):
                for f in ("misconception", "typical_wrong_answer", "catching_question"):
                    fields.append((f"{c['card_id']}.{f}", c[f]))
            for d in exam_docs:
                for c in d["cards"]:
                    for f in ("move", "skeleton", "why_hard", "cv_signal"):
                        if c.get(f):
                            fields.append((f"{d['exam']} v{c['vraag']}.{f}", c[f]))
            for v in (old or {}).get("vragen", []):
                for f in ("what_it_asks", "trap"):
                    if v.get(f):
                        fields.append((f"{v['toets']} {v['vraag']}.{f}", v[f]))
            hits = 0
            for where, text in fields:
                src = _overlaps(text, idx, sh, tk)
                if src:
                    hits += 1
                    r.fail("KN3", f"{where}: shares an 8-word run with {', '.join(src[:3])}")
            r.info("KN3", f"{len(fields)} text fields checked against {len(list(texts.glob('*.txt')))} texts; {hits} overlaps")
    else:
        r.info("KN3", "no --texts dir: shingle check skipped")
    if seen_files == 0:
        r.info("KN1", f"{k.subject}: no kennis files yet")
    r.print_and_exit()


# ---------------------------------------------------------------------------------------------------------------
# review (D1)
# ---------------------------------------------------------------------------------------------------------------

def _next_id(cards: list[dict], group_id: str) -> str:
    n = 0
    for c in cards:
        m = re.fullmatch(re.escape(group_id) + r"-m([0-9]+)", c["card_id"])
        if m:
            n = max(n, int(m.group(1)))
    return f"{group_id}-m{n + 1}"


def _new_card(body: dict, cards: list[dict], status: str, crit_version: str, proposed_in: str,
              review_name: str, reviewed_at: str, note: str | None, from_proposal: str | None = None) -> dict:
    c = {"card_id": _next_id(cards, body["group_id"])}
    for f in BODY_FIELDS:
        if f in body:
            c[f] = body[f]
    c.setdefault("levels", None)
    c.update({"status": status, "criteria_version": crit_version, "proposed_in": proposed_in,
              "reviewed_at": reviewed_at, "review": review_name, "review_note": note,
              "replaces": None, "replaced_by": None, "used_in": []})
    if from_proposal:
        c["from_proposal"] = from_proposal
    return c


def cmd_review(k: Kennis, review_path: str) -> None:
    rv = load_json(review_path)
    errs = validate_schema(rv, "kennis_review.schema.json")
    if errs:
        sys.exit("[kennis review] invalid review file:\n  " + "\n  ".join(errs))
    if rv["subject"] != k.subject:
        sys.exit(f"[kennis review] review is for {rv['subject']}, not {k.subject}")
    name = Path(review_path).name
    doc = k.cards_doc()
    cards = doc["cards"]
    rg = doc.setdefault("reviewed_groups", {})
    if any(c.get("review") == name for c in cards) or any(v.get("review") == name for v in rg.values()):
        sys.exit(f"[kennis review] {name} was already applied; write a new review file")
    if not rv["entries"] and not rv.get("groups_reviewed"):
        sys.exit("[kennis review] the review has no entries and no groups_reviewed")
    by_id = {c["card_id"]: c for c in cards}
    props = {}
    if rv.get("proposals_file"):
        pp = Path(rv["proposals_file"])
        pp = pp if pp.is_absolute() else ROOT / pp
        pdoc = load_json(pp)
        perr = validate_def(pdoc, "misconception_cards.schema.json", "proposals")
        if perr:
            sys.exit("[kennis review] invalid proposals file:\n  " + "\n  ".join(perr))
        props = {p["proposal_id"]: p for p in pdoc["proposals"]}
        run_id = pdoc["run_id"]
    else:
        run_id = rv.get("run_id") or "docent"
    at, cv = rv["reviewed_at"], doc["criteria_version"]
    log, problems = [], []

    def mark(c: dict, status: str, note: str | None):
        c.update({"status": status, "reviewed_at": at, "review": name, "review_note": note})

    touched = set(rv.get("groups_reviewed") or [])
    for i, e in enumerate(rv["entries"], 1):
        a, cid, pid, note = e["action"], e.get("card_id"), e.get("proposal_id"), e.get("note")
        g = (by_id.get(cid) or {}).get("group_id") or (props.get(pid) or {}).get("group_id") or (e.get("card") or {}).get("group_id")
        if g:
            touched.add(g)
        tag = f"entry {i} ({a} {cid or pid or ''})"
        if (cid is None) == (pid is None) and a != "add":
            problems.append(f"{tag}: give exactly one of card_id or proposal_id")
            continue
        if cid is not None and cid not in by_id:
            problems.append(f"{tag}: card {cid} not found")
            continue
        if pid is not None and pid not in props:
            problems.append(f"{tag}: proposal {pid} not found in proposals_file")
            continue
        c = by_id.get(cid) if cid else None
        p = props.get(pid) if pid else None
        if a == "add":
            body = e.get("card") or {}
            missing = [f for f in BODY_FIELDS if f not in body and f != "levels"]
            if missing:
                problems.append(f"{tag}: card body misses {missing}")
                continue
            new = _new_card(body, cards, "goedgekeurd", cv, rv.get("run_id") or "docent", name, at, note)
            cards.append(new)
            by_id[new["card_id"]] = new
            log.append(f"add {new['card_id']}")
        elif a in ("approve", "reject"):
            target = "goedgekeurd" if a == "approve" else "afgewezen"
            if c is not None:
                if c["status"] != "voorstel":
                    problems.append(f"{tag}: card {cid} has status {c['status']}; only a voorstel can be {a}d")
                    continue
                mark(c, target, note)
                log.append(f"{a} {cid}")
            elif p.get("retire"):
                old = by_id.get(p["retire"])
                if old is None or old["status"] != "goedgekeurd":
                    problems.append(f"{tag}: proposal {pid} retires {p['retire']}, which is not an approved card")
                    continue
                if a == "approve":
                    mark(old, "vervallen", note or f"vervallen op voorstel {pid}")
                    log.append(f"retire {old['card_id']} (proposal {pid})")
                else:
                    log.append(f"keep {old['card_id']} (retire proposal {pid} rejected)")
            else:
                new = _new_card(p, cards, target, cv, run_id, name, at, note, f"{run_id}:{pid}")
                cards.append(new)
                by_id[new["card_id"]] = new
                log.append(f"{a} {pid} -> {new['card_id']}")
        elif a == "edit":
            ch = e.get("changes") or {}
            bad = set(ch) - EDITABLE
            if not ch or bad:
                problems.append(f"{tag}: changes must be a non-empty subset of {sorted(EDITABLE)} (got {sorted(bad) or 'none'})")
                continue
            if p is not None:
                new = _new_card({**p, **ch}, cards, "goedgekeurd", cv, run_id, name, at, note, f"{run_id}:{pid}")
                cards.append(new)
                by_id[new["card_id"]] = new
                log.append(f"edit+approve {pid} -> {new['card_id']}")
            elif c["status"] == "voorstel":
                c.update(ch)
                mark(c, "goedgekeurd", note)
                log.append(f"edit+approve {cid}")
            elif c["status"] == "goedgekeurd":
                new = _new_card({**{f: c[f] for f in BODY_FIELDS if f in c}, **ch}, cards, "goedgekeurd", cv,
                                c["proposed_in"], name, at, note)
                new["replaces"] = cid
                new["sources"] = c["sources"] if "sources" not in ch else ch["sources"]
                cards.append(new)
                by_id[new["card_id"]] = new
                mark(c, "vervallen", note or f"vervangen door {new['card_id']}")
                c["replaced_by"] = new["card_id"]
                log.append(f"edit {cid} -> {new['card_id']} ({cid} vervallen)")
            else:
                problems.append(f"{tag}: card {cid} has status {c['status']}; it cannot be edited")
        elif a == "retire":
            if c is None or c["status"] != "goedgekeurd":
                problems.append(f"{tag}: only an approved card can be retired")
                continue
            mark(c, "vervallen", note)
            log.append(f"retire {cid}")
    if problems:
        sys.exit("[kennis review] nothing written:\n  " + "\n  ".join(problems))
    errs = validate_schema(doc, "misconception_cards.schema.json")
    if errs:
        sys.exit("[kennis review] refusing to write invalid misconcepten.json:\n  " + "\n  ".join(errs[:20]))
    if touched:
        merged = load_json(k.merged_path) if k.merged_path.exists() else {"cards": []}
        for g in sorted(touched):
            rg[g] = {"reviewed_at": at, "review": name,
                     "exams_seen": sorted({c["exam"] for c in merged["cards"] if g in c["group_ids"]})}
    save_json(k.cards_path, doc)
    keep = k.reviews / name
    if Path(review_path).resolve() != keep.resolve():
        save_json(keep, rv)
    st = Counter(c["status"] for c in cards)
    print(f"[kennis review] {k.subject}: {len(log)} entries applied from {name}; cards now "
          + ", ".join(f"{s} {st[s]}" for s in STATUSES if st[s]))
    for line in log:
        print(f"  {line}")


# ---------------------------------------------------------------------------------------------------------------
# scope (T1b) and proposals check
# ---------------------------------------------------------------------------------------------------------------

def _applies(card: dict, level: str | None) -> bool:
    return not card.get("levels") or level is None or level in card["levels"]


def build_scope(k: Kennis, run_dir: Path) -> tuple[dict, list[str]]:
    order = load_json(run_dir / "31_order.json")
    level = order.get("level")
    groups = k.criteria()
    doc = k.cards_doc()
    merged = load_json(k.merged_path) if k.merged_path.exists() else {"cards": []}
    old = load_json(k.old_path) if k.old_path.exists() else {"vragen": []}
    rg = doc.get("reviewed_groups", {})
    errors, out = [], []
    by_id = {c["card_id"]: c for c in doc["cards"]}
    for row in order["matrix"]:
        gid = row["group_id"]
        cards = [c for c in doc["cards"] if c["group_id"] == gid and c["status"] == "goedgekeurd" and _applies(c, level)]
        mech = [c for c in merged["cards"] if gid in c["group_ids"] and c["status"] == "actief"]
        reasons = []
        if len(cards) < 2:
            reasons.append(f"{len(cards)} goedgekeurde kaartjes (minder dan 2)")
        if gid in rg:
            new_exams = sorted({c["exam"] for c in mech} - set(rg[gid].get("exams_seen", [])))
            if new_exams:
                reasons.append("nieuwe examens sinds de laatste review: " + ", ".join(new_exams))
        focus, fcard = row.get("focus"), row.get("focus_card")
        if focus and not fcard:
            reasons.append("focus van de docent zonder kaartje")
        if fcard:
            fc = by_id.get(fcard)
            if fc is None or fc["status"] != "goedgekeurd" or fc["group_id"] != gid:
                errors.append(f"{gid}: focus_card {fcard} is not an approved card of this group")
        out.append({"group_id": gid, "goal": (groups.get(gid) or {}).get("goal", {}).get("text_student"),
                    "points": row["points"], "focus": focus, "focus_card": fcard, "cards": cards,
                    "rejected": [{"card_id": c["card_id"], "misconception": c["misconception"], "status": c["status"]}
                                 for c in doc["cards"] if c["group_id"] == gid and c["status"] in ("afgewezen", "vervallen")],
                    "mechanisms": mech,
                    "old_toets": [v for v in old["vragen"] if gid in v["group_ids"]],
                    "need": "propose" if reasons else "none", "need_reasons": reasons,
                    "last_review": (rg.get(gid) or {}).get("reviewed_at")})
    voc = [{"name": n, "description": m["description"], "layer": m["layer"], "example_skeleton": m["example_skeleton"]}
           for n, m in vocabulary(k).items()]
    scope = {"subject": k.subject, "run_id": run_dir.name, "built_at": today(), "criteria_version": doc["criteria_version"],
             "level": level, "vocabulary": voc, "groups": out, "pause_k": any(g["need"] == "propose" for g in out)}
    return scope, errors


def cmd_scope(k: Kennis, run_dir: Path) -> None:
    scope, errors = build_scope(k, run_dir)
    errs = validate_schema(scope, "kennis_scope.schema.json")
    if errs:
        sys.exit("[kennis scope] invalid result:" + "".join("\n  " + e for e in errs[:10]))
    if errors:
        sys.exit("[kennis scope] refusing:" + "".join("\n  " + e for e in errors))
    save_json(run_dir / "30_kennis.json", scope)
    print(f"[kennis scope] {len(scope['groups'])} leerdoelen -> {run_dir / '30_kennis.json'}; pauze K "
          + ("nodig" if scope["pause_k"] else "niet nodig"))
    for g in scope["groups"]:
        print(f"  {g['group_id']}: {len(g['cards'])} kaartjes, {len(g['mechanisms'])} mechanismen, need {g['need']}"
              + (f" ({'; '.join(g['need_reasons'])})" if g["need_reasons"] else ""))


def cmd_set_focus(k: Kennis, run_dir: Path) -> None:
    """After pause K: put the approved card made from a for_focus proposal of this run into the matrix row (D10)."""
    op = run_dir / "31_order.json"
    order = load_json(op)
    pp = run_dir / "30_kennis.proposals.json"
    focus_props = {}
    if pp.exists():
        for p in load_json(pp)["proposals"]:
            if p.get("for_focus"):
                focus_props.setdefault(p["group_id"], []).append(f"{run_dir.name}:{p['proposal_id']}")
    cards = k.cards_doc()["cards"]
    changed, open_rows = [], []
    for row in order["matrix"]:
        if not row.get("focus") or row.get("focus_card"):
            continue
        refs = focus_props.get(row["group_id"], [])
        hit = [c for c in cards if c.get("from_proposal") in refs and c["status"] == "goedgekeurd"]
        if len(hit) == 1:
            row["focus_card"] = hit[0]["card_id"]
            changed.append(f"{row['group_id']} -> {hit[0]['card_id']}")
        else:
            open_rows.append(f"{row['group_id']}: {len(hit)} approved focus cards from this run")
    if changed:
        save_json(op, order)
    for c in changed:
        print(f"  focus_card {c}")
    if open_rows:
        sys.exit("[kennis set-focus] focus without a card (ask the teacher which approved card carries it):"
                 + "".join("\n  " + x for x in open_rows))
    print(f"[kennis set-focus] {len(changed)} focus rows set in {op}")


def cmd_record_use(k: Kennis, run_dir: Path, teacher_file: str | None) -> None:
    """After T6 (and after a teacher review): append per card where it was used, whether the vraag caught it and,
    with --teacher, the teacher's verdict (specs/38 §3.2 used_in). Idempotent per toets_id + vraag_id."""
    from kcommon import intent_of
    tj = run_dir / "output" / "toets.json"
    if not tj.exists():
        sys.exit(f"[kennis record-use] {tj} missing: run export_toets.py first")
    toets_id = load_json(tj)["toets_id"]
    bp = load_json(run_dir / "32_blueprint.json")
    mp = run_dir / "34_misconcept_check.json"
    mc = {r["vraag_id"]: r for o in load_json(mp)["opgaven"] for r in o["vragen"]} if mp.exists() else {}
    teacher = {}
    if teacher_file:
        for x in load_json(teacher_file)["items"]:
            if x.get("vraag_id") and x.get("oordeel") in ("goed", "aanpassen", "weg") and x.get("origin", "nieuw") == "nieuw":
                teacher[x["vraag_id"]] = (x["oordeel"], x.get("opmerking") or None)
    doc = k.cards_doc()
    by_id = {c["card_id"]: c for c in doc["cards"]}
    n, unknown = 0, []
    for o in bp["opgaven"]:
        for v in o["vragen"]:
            cid = intent_of(v)["misconcept"]
            if not cid:
                continue
            c = by_id.get(cid)
            if c is None:
                unknown.append(f"{v['vraag_id']}: {cid}")
                continue
            old = next((u for u in c["used_in"] if u["toets_id"] == toets_id and u["vraag_id"] == v["vraag_id"]), None)
            t = teacher.get(v["vraag_id"])
            entry = {"toets_id": toets_id, "vraag_id": v["vraag_id"],
                     "catches": (mc.get(v["vraag_id"]) or {}).get("catches") or (old or {}).get("catches"),
                     "teacher": t[0] if t else (old or {}).get("teacher"),
                     "note": t[1] if t and t[1] else (old or {}).get("note")}
            c["used_in"] = [u for u in c["used_in"] if u is not old] + [entry]
            n += 1
    if unknown:
        sys.exit("[kennis record-use] cards not in misconcepten.json: " + "; ".join(unknown))
    errs = validate_schema(doc, "misconception_cards.schema.json")
    if errs:
        sys.exit("[kennis record-use] refusing to write:" + "".join("\n  " + e for e in errs[:10]))
    save_json(k.cards_path, doc)
    print(f"[kennis record-use] {k.subject}: {n} uses of {toets_id} recorded" + (f", {len(teacher)} teacher verdicts" if teacher else ""))


def cmd_check_proposals(k: Kennis, run_dir: Path) -> None:
    r = Report("kennis check-proposals")
    pp = run_dir / "30_kennis.proposals.json"
    sp = run_dir / "30_kennis.json"
    if not pp.exists() or not sp.exists():
        r.fail("KP1", f"missing {pp.name if not pp.exists() else sp.name}")
        r.print_and_exit()
    d = load_json(pp)
    for e in validate_def(d, "misconception_cards.schema.json", "proposals")[:10]:
        r.fail("KP1", e)
    if r.failed:
        r.print_and_exit()
    scope = {g["group_id"]: g for g in load_json(sp)["groups"]}
    groups = k.criteria()
    ids = [p["proposal_id"] for p in d["proposals"]]
    for x in sorted({i for i in ids if ids.count(i) > 1}):
        r.fail("KP2", f"proposal id {x} occurs more than once")
    if d["run_id"] != run_dir.name:
        r.fail("KP2", f"run_id {d['run_id']} differs from the run {run_dir.name}")

    def norm(t: str) -> str:
        return " ".join(t.lower().split())

    for p in d["proposals"]:
        w, gid = p["proposal_id"], p["group_id"]
        g = scope.get(gid)
        if g is None:
            r.fail("KP3", f"{w}: group {gid} is not in the matrix")
            continue
        if g["need"] != "propose":
            r.warn("KP3", f"{w}: group {gid} did not need proposals")
        own = {x["criterion_id"] for x in (groups.get(gid) or {}).get("criteria", [])}
        for c in p["criteria"]:
            if own and c not in own:
                r.fail("KP3", f"{w}: criterion {c} is not a criterion of {gid}")
        if p.get("for_focus") and not g.get("focus"):
            r.fail("KP3", f"{w}: for_focus, but {gid} has no focus in the matrix")
        if p.get("retire"):
            if p["retire"] not in {c["card_id"] for c in g["cards"]}:
                r.fail("KP4", f"{w}: retire {p['retire']} is not an approved card of {gid}")
        else:
            for c in g["cards"] + g.get("rejected", []):
                if norm(c["misconception"]) == norm(p["misconception"]):
                    r.fail("KP4", f"{w}: repeats card {c['card_id']}")
    for gid, g in scope.items():
        if g.get("focus") and not g.get("focus_card") and not any(p["group_id"] == gid and p.get("for_focus") for p in d["proposals"]):
            r.fail("KP5", f"{gid}: the teacher's focus has no card and no for_focus proposal")
        if g["need"] == "propose" and not any(p["group_id"] == gid for p in d["proposals"]):
            r.info("KP5", f"{gid} needed proposals but got none (record it in the review as groups_reviewed)")
    r.info("KP5", f"{len(d['proposals'])} proposals for {len({p['group_id'] for p in d['proposals']})} groups")
    r.print_and_exit()


# ---------------------------------------------------------------------------------------------------------------
# report
# ---------------------------------------------------------------------------------------------------------------

def _src(x: dict) -> str:
    """A source as one phrase: the ref, prefixed by its kind unless the ref already says it, plus p when not in the ref."""
    ref = x["ref"]
    label = {"oude_toets": "oude toets"}.get(x["kind"], x["kind"])
    txt = ref if ref.lower().startswith(label) else f"{label}: {ref}"
    if x.get("p_value") is not None and "p " not in ref:
        txt += f" (p {_p(x['p_value'])})"
    return txt


def _p(v) -> str:
    return "–" if v is None else f"{v:.2f}".replace(".", ",")


def cmd_report(k: Kennis, run_dir: Path | None) -> None:
    groups = k.criteria()
    doc = k.cards_doc()
    merged = load_json(k.merged_path) if k.merged_path.exists() else {"cards": []}
    old = load_json(k.old_path) if k.old_path.exists() else {"vragen": []}
    proposals, scope = [], None
    if run_dir is not None:
        pp = run_dir / "30_kennis.proposals.json"
        if pp.exists():
            proposals = load_json(pp)["proposals"]
        order = run_dir / "31_order.json"
        if order.exists():
            scope = [m["group_id"] for m in load_json(order).get("matrix", [])]
    gids = scope or sorted({c["group_id"] for c in doc["cards"]} | {g for c in merged["cards"] for g in c["group_ids"]}
                           | {p["group_id"] for p in proposals})
    L = [f"# Kenniskaartjes {k.subject}", ""]
    if run_dir is not None:
        L += [f"Run `{run_dir.name}`; alleen de leerdoelen van de toetsmatrijs.", ""]
    st = Counter(c["status"] for c in doc["cards"])
    L += [f"Misconcepten: {st['goedgekeurd']} goedgekeurd, {st['voorstel']} voorstel, {st['afgewezen']} afgewezen, "
          f"{st['vervallen']} vervallen. Mechanismekaartjes: {len(merged['cards'])} uit {len(merged.get('exams', []))} examens.", ""]
    for gid in gids:
        g = groups.get(gid)
        goal = (g or {}).get("goal", {}).get("text_student", "")
        L += [f"## {gid} — {goal}", ""]
        mine = [c for c in doc["cards"] if c["group_id"] == gid]
        L += ["### Misconcepten", ""]
        for s in ("goedgekeurd", "voorstel"):
            for c in [c for c in mine if c["status"] == s]:
                use = Counter(u.get("teacher") for u in c["used_in"] if u.get("teacher"))
                catches = Counter(u.get("catches") for u in c["used_in"] if u.get("catches"))
                usage = ""
                if c["used_in"]:
                    usage = (f" · gebruikt {len(c['used_in'])}× (vangt: "
                             + ", ".join(f"{n}× {x}" for x, n in catches.items()) + "; oordeel docent: "
                             + (", ".join(f"{n}× {x}" for x, n in use.items()) or "–") + ")")
                L += [f"- **{c['card_id']}** ({s}, bewijs {c['evidence_strength']}){usage}",
                      f"  - Misconcept: {c['misconception']}",
                      f"  - Typisch fout antwoord: {c['typical_wrong_answer']}",
                      f"  - Vangvraag: {c['catching_question']}",
                      "  - Bronnen: " + "; ".join(_src(x) for x in c["sources"])]
        gone = [c for c in mine if c["status"] in ("afgewezen", "vervallen")]
        if gone:
            L.append("- Afgewezen of vervallen: " + ", ".join(f"{c['card_id']} ({c['status']})" for c in gone))
        if not mine:
            L.append("- (nog geen kaartjes)")
        mine_p = [p for p in proposals if p["group_id"] == gid]
        if mine_p:
            L += ["", "### Nieuwe voorstellen (pauze K)", ""]
            for p in mine_p:
                if p.get("retire"):
                    L.append(f"- **{p['proposal_id']}**: laat {p['retire']} vervallen — {p['misconception']}")
                    continue
                L += [f"- **{p['proposal_id']}** (bewijs {p['evidence_strength']})",
                      f"  - Misconcept: {p['misconception']}",
                      f"  - Typisch fout antwoord: {p['typical_wrong_answer']}",
                      f"  - Vangvraag: {p['catching_question']}"]
        mech = [c for c in merged["cards"] if gid in c["group_ids"] and c["status"] == "actief"]
        L += ["", "### Examenmechanismen", ""]
        if mech:
            L += ["| examen | vraag | p | mechanisme | denkstap |", "|---|---|---|---|---|"]
            for c in sorted(mech, key=lambda c: (c["p_value"] is None, c["p_value"] or 0)):
                L.append(f"| {c['exam']} | {c['vraag']} | {_p(c['p_value'])} | {c['mechanism']} | {c['move']} |")
        else:
            L.append("- (geen)")
        ov = [v for v in old["vragen"] if gid in v["group_ids"]]
        if ov:
            L += ["", "### Oude toetsen", ""]
            for v in ov:
                mark = f" — **{v['docent_oordeel']}**" if v.get("docent_oordeel") else ""
                L.append(f"- {v['toets']} {v['vraag']} ({v['form']}, p {_p(v.get('score_p'))}){mark}: {v['what_it_asks']}")
        L.append("")
    out = (run_dir / "output" if run_dir else k.dir / "output") / "kennis-kaartjes.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")
    print(f"[kennis report] {len(gids)} leerdoelen -> {out}")


# ---------------------------------------------------------------------------------------------------------------
# vocabulary
# ---------------------------------------------------------------------------------------------------------------

def cmd_vocabulary(k: Kennis) -> None:
    for n, m in vocabulary(k, active_only=False).items():
        print(f"{n}   [{m['layer']}{'' if m['status'] == 'active' else ', ' + m['status']}]")


def cmd_mechanism_add(k: Kennis, did: str, entries_path: str) -> None:
    dp = k.subjects / k.subject / "decisions.json"
    if not dp.exists():
        sys.exit(f"no decisions file for subject '{k.subject}'")
    dec = next((d for d in load_json(dp)["decisions"] if d["id"] == did), None)
    if not dec:
        sys.exit(f"decision {did} not found in {dp}")
    if dec["status"] != "answered":
        sys.exit(f"decision {did} has status {dec['status']!r}; only an answered decision can add mechanisms")
    base_names = {m["name"] for m in load_json(k.base)["mechanisms"]}
    new = load_json(entries_path)
    clash = [m["name"] for m in new if m["name"] in base_names]
    if clash:
        sys.exit(f"refusing: {clash} already in the base vocabulary")
    data = load_json(k.vak_path) if k.vak_path.exists() else {"subject": k.subject, "entries": []}
    names = {m["name"] for m in new}
    kept = [e for e in data["entries"] if e["decision"] != did and e["name"] not in names]
    data["entries"] = kept + [{"name": m["name"], "description": m["description"], "example_skeleton": m["example_skeleton"],
                               "status": m.get("status", "active"), "source": m.get("source"), "decision": did,
                               "added_at": today()} for m in new]
    errs = validate_def(data, "mechanisms.schema.json", "subject_layer")
    if errs:
        sys.exit("refusing to write invalid mechanismen_vak.json:\n  " + "\n  ".join(errs))
    save_json(k.vak_path, data)
    print(f"[kennis] {k.subject}: {len(new)} mechanisms from {did}; {len(data['entries'])} subject mechanisms")


def cmd_mechanism_resolve(k: Kennis, did: str, map_path: str) -> None:
    """Rebind NIEUW cards to the vocabulary name an *answered* decision chose: map.json = {"<proposal name>":
    "<base or subject mechanism>"}. The proposal name stays in mechanism_detail; resolved proposals leave
    proposed_mechanisms."""
    dp = k.subjects / k.subject / "decisions.json"
    dec = next((d for d in load_json(dp)["decisions"] if d["id"] == did), None) if dp.exists() else None
    if not dec or dec["status"] != "answered":
        sys.exit(f"decision {did} is not an answered decision of {k.subject}")
    mapping = load_json(map_path)
    voc = {m["name"] for m in load_json(k.base)["mechanisms"]}
    if k.vak_path.exists():
        voc |= {e["name"] for e in load_json(k.vak_path)["entries"] if e["status"] == "active"}
    unknown = sorted({t for t in mapping.values() if t not in voc})
    if unknown:
        sys.exit(f"refusing: target mechanism(s) not in the vocabulary: {unknown}")
    n_cards = 0
    for p in sorted(k.mech_dir.glob("*.json")):
        d = load_json(p)
        changed = False
        for c in d["cards"]:
            if c["mechanism"] == "NIEUW" and c.get("mechanism_detail") in mapping:
                c["mechanism"] = mapping[c["mechanism_detail"]]
                n_cards += 1
                changed = True
        before = len(d.get("proposed_mechanisms") or [])
        d["proposed_mechanisms"] = [m for m in d.get("proposed_mechanisms") or [] if m.get("name") not in mapping]
        if changed or len(d["proposed_mechanisms"]) != before:
            d["notes"] = ((d.get("notes") or "") + f" NIEUW-voorstellen opgelost via {did}.").strip()
            save_json(p, d)
    print(f"[kennis] {k.subject}: {n_cards} NIEUW cards rebound via {did}")



def cmd_rebind(k: Kennis) -> None:
    r = Report("kennis:rebind")
    reg = k.register()
    new = reg.get("criteria_run")
    doc = k.cards_doc()
    old = doc["criteria_version"]
    if not new or old == new:
        r.info("KR", f"cards already bound to {old!r}; nothing to do")
        r.print_and_exit()
    groups = k.criteria()
    crit = {c["criterion_id"] for g in groups.values() for c in g["criteria"]}
    changed: set[str] = set()
    mp = ROOT / "runs" / new / "05_revision_meaning.json"
    if mp.exists():
        changed = {m["criterion_id"] for m in load_json(mp)["criteria"] if m["meaning"] == "changed"}
    n_dead = 0
    for c in doc["cards"]:
        if c["status"] in ("vervallen", "afgewezen"):
            continue
        gone = [x for x in c["criteria"] if x not in crit]
        if c["group_id"] not in groups or gone:
            c["status"] = "vervallen"
            c["review_note"] = ((c.get("review_note") or "") +
                                f" Vervallen bij herkoppeling naar {new}: {', '.join(gone) or c['group_id']} bestaat niet meer.").strip()
            n_dead += 1
            r.warn("KR", f"{c['card_id']}: vervallen ({', '.join(gone) or c['group_id']} missing)")
        elif set(c["criteria"]) & changed:
            r.warn("KR", f"{c['card_id']}: criteria {sorted(set(c['criteria']) & changed)} changed meaning in {new}; review")
    doc["criteria_version"] = new
    save_json(k.cards_path, doc)
    r.info("KR", f"{len(doc['cards'])} cards moved from {old} to {new}; {n_dead} vervallen")
    r.print_and_exit()


def main(argv: list[str]) -> None:
    if len(argv) < 3:
        print(__doc__)
        sys.exit(2)
    rest = argv[3:]

    def opt(flag: str) -> str | None:
        return rest[rest.index(flag) + 1] if flag in rest else None

    k = Kennis(argv[2], Path(opt("--subjects")) if opt("--subjects") else None,
               Path(opt("--base")) if opt("--base") else None)
    cmd = argv[1]
    pos = [a for i, a in enumerate(rest) if not a.startswith("--") and (i == 0 or not rest[i - 1].startswith("--"))]
    if cmd == "validate":
        cmd_validate(k, Path(opt("--texts")) if opt("--texts") else None)
    elif cmd == "review" and pos:
        cmd_review(k, pos[0])
    elif cmd == "merge":
        cmd_merge(k)
    elif cmd == "report":
        cmd_report(k, Path(opt("--run")) if opt("--run") else None)
    elif cmd == "vocabulary":
        cmd_vocabulary(k)
    elif cmd == "mechanism-add" and len(pos) >= 2:
        cmd_mechanism_add(k, pos[0], pos[1])
    elif cmd == "mechanism-resolve" and len(pos) >= 2:
        cmd_mechanism_resolve(k, pos[0], pos[1])
    elif cmd == "scope" and pos:
        cmd_scope(k, Path(pos[0]))
    elif cmd == "record-use" and pos:
        cmd_record_use(k, Path(pos[0]), opt("--teacher"))
    elif cmd == "set-focus" and pos:
        cmd_set_focus(k, Path(pos[0]))
    elif cmd == "check-proposals" and pos:
        cmd_check_proposals(k, Path(pos[0]))
    elif cmd == "rebind":
        cmd_rebind(k)
    else:
        print(__doc__)
        sys.exit(2)


if __name__ == "__main__":
    main(sys.argv)
