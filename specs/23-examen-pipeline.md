# 23 — Examen-straat pipeline

## 1. Command

`/examen <exam-folder> [<exam-folder> ...] --subject <slug> [--from <generate-run-id>] [--run-id <id>] [--rebuild]`

- Each `<exam-folder>` holds one exam's PDFs (21 §1); a parent folder with one
  subfolder per exam is expanded.
- `--from`: the `/generate` run whose `04_groups_student.json` provides the criteria.
  When the bank exists, `--from` must equal its `criteria_run` (else stop with a
  message); when it does not, `--from` creates it.
- `--rebuild --from <new run>`: start a new bank for new criteria (decision 20 §5.3):
  the old bank is moved to `examenbank.<old criteria_run>/`; every exam in the old
  register is re-ingested from its `files` and re-judged in this run.
- `--run-id` default `YYYYMMDD-HHMM-examen-<subject>`.
- `--replace`: exams already in the bank are replaced (25 §2). Without it the
  orchestrator asks the user once, before any agent runs, whether to replace or skip
  them.
- Criteria source: `runs/<criteria_run>/04_groups_student.json` and
  `01_source_units.json`; when that run folder is gone (runs are git-ignored) and the
  bank exists, the bank's own copies `criteria.json` / `source_units.json`.

Run folder `runs/<run_id>/`: `run.json`, `text/` (git-ignored), artefacts 20–25.
`run.json`: `{run_id, subject, criteria_run, exams: [exam_id], judge_batch: 4,
max_repair_rounds: 1, status, started_at}`.

## 2. Roles and files

| # | Role | Reads | Writes | Kind |
|---|---|---|---|---|
| E0 | setup | args, bank register | `run.json`, `20_criteria.json` (copy of the run's `04_groups_student.json`), `20_source_units.json` (copy of `01_source_units.json`, for subdomein/domein) | orchestrator |
| E1 | `exam_text.py` + `exam-ingest` | PDFs | `21_exam_units.json`, `text/*`, `21_ingest_notes.md` | script + agent (sonnet) |
| E1b | `intake` (exam mode) | units, notes, criteria, profile, decisions | `21b_intake_questions.json` → pause → `decisions.json` | agent (opus) |
| E2 | `exam_candidates.py` | units, criteria | `22_candidates.json` | script |
| E3 | `exam-judge` ×2 | one opgave: its questions, scorepunten, sources, candidates | `23_judgements.{A,B}/<opgave>.json` | agents (opus), fresh, parallel |
| E4 | `exam_merge.py`, `check_exam_mappings.py` | judgements, units, criteria | `24_mappings.json`, `24_findings.json` | scripts |
| E5 | `mapping-verifier` (exam mode) | units, text, criteria, mappings | `25_verification.json` | agent (opus), fresh |
| E5r | `exam-judge` R | disputed / missing scorepunten + reasons | `23_judgements.R/<opgave>.json` | agent, one round |
| E6 | `bank_add.py`, `bank_export.py` | mappings, verification, units | `subjects/<s>/examenbank/…` | scripts |

## 3. Steps

- **E1.** `exam_text.py` per exam, then one `exam-ingest` per exam (sequentially: they edit the same units file) to
  resolve `parse_issues`; `validate_exam.py` must pass (21 §6).
- **E1b.** One pause for all exams of the run. Typical exam-mode questions: syllabus
  version the exam was written for (`syllabus_note`); content in the exam that the
  current syllabus no longer has; exam terms that differ from criterion terms
  (glossary); duplicate exam ids. Answers via `decisions.py` (`scope: exam_id` when
  exam-specific); snapshot into the run.
- **E2.** Per scorepunt, rank all criteria by term overlap (idf over criteria) between
  the criterion (expert text + goal + concepts) and: scorepunt text ×3, question text
  ×2, opgave context and named sources ×1. Top 8, at least 3 when any score > 0.
  Judges may link any other criterion and say why.
- **E3.** Per opgave two judges (`A`, `B`) as separate Agent calls in the same
  message; up to `judge_batch` opgaven per message. Python command and decisions
  snapshot are passed in the prompt.
- **E4.** Merge per 22 §4; checks per 24 §1 must pass.
- **E5.** Verifier (exam mode, 24 §3), then `check_exam_mappings.py --verification`.
  Repair once: disputed links and `missing_links`, grouped by opgave, one `exam-judge`
  R per opgave; copy `24_mappings.json` → `24_mappings.round1.json`; rerun E4.
  Verifier `proposed_decisions` → `decisions.py add` (open).
- **E6.** `bank_add.py R` merges the run's exams into the bank (25 §2);
  `bank_export.py <subject>` rebuilds `examenbank/output/` from the whole bank.
  `exam_sample.py R` writes `R/output/steekproef.md` for the teacher: 10 `high`
  links and 10 `low`/`medium` links (low first), seeded on the run id, each with
  the scorepunt line from the correctievoorschrift, the quote, the judges, the
  verifier, and four J/N questions (right criterion? right Bloom? quote carries the
  ask? would a student practising this criterion be helped by this question?).
  It stays in the run folder (it contains correctievoorschrift text).
  `status: done`.

## 4. Report (≤ 10 lines)

Exams added, scorepunten and points linked / unlinked per exam, confidence split,
Bloom split, findings (buiten huidige syllabus, boven/onder criterium), disputes left,
bank size (exams), paths.

## 5. Rules

Paths not contents in prompts. The orchestrator never writes a link, quote or point.
Keep every intermediate file. Exam text never leaves the run folder.

## 6. Rebind to a revised criteria run (decided 2026-12-01)

**Why.** Decision 20 §5.3 rebuilds the whole bank for new criteria. A *revision* run
(specs/03 §6) keeps every criterion id and writes, per criterion it touched, whether the
meaning stayed the same. Re-judging 13 exams to move a handful of links wastes ~200
agent calls and puts verified links at risk. For a revision run the bank is **rebound**
instead; a fresh `/generate` run still needs `--rebuild`.

`/examen --rebind --to <revision_run> --subject <s>`; only when `runs/<revision_run>/run.json`
has `mode: revision` and `base_run` equal to the bank's `criteria_run`.

**Scope** (deterministic, `bank_rebind.py prepare`) — a scorepunt is re-judged when:
- RB-a its `criterion_id` or an `also_touches` id is `changed` in `05_revision_meaning.json`
  or retired in `00_feedback.json`;
- RB-b a `new` criterion ranks in the top 5 of its candidates (E2 recomputed against the
  revised criteria).
- RB-c it belongs to a question with an RB-a or RB-b scorepunt (the points of one question are judged together).
Every other link moves unchanged: its criterion tests the same thing.

**Steps** (`R` = `runs/<id>-examen-<s>-rebind`):
1. `bank_rebind.py prepare <s> --to <revision_run> R`: `run.json` (`criteria_run` = the
   revision run, `rebind_from` = the old one), `20_criteria.json`, `20_source_units.json`,
   the units and `text/` of every bank exam (from the runs in `added_by_run`),
   `22_candidates.json` for all of them, `rebind_scope.json` (scorepunten + reason), and
   `21_exam_units.json` cut down to the opgaven that hold a scope scorepunt.
2. E3–E5 on those opgaven as usual (EP2, whole-exam sums, is skipped: the run holds part of each exam; RB1 checks it at apply) (judges A/B per opgave, merge, checks, verifier on the
   scope scorepunten, one repair round). Decisions snapshot as in E1b; no intake.
3. `bank_rebind.py apply R`: the old bank is copied to `examenbank.<old criteria_run>/`
   (kept, committed); per exam, scope scorepunten take the new link, all others keep
   theirs; `criteria_run` moves to the revision run in the register, every links and
   labels file; `criteria.json`/`source_units.json` are replaced. RB3: a mechanism card (E8) of a
   re-judged vraag takes the vraag's new primary criteria; its mechanism text is not touched. RB1: every exam still
   sums to `max_score`; RB2: every linked id exists in the new criteria.
4. `kennis.py rebind <s>` moves misconception cards to the new criteria version (cards
   whose criteria no longer exist → `vervallen`), `kennis.py merge <s>` (mechanismen.json),
   `bank_export.py <s>`.
