# Testrun specs/38 (stap 8) — Toets Regulier Periode 2 26_27 VWO5

Run `20261129-0948-toets-bedrijfseconomie`, 2026-11-29. Dezelfde order als de proef (`20261125-2236-proef-kennis-bedrijfseconomie`), nu met `variants: true` en de volledige mechanismekaartjes (E8 `--complete`, run `20261129-0948-examen-bedrijfseconomie-mech`).

## Verloop

| Stap | Uitkomst |
|---|---|
| T1 pauze 1 | Akkoord; 4 opgaven gehouden; varianten aan |
| T1b pauze K | niet nodig: elk leerdoel heeft ≥ 2 goedgekeurde kaartjes en geen nieuw examen sinds de review |
| T2 pauze 2 | bouwplan 4 opgaven, 17 vragen, 36 p; Akkoord zonder wijzigingen |
| T3 varianten | 8 varianten (O1–O4 × A/B), alle vier controles fail=0 |
| T3b pauze V | keuze per vraag: O1 A A B B B · O2 A B B A A · O3 B B B B · O4 B B B; geen opmerkingen |
| T3 samenvoegen | 4 schrijvers R (assemble); alle controles fail=0 (O2 4, O3 11 IT10-waarschuwingen: termen in tabel/intro) |
| T4 blinde oplosser | 9 match, 6 uitleg, 2 partial (tussenstappen genoemd, eindantwoord goed), 0 mismatch |
| T4 misconceptie-oplosser | 15 vragen met kaartje: 11 gevangen (ja), 4 uitlegvragen; 0 deels, 0 nee |
| T4 labels | 184 velden high, 3 medium, 3 disputen → 2 R-labellers, 0 disputen over |
| T5 verifier | **ronde 1: 17/17 pass, 0 must, 0 reparaties** (proef: 4 rondes) |
| T6 | export, toetsbank (`20261129-0948-toets-bedrijfseconomie`), `record-use` 15 kaartgebruiken |

## Wat buiten tolerantie bleef
- Knop *steps*: 2 stappen 50 % (opdracht 25 %), 4+ stappen 11 % (opdracht 23 %). Zelfde patroon als in de proef en toetsruns 1–2: labellers tellen parallelle delen als één stap (economie-097) en de conclusie niet (bedrijfsecon-069). Variant B van O3-V14 heeft een stap minder. Itemreparatie kan dit niet oplossen; staat in de twijfellijst.

## Should-bevindingen die de docent moet zien (twijfellijst, 21 items)
- O1-V5: eis 1 is ook te lezen met de boekwaarde zonder aanbod (€ 87.750 uit vraag 4); dat draait de conclusie om.
- O3-V13: de opdracht speelt in 2028, maar de vraag zegt "ga uit van de begroting voor 2027" terwijl bron 1 de begroting 2028 geeft.
- O3-V12: twee juiste routes (totale dekkingsbijdrage; verkoop- + bezettingsresultaat) staan niet als alternatief in het cv.
- O2-V10 en O4-V17 (V13): het misconcept kan nog een scorepunt halen; een extra cv-regel zou het vangen.
- O4-V17: personeelskosten (13.500) liggen maar € 540 boven omzet (12.960); weinig onderscheidend.
- O1-V3 verraadt een deel van vraag 2 (prijs exclusief btw).

## Waarnemingen over de straat
- De misconceptie-oplosser werkt door op eerdere vragen (O1-V4/V5, O4-V16 bouwen op het foute antwoord van V2/V15) en komt dan op een ander fout getal dan de valkuil; `misconcept_check` rekent dat terecht als gevangen (info), maar de valkuil voorspelt alleen het geïsoleerde misconcept.
- Blindheidslek (bekend uit toetsrun 2): een labeller zag bij het lezen van het cv de veldnamen `trap`, `noise_data` en `variant_mechanism` in `33_items/`, niet de inhoud.
- Nieuwe open besluiten: noem-vraag soorten variabele kosten als F2.30.2-02-a op onthouden; is een term die alleen als label in een tabel/intro staat een weggever (IT10)?
- Kosten: 4 schrijvers (varianten) + 4 schrijvers R + 4 oplossers + 4 misconceptie-oplossers + 8 labellers + 2 R-labellers + 1 verifier = 27 agentcalls na pauze 2 (de planner niet meegerekend).
