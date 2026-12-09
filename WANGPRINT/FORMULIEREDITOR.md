# WANGprint formulier-editor

Apart programma om de formulieren van WANGprint (briefhoofden, factuurkaders,
voetregels, KOPIE-stempel) visueel te wijzigen en nieuwe formulieren te maken.
De editor leest en schrijft `wangprint/formulieren.toml`; wangprint gebruikt
het resultaat meteen, zonder iets te herbouwen.

Wat je ziet is wat er afgedrukt wordt: de editor tekent elk element met
dezelfde code als wangprint (`render.Tekenaar.element`), op 1200 dpi zoals de
PDF-uitvoer. De test `tests/test_editor.py` vergelijkt het scherm met een
PDF die wangprint zelf maakt.

## Starten

```
python formuliereditor.py                      (opent wangprint\formulieren.toml)
python formuliereditor.py pad\naar\formulieren.toml
```

Zelfde afhankelijkheden als wangprint (`requirements.txt`, PySide6). `bouw.bat`
maakt ook `formuliereditor.exe`, in `dist\wangprint\` naast `wangprint.exe` en
`formulieren.toml`; zonder pad opent die exe het `formulieren.toml` ernaast.

## Werken met de editor

**Links** staan de formulieren (`/f=0` tot `/f=9`) en de onderdelen. Een
formulier is een briefhoofd plus een lijst onderdelen; een onderdeel kan in
meerdere formulieren gebruikt worden (bv. `briefhoofd` in 1, 2 en 3).
Onderaan links: naam, briefhoofd, aangevinkte onderdelen (sleep om de
volgorde te wijzigen) en de tekstinstellingen van het formulier (Tekst X/Y
enz., zoals in `formulieren.toml`).

**Midden** staat het blad. Rood kruisje = oorsprong (0,0 in het bestand,
16,6/100 inch van de rand). Raster per 1/10 inch, sterker per inch.

- Klikken = kiezen, Ctrl+klik of een kader slepen = meerdere kiezen
- Slepen = verplaatsen (afgerond op de stap bovenaan, standaard 5/100 inch;
  zet "Vastklikken" uit voor 1/100)
- Blauw blokje = grootte (kader, afbeelding, breedte tekstvak) of lijneinde
- Pijltjes = 1/100 inch, Shift+pijltjes = 1/10 inch
- Ctrl+muiswiel of + / − = zoomen, "Passend" = hele blad

**Rechts** de elementen van het actieve onderdeel (onderaan in de lijst =
bovenop getekend) en de eigenschappen van het gekozen element: tekst,
lettertype, grootte, kleur, vet/cursief/onderlijnd, breedte van het tekstvak,
draaiing, positie in 1/100 inch.

**Werkbalk**

| Knop | Werking |
|---|---|
| Opslaan (Ctrl+S) | Schrijft `formulieren.toml`; de vorige versie gaat naar `reservekopie\` (laatste 20) |
| Ongedaan / Opnieuw | Ctrl+Z / Ctrl+Y, onbeperkt tot het programma sluit |
| Toevoegen aan … | Onderdeel waar nieuwe elementen in komen |
| + Tekst, + Lijn, + Kader, + Afbeelding | Nieuw element midden in beeld. Afbeeldingen van buiten de map worden naar `afbeeldingen\` gekopieerd |
| Kopiëren, Plakken, Dupliceren, Verwijderen | Ctrl+C, Ctrl+V, Ctrl+D, Delete. Plakken kan in een ander onderdeel |
| Schikken | Naar voren/achteren, links/rechts/boven/onder uitlijnen |
| A4/A3 staand/liggend | Papier van het voorbeeld (wangprint kiest dit met `/A3`, `/LS`, `/LC`) |
| KOPIE | KOPIE-stempel tonen en bewerken |
| WANG-tekst, Tekstbestand… | Tekst uit een WANG-bestand tonen zoals wangprint ze afdrukt (standaard de testbon), om kaders op de kolommen af te stemmen |
| PDF-voorbeeld (Ctrl+P) | Laat wangprint zelf het formulier naar PDF schrijven (ook niet-opgeslagen wijzigingen) en opent die |

**Nieuw…, Kopiëren…, Hernoemen…, Verwijderen** onder de lijst links werken op
het gekozen formulier of onderdeel. Een formulier kopiëren kan met eigen
kopieën van de onderdelen: zo maak je een nieuw formulier (bv. `/f=4`) op
basis van een bestaand, zonder het oude te raken. Pas als het nieuwe klaar is,
laat je WANG het nieuwe nummer gebruiken.

## Bestand

De editor schrijft dezelfde sleutels als voorheen. Hij herschrijft het
commentaar: een vaste uitleg bovenaan en per onderdeel een regel met de
formulieren die het gebruiken. Losse lijnen met dezelfde dikte en kleur worden
samengevoegd tot één `lijnen`-element. Voor het opslaan wordt het nieuwe
bestand opnieuw ingelezen en vergeleken; klopt er iets niet, dan wordt er
niets overschreven. Werd het bestand intussen door iets anders gewijzigd, dan
vraagt de editor eerst of het overschreven mag worden.

## Structuur

| Bestand | Rol |
|---|---|
| `formuliereditor.py` | Startbestand |
| `formuliereditor/model.py` | `formulieren.toml` lezen en schrijven, bewerkingen (zonder Qt) |
| `formuliereditor/tekenen.py` | Brug naar `wangprint/render.py`, meten van elementen |
| `formuliereditor/items.py` | Blad, elementen, grepen en WANG-tekst op het tekenvlak |
| `formuliereditor/eigenschappen.py` | Eigenschappenpaneel |
| `formuliereditor/venster.py` | Hoofdvenster, werkbalk, ongedaan maken, opslaan, PDF-voorbeeld |
| `tests/test_editor.py` | Tests: opslaan zonder verlies, scherm = afdruk, bewerken en ongedaan maken |
