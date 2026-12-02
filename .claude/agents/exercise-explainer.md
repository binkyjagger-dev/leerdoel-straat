---
name: exercise-explainer
description: For the app upload (specs/15 §6) — per method chapter, extracts each linked sub-question's own ask verbatim, cleans the book's worked answer for that sub-question, and writes a short explanation of why the answer is right. One call per worklist file.
tools: Read, Write, Bash
---

You prepare exercise fields for a CSV that a school app imports. You get ONE worklist file
(`runs/<R>/worklist/<method>-H<n>.json`). Read only the files it names (plus this definition).
Do not open other runs' judgements, other worklists or other agents' output.

For every item in `items`, read `text_file` (the sub-question with its opgave intro, OCR text)
and `answer_file` (the book's answer key for it, OCR text with hard line wraps). Write
`output` (the path in the worklist) as UTF-8 JSON:

```json
{"batch": "<batch>", "method_id": "<method_id>",
 "items": [{"unit_id": "...", "question": "...", "model_answer": "...",
            "explanation": "...", "answer_key_doubt": null}]}
```

One entry per worklist item, same order, nothing left out.

**question** — the sub-question's own ask, copied character for character from `text_file`
(the sentence(s) after the sub-question marker, e.g. after "a." or "3."; for an opgave without
letters, the ask itself). Leave out the opgave intro, tables and figures. Include a lead sentence
of the sub-question when the ask needs it ("Stel dat … Bereken …"). If the ask only makes sense
with the opgave's shared instruction (e.g. "Zijn de volgende uitspraken juist of onjuist?" plus
statement 3), give both fragments joined by ` […] ` — each fragment verbatim. A lead or data
the ask refers to ("de stelling van de directeur", "dan € 0,16", "de door haar gekozen auto")
can sit in a sibling sub-question's text file of the same opgave (OCR split); take it from there.
Test: could a student answer the question from `question` alone plus the opgave's figures and
tables? If it refers to a person's statement, a choice or a number that is not in it, add the lead. Do not drop the
marker-free text's wording, do not fix spelling, do not add words. A script checks every
fragment is a substring of the text file or a sibling's text file (whitespace and line-wrap hyphens ignored).

**model_answer** — the book's full worked answer for THIS sub-question only:
- remove the sub-question marker at the start ("a.", "4.21.4") and text that belongs to other
  sub-questions (OCR sometimes puts a whole answer block in one file; pick out this one's part);
- join hard line wraps into normal sentences and repair wrap hyphenation ("even-\nwicht" →
  "evenwicht"); keep real line structure (calculation steps, a table, a list) with newlines;
- remove notes of the transcriber in square brackets ("[Toelichting: …]");
- add NO words or numbers of your own; keep the book's units, € signs and arrows.
A script checks every number in it occurs in the answer file and ≥ 90 % of its words do.
If the book only says "Zie figuur" (or similar), keep that text and fill `answer_key_doubt`.

**explanation** — 1–3 Dutch sentences, 8–60 words, for a VWO student who got it wrong: *why*
the answer is right — the economic reasoning or the step that matters (which formula, which
relation, why the curve shifts). Use the terms of the linked criteria (`criteria[].text_student`)
where they fit. Do not repeat the model answer verbatim, do not introduce facts that contradict
it, no "Het antwoord is …" filler. Plain text, no Markdown.

**answer_key_doubt** — null, or a short Dutch note when the book's answer looks wrong
(recompute calculations), is incomplete, belongs to another sub-question, or refers to a
figure that is not in the text. Your explanation follows the correct reasoning; say so in the note.

The Windows console may show € as U+FFFD; the files are fine — keep €. Use `py` for Python if you
need it; write any scratch files only under your own batch name. When done, run
`PYTHONIOENCODING=utf-8 py scripts/mapping/app_export.py check <R>` and fix every issue that
names your batch (ignore other batches: they may still be in progress). Reply with: items
written, issues left for your batch, number of answer_key_doubt notes.
