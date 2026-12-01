#!/usr/bin/env python3
"""Exercise every script on the synthetic fixture (cross-platform; no bash needed).

Usage: python tests/run_fixture.py
Copies the fixture to a temp dir so the fixture itself stays clean. Exit code 1 on any failure.
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
PY = sys.executable


def run(label: str, *args: str, allow_fail: bool = False) -> bool:
    print(f"== {label}")
    r = subprocess.run([PY, *args], cwd=ROOT, text=True, capture_output=True, encoding="utf-8", errors="replace")
    print(r.stdout, end="")
    if r.returncode != 0 and not allow_fail:
        print(r.stderr, end="")
        print(f"!! FAILED: {label}")
        return False
    if r.returncode != 0:
        print("(non-zero exit expected here)")
    return True


def check_merge() -> bool:
    """The fixture verb table must reclassify 'opstellen' to toepassen and leave unlisted verbs generic."""
    print("== merge semantics (fixture verb table over generic)")
    sys.path.insert(0, str(ROOT / "scripts"))
    from common import GENERIC_VERBS, load_json, merge_verb_rules, stem_verb  # noqa: E402
    eff = merge_verb_rules(load_json(GENERIC_VERBS), load_json(ROOT / "tests" / "fixtures" / "verb_table.json"), "fixture")
    checks = {
        "opstellen -> toepassen": "opstellen" in eff["verbs"]["toepassen"] and not any(stem_verb(v) == "opstellen" for v in eff["verbs"]["creëren"]),
        "indelen -> analyseren only": [l for l, vs in eff["verbs"].items() if "indelen" in vs] == ["analyseren"],
        "hint opstellen = toepassen": eff["source_verb_hints"]["opstellen"] == "toepassen",
        "unlisted verb stays generic": "berekenen" in eff["verbs"]["toepassen"] and "uitleggen" in eff["verbs"]["begrijpen"],
        "forbidden verbs kept": "weten" in eff["forbidden_criterion_verbs"],
        "overrides recorded": any(o["verb"] == "opstellen" and o["changed"] for o in eff["_effective"]["overrides"]),
    }
    for k, v in checks.items():
        print(f"  {'ok  ' if v else 'FAIL'} {k}")
    if not all(checks.values()):
        print("!! FAILED: merge semantics")
    return all(checks.values())


def check_revise(base: Path, s: str) -> bool:
    """Revision mode (specs/03 §6): a reworded goal passes RV1–RV4; a dropped criterion without ruling fails RV2."""
    sys.path.insert(0, str(ROOT / "scripts"))
    from common import load_json, save_json  # noqa: E402
    rev = base.parent / "rev"
    ok = run("revise prepare", f"{s}/revise.py", "prepare", str(base), str(rev), "--subject", "economie")
    groups = load_json(rev / "04_groups_student.base.json")["groups"]
    g = groups[0]
    uid, gid = g["unit_id"], g["group_id"]
    save_json(rev / "00_feedback.json", {
        "base_run": base.name, "subject": "economie", "source_file": "fixture.docx", "read_back_at": "2026-12-01",
        "items": [{"fb_id": "fb-01", "from": "XX", "quote": "Werkwijze hoort niet in het leerdoel.", "targets": [gid],
                   "kind": "instruction", "literal": None, "proposal": None, "ruling": "Akkoord.", "ruled_by": "docent",
                   "action": "change", "instruction": "Shorten the goal."}]})
    ok &= run("revise validate", f"{s}/revise.py", "validate", str(rev))
    unit = [json_copy(x) for x in groups if x["unit_id"] == uid]
    for x in unit:
        x["goal"]["text_student"] = None
        for c in x["criteria"]:
            c["text_student"] = None
    unit[0]["goal"]["text_expert"] = "De leerling kan verklaren hoe het marktevenwicht ontstaat."
    save_json(rev / "03_groups_raw" / f"{uid}.json", {"groups": unit})
    ok &= run("revise merge", f"{s}/revise.py", "merge", str(rev))
    redo = load_json(rev / "redo_student.rev.json")["group_ids"]
    good = redo == [gid]
    print(f"  {'ok  ' if good else 'FAIL'} only {gid} is marked changed ({redo})")
    ok &= good
    changed = json_copy(next(x for x in groups if x["group_id"] == gid))
    changed["goal"]["text_expert"] = unit[0]["goal"]["text_expert"]
    changed["goal"]["text_student"] = "Ik kan uitleggen hoe het marktevenwicht ontstaat."
    save_json(rev / "04_groups_student.changed.json", {"groups": [changed]})
    ok &= run("revise assemble", f"{s}/revise.py", "assemble", str(rev))
    ok &= run("revise check (pass)", f"{s}/revise.py", "check", str(rev))
    ok &= run("revise report", f"{s}/revise.py", "report", str(rev))
    ok &= run("revise ripple", f"{s}/revise.py", "ripple", str(rev), "--subject", "economie")
    # a criterion dropped without a ruling must fail RV2
    cur = load_json(rev / "04_groups_student.json")
    cur["groups"][0]["criteria"] = cur["groups"][0]["criteria"][:-1]
    save_json(rev / "04_groups_student.json", cur)
    r = subprocess.run([PY, f"{s}/revise.py", "check", str(rev)], cwd=ROOT, text=True, capture_output=True,
                       encoding="utf-8", errors="replace")
    bad = r.returncode != 0 and "RV2" in r.stdout
    print(f"  {'ok  ' if bad else 'FAIL'} dropped criterion without ruling fails RV2")
    return ok and bad


def json_copy(x):
    import json
    return json.loads(json.dumps(x))


def main() -> int:
    tmp = Path(tempfile.mkdtemp())
    r = tmp / "run"
    shutil.copytree(ROOT / "tests" / "fixtures" / "run", r)
    (r / "04_groups_student.template.json").rename(r / "04_groups_student.json")
    (r / "05_verification.round1.template.json").rename(r / "05_verification.round1.json")
    s = "scripts"
    ok = True
    ok &= run("decisions snapshot", f"{s}/decisions.py", "snapshot", "economie", str(r))
    ok &= run("validate source_units", f"{s}/validate.py", "source_units", f"{r}/01_source_units.json")
    ok &= run("validate plan", f"{s}/validate.py", "plan", f"{r}/02_plan.json", f"{r}/01_source_units.json")
    ok &= run("merge", f"{s}/merge_groups.py", str(r))
    ok &= run("validate groups", f"{s}/validate.py", "groups", f"{r}/03_groups_raw.json", f"{r}/01_source_units.json", f"{r}/02_plan.json")
    ok &= run("bloom_check --write", f"{s}/bloom_check.py", f"{r}/03_groups_raw.json", f"{r}/02_plan.json", "--write")
    ok &= run("bloom_check --subject economie (generic table)", f"{s}/bloom_check.py", f"{r}/03_groups_raw.json", f"{r}/02_plan.json", "--subject", "economie")
    ok &= run("verb_table validate", f"{s}/verb_table.py", "validate", str(ROOT / "tests" / "fixtures" / "verb_table.json"))
    ok &= run("verb_table diff (vs generic)", f"{s}/verb_table.py", "diff", str(ROOT / "tests" / "fixtures" / "verb_table.json"), "--subject", "economie", "--out", f"{r}/verb_diff.json")
    ok &= run("verb_table effective economie", f"{s}/verb_table.py", "effective", "economie", "--out", f"{r}/bloom_verbs_effective.json")
    ok &= run("verb_table install refuses without answered decision", f"{s}/verb_table.py", "install", "economie", str(ROOT / "tests" / "fixtures" / "verb_table.json"), "--decision", "econ-999", allow_fail=True)
    ok &= check_merge()
    ok &= run("student_language_check", f"{s}/student_language_check.py", f"{r}/04_groups_student.json", f"{r}/03_groups_raw.json")
    ok &= run("coverage", f"{s}/coverage.py", f"{r}/01_source_units.json", f"{r}/04_groups_student.json", f"{r}/02_plan.json", "--out", f"{r}/coverage.json")
    ok &= run("validate verification", f"{s}/validate.py", "verification", f"{r}/05_verification.round1.json", f"{r}/04_groups_student.json")
    ok &= run("apply_verdicts (repair expected)", f"{s}/apply_verdicts.py", str(r), "1", allow_fail=True)
    ok &= run("export", f"{s}/export.py", str(r))
    ok &= run("validate verification --partial", f"{s}/validate.py", "verification", f"{r}/05_verification.round1.json", f"{r}/04_groups_student.json", "--partial")
    ok &= check_revise(r, s)
    print()
    print("Output in", r / "output", ":", sorted(p.name for p in (r / "output").iterdir()))
    print("\nRESULT:", "OK" if ok else "FAILED")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
