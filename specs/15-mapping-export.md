# 15 — Mapping export

Column names are chosen to map 1:1 onto the Doelstellr tables proposed in the
plan (methode, methode_eenheid, koppeling_paragraaf, opgave, koppeling_opgave).
`;`-delimited, UTF-8 BOM, quoted.

## 1. `output/methode_eenheden.csv` (one row per chapter/paragraph/exercise/sub-question)

| Column | Example |
|---|---|
| methode_id | lweo-economie-vwo-vraag-en-aanbod-2024 |
| eenheid_id | H2.3 |
| soort | paragraaf |
| code | 2.3 |
| titel | Kosten |
| ouder_id | H2 |
| pagina_van / pagina_tot | 24 / 27 |
| volgorde | 12 |

No text column.

## 2. `output/koppelingen_paragraaf.csv` (one row per link)

| Column | Example |
|---|---|
| run_id, bron_run (generate run) | |
| methode_id | |
| criterium_id / group_id / unit_id (syllabus) | D1.16-01-c / D1.16-01 / D1.16 |
| criterium_leerling | Ik kan TCK, TVK en TK berekenen … |
| criterium_bloom | toepassen |
| eenheid_id / code / titel / pagina | H2.3 / 2.3 / Kosten / 24 |
| behandeling | explains |
| gradatie | leert |
| citaat | ≤ 25 words |
| zekerheid | high |
| beoordelaar_a / beoordelaar_b / verifier | explains / explains / pass |
| opmerking | breidt uit |
| status | proposed |

## 3. `output/koppelingen_opgaven.csv` (part B; one row per sub-question × criterion)

criterium_id, eenheid_id (deelvraag), opgave_code, deelvraag_code, paragraaf_id,
pagina, bloom, citaat, antwoord_gecontroleerd, zekerheid, opmerking, status;
plus run_id, methode_id, criterium_leerling, criterium_bloom,
beoordelaar_a, beoordelaar_b, verifier.

Part B also writes `steekproef_opgaven.md` (20 exercise links, 10 `high`,
10 `low`/`medium`/disputed; columns: terecht?, bloom juist?, citaat?). In an
extend run it samples only exercise links on sub-questions new in that run
(specs/13 §5 X7); the earlier ones were sampled before.

## 4. Reports

- `gaten_methode.md` — criteria in scope without *leert* (split: *alleen
  geoefend* / *niet in deze methode*), with the criterion text and, if any,
  the nearest candidate paragraph and why it was rejected.
- `buiten_syllabus.md` — paragraphs (and in part B: sub-questions) without a
  link, with title, page and the method's own concepts for that paragraph.
- `bloom_gaten.md` (part B) — criteria whose exercises never reach the
  criterion's Bloom level; criteria in scope never practised; exercises
  outside the syllabus; *oefent vóór uitleg*.
- `gaten_methode.md` also lists the verifier's gradation findings and, when
  part B ran, moves gaps with exercise links to *alleen geoefend (opgaven)*.
- `steekproef.md` — 14 §5. A sample the teacher has filled in (a `J` or `N`
  in a table cell) is never overwritten: a re-export first moves it to
  `steekproef.ingevuld.md` (then `.ingevuld-2.md`, …); same for
  `steekproef_opgaven.md`.
- `vergelijking_nulmeting.md` — 14 §4, when a baseline file is given.
- `dekking_methode.md` — per paragraph: linked criteria by gradation; per
  criterion: leert / herhaalt / oefent counts; confidence distribution;
  decisions applied.

## 5. Run layout

```
runs/<run_id>/
  run.json                    subject, method_id, from_run, chapters, part
  input/*.pdf
  text/                       git-ignored: paragraph, question, answer texts
  10_criteria.json            copy of the generate run's 04_groups_student.json
  11_method_units.json  11_ingest_notes.md
  11b_intake_questions.json  decisions_snapshot.json
  12_candidates.json
  13_judgements.A/<unit>.json  13_judgements.B/<unit>.json  13_judgements.json (merged)
  14_mappings.json  14_findings.json
  15_verification.json  (15_repair.json)
  17_ex_candidates.json 18_ex_judgements.* 18_ex_mappings.json 19_ex_verification.json   (part B)
  output/
```

## 6. App upload (cross-run; decided 2026-12-02)

One CSV per subject for the teacher's app (fields set by its developer), built from one
`/generate` run and every current `/koppel` run of the subject. Script
`scripts/mapping/app_export.py`; run folder `runs/<id>-app-upload-<subject>/`.

**Rows.** Every success criterion of the generate run appears at least once:
- one row per criterion × paragraph whose gradation is `leert` or `herhaalt` (treatment
  *explains*); exercise fields empty;
- one row per criterion × sub-question (part B link, every confidence); chapter and
  paragraph are those of the sub-question;
- one row with empty textbook fields for a criterion with neither.
Sorted by criterion id, then method `volume_order`, paragraph order, sub-question order.

**Columns** (comma-delimited, UTF-8, every field quoted, newlines allowed in a field):

| Column | Source |
|---|---|
| year | syllabus year (`run.json` / source id, e.g. 2026) |
| course / level | `Economie` / `vwo` (subject profile) |
| exam_target_id / _description | `unit_id` (e.g. D1.4a) / unit text |
| is_part_of_central_exam | `ja` when the unit's exam is CE, else `nee` |
| learning_objective_id / _description | `group_id` / goal, student text |
| success_criteria_id / _description | `criterion_id` / criterion, student text |
| bloom_level | criterion Bloom 1–6 (onthouden … creëren) |
| textbook_name / _version | `<publisher> <title>` / edition |
| textbook_chapter / _paragraph | `1` / `1.2.1` |
| exercise_id | `<method short name>-<unit_id>` |
| exercise_description | the sub-question's own ask, verbatim (agent-extracted, checked) |
| textbook_exercise_number / _sub_number | parent opgave code / rest of the code (`a`, `3`, empty) |
| textbook_exercise_model_answer | the book's worked answer for this sub-question, cleaned of OCR line wraps and other sub-questions' text (agent, checked) |
| textbook_exercise_explanation | 1–3 sentences: why the answer is right (agent-written, new text) |

**Agent step (per chapter of a method, fresh agent).** Reads the sub-questions' text and
answer files and writes `explanations/<method>-H<n>.json`: per sub-question `question`
(verbatim substring of the text file), `model_answer` (only this sub-question's part of the
answer file, line wraps and hyphenation repaired, no words or numbers added), `explanation`
(Dutch, student level, ≤ 60 words, consistent with the model answer, no new facts that
contradict it) and `answer_key_doubt` (null or a short note when the book's answer looks
wrong or is only "zie figuur").

**Checks (`app_export.py check`).** AU1 every linked sub-question has an entry; AU2
`question` (each `[…]` fragment) is a whitespace-normalised substring of the text file of the sub-question or of a sibling sub-question of the same opgave (a lead can sit in a sibling's file); AU3 every number in
`model_answer` occurs in the answer file, and ≥ 90 % of its words do (after de-hyphenation);
AU4 explanation 8–60 words; AU5 every criterion of the generate run has ≥ 1 row.
`answer_key_doubt` notes go to `output/twijfels_antwoordmodel.md` for the teacher.
