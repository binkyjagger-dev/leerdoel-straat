"""Shared helpers for the knowledge-driven toets (specs/38): the blueprint intent object and the trap of a vraag."""
from __future__ import annotations

import re
from pathlib import Path

from tcommon import load_json

INTENT_KEYS = ("text", "misconcept", "mechanism", "mechanism_example", "no_misconcept_reason")


def intent_of(v: dict) -> dict:
    """The vraag's intent as an object; a legacy string intent becomes {text: <string>} (specs/38 §5.2)."""
    it = v.get("intent")
    if isinstance(it, dict):
        return {k: it.get(k) for k in INTENT_KEYS}
    return {"text": it or "", "misconcept": None, "mechanism": None, "mechanism_example": None,
            "no_misconcept_reason": None}


def intent_text(v: dict) -> str:
    return intent_of(v)["text"]


def kennis_scope(run_dir: Path) -> dict | None:
    """R/30_kennis.json when the run uses subject knowledge (T1b ran), else None (a pre-specs/38 run)."""
    p = Path(run_dir) / "30_kennis.json"
    return load_json(p) if p.exists() else None


EXAMPLE_RE = re.compile(r"^([a-z]+-[0-9]{4}-tv[1-3])\s+v([0-9]+)$")


def parse_example(ref: str | None) -> tuple[str, int] | None:
    """'vwo-2025-tv1 v12' -> ('vwo-2025-tv1', 12)."""
    m = EXAMPLE_RE.match((ref or "").strip())
    return (m.group(1), int(m.group(2))) if m else None


def cv_rule_ok(rule: str) -> bool:
    """A cv rule in CvTE form (specs/38 IT13): 'Als …, het eerste scorepunt niet toekennen.' or '… geen scorepunten toekennen.'"""
    r = " ".join(rule.split()).lower()
    if not r.startswith("als ") or "," not in r:
        return False
    return ("scorepunt" in r and "niet toekennen" in r) or bool(re.search(r"\bgeen scorepunt(en)?\b.*\btoekennen", r))


def norm_conclusion(t: str | None) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (t or "").lower()).split())
