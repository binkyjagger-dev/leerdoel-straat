# Ingest notes — syllabus economie HAVO CE 2028 versie 2

## Skipped (P2)
- Domein A Vaardigheden (p8-10): skills domain (A1-A5), not ingested. Table in hoofdstuk 2 marks A as SE and CE.
- Domein B Concept schaarste (SE) and C Concept ruil (SE) (p11): school exam only, no specifications (only an intro sentence).
- Domein J Onderzoek en experiment, K Keuzeonderwerpen: SE only, not specified in this CE syllabus (only in bijlage 1 / allocation table).
- Hoofdstuk 4 (Het centraal examen, p24), voorwoord, inleiding, bijlage 1 (examenprogramma): no specifications. Domein-A aanwijzing p9 ("eindtermen D t/m I dienen verbaal, grafisch en rekenkundig te worden beheerst, behalve waar aangegeven") not in units; the per-eindterm restrictions are kept in the leaf text.

## Result
- 6 domeinen (D-I), 24 subdomeinen (D1-D9, E1-E3, F1-F3, G1-G3, H1-H4, I1-I2), 101 eindtermen. Leaf `code` is the printed number ("1.1"), `unit_id` e.g. D1.1.
- No concept lists ("Belangrijkste begrippen") exist in this syllabus: no `concepts` fields, no `concept_corrections`. The bullets under specifications (e.g. D4.1, D5.1) are sub-items and stay in the leaf text.
- Exam allocation (hoofdstuk 2, p7) is a domain-level X table (columns "SE (tenminste)" and "CE"), copied completely: A both; B, C, J, K SE only; D-I CE only. `exam: "CE"` set on domeinen D-I (the rows the table names); subdomeinen and leaves inherit.
- Subdomein `text` = "De kandidaat kan in contexten herkennen, begrijpen en toepassen:". E3 Pensioenen prints no lead-in sentence (the specification 3.1 follows the subdomein heading directly); its `text` is empty. Domein `text` = the intro sentences of the domein.

## Tracked changes / versie 2
- R/01_tracked_changes.txt hit on p23 ("termi[-j-]n" in I1.1): checked on a 300-dpi render, false positive (the dot of the j glyph sits close to the next letter); reading kept: "termijn". No yellow highlight rectangles found on any page (own check over all pages); toelichting p3: "geen wijziging ten opzichte van de syllabus 2027". Nothing struck was kept, nothing removed.

## Text handling and uncertainties
- Literal text with printed typos kept: "markmacht" (D8.2), "maatschappelijke gewenst" (D8.2), "saldo va van de betalingsbalans" (H1.2), "en en" in the NB of D3.1, "sub domein" (D7.8). 
- D3.1: the model formulas are set in math italic with subscripts in the PDF; written as plain text (Qv = aP + b met a < 0; b/a > −d/c). Footnote 4 on H1.4 ("NB wisselkoersen behoren niet tot deze eindterm.") appended to that leaf's text. Footnote 3 (Wealth of Education page refs on domein D/C intro) not included.
- Restrictions such as "(alleen verbaal en grafisch, niet rekenkundig)" are part of the leaf text (D1.2, D2.2, D6.2, D6.4-6.6, D7.3-7.8, D7.10, D8.4). Page-break splits: H4.1 (p21-22; page recorded as 21), no other leaf splits.
- Sub-item markers: bullets written as "• ", nested "o" bullets in D4.2 as "  – ".
- Page numbers are PDF pages (the printed "Pagina n van 34" equals the PDF page).

## Appendices (source material, not units)
- Bijlage 3 (p32-33): handelingswerkwoorden per Bloom level -> written to 01_verb_table.json (candidate, for the intake). It is explicitly a *suggestion* list (from the SLO-handreiking SE), not a binding CE table; labels Memoriseren/Begrijpen/Toepassen/Analyseren/Evalueren/Creëren. Bewijzen, aantonen, demonstreren, gebruiken are printed at both Toepassen and Creëren (validator V4 warns, ambiguous). The text says CE candidates are mastered at memoriseren, begrijpen, toepassen only ("De kandidaat kan in contexten herkennen en toepassen"); in CE "in principe alleen algoritmes" are asked (bijlage 2, p30).
- Bijlage 2 (p27-31): verplichte contexten (arbeidsmarkt, onderwijs en menselijk kapitaal, pensioenen, huis en hypotheek, prijzenoorlog, CAO, Europese integratie, MVO, sociale zekerheid, ECB en stabiliteitspact; faillissement en aansprakelijkheid not in CE) with example elaborations; transfer principle; algoritme vs heuristiek (p30). Context knowledge is not expected of candidates. Relevant for the intake (not units). Sentence p30: voorbeeld algoritme = saldi bij H1.2 ((S-I)+(B-O) = (E-M)).
- No formula appendix (no given/not-given formula list). Only formulas inside eindtermen: D3.1 market model, H1.1 bbp, H1.5 groen bbp.
- Bijlage 1 (p25-26): examenprogramma domain descriptions; wording differs slightly from the specificatie intro sentences (e.g. domein I "Markten laten zich niet gemakkelijk reguleren" vs "Conjunctuurschommelingen laten zich niet gemakkelijk beïnvloeden"). Units use the hoofdstuk 3 text.
