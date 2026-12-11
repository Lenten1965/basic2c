# Anomalieën in global5 (bewust 1-op-1 overgenomen)

De Python-versie is een identieke werkkopie van global5. Wat hieronder staat, gedraagt zich in global5
vreemd of fout. Het is in Python precies zo nagebootst en wordt later één voor één bekeken.

| # | Programma | Wat | Gevolg |
|---|-----------|-----|--------|
| 1 | BH 1 LEVINWI | N07$ (stad) blijft staan van de vorige leverancier; END vóór het stadveld geeft een lege adressleutel | verkeerde/lege sleutel in LEVKEY1 |
| 2 | BH 1 LEVINWI | B1$/B2$ (BIC) blijven staan tussen leveranciers | BIC van de vorige leverancier kan blijven hangen |
| 3 | BH 1 LEVINWI | oud rekeningnummer van 14 tekens dat met cijfers begint, telt als buitenlands (LCD 0) | geen Belgische controle |
| 4 | BH 24 INFABETY | voorschot (factuur 0) boekt B3 en V van de vorige factuur | verkeerd bedrag in het dagboek, eventueel een onkostenlijn op rekening 26 |
| 5 | BH 24 INFABETY | E9 is 0 tenzij munten verschillen; "ABS(F06)<=E9" werkt dus enkel bij saldo exact 0 | korting op rekening 26 alleen bij exact nul |
| 6 | BH 36 UITFCBT0 | "K<bedrag>" rekent B=B01-B1, maar B01 wordt nooit gevuld | het voorstel wordt -bedrag |
| 7 | BH 36 UITFCBT0 | voorschot (factuur 0) stelt F1(4) van de vorige factuur voor | verkeerd voorstel |
| 8 | BH 22 BETINKY1 | K5 (bedrag naar onkostenrekening 26) wordt enkel gezet als de rekening al lijnen heeft | anders een oud/nul bedrag op S1(4) |
| 9 | BH 22 BETINKY1 | Y02=Y01 bij het zoeken van een vrije plaats in PAYNEW (bedoeld als vlag 0/1) | "PAY-BESTAND IS VOL" pas na een extra ronde |
| 10 | BH 24/22 | het bezet zetten van dagboek/leverancier/PAYNEW (W(39), "z", C0(1)) wordt in Python niet nagebootst | geen vergrendeling bij meerdere gebruikers |
| 11 | BH 23 BETBRFY1 | K5 (onkostenrekening 26) wordt net als in BETINKY1 enkel gezet als rek 26 al lijnen heeft | zie 8 |
| 12 | BH 23 BETBRFY1 | korting vervalt bij factuur ouder dan 10 dagen, behalve het minimum K2; uitzondering lev 20254 hard in de code | vaste uitzondering in de code |
| 13 | BH 23 BETBRFY1 | adres op de brief en in PAYNEW: N1$..N4$ worden op 25 tekens afgekapt | lange namen afgekapt |
| 14 | BH 23 BETBRFY1 | e-mailroute (J:\MAIL-OUT\BETAALBRIEF, standaard naar johan.pauwels@) niet nagebouwd: de brief wordt altijd een PDF | bewuste afwijking (geen schrijven naar J:) |
| 15 | BH 32 KLIFAK5 | klant zonder vorige factuur (P(3)=0): de koppeling FU1(6) wordt in "factuur 0" geschreven | factuur 0 krijgt telkens een nieuwe link |
| 16 | BH 32 KLIFAK5 | klantnr met ,9 (proef): factuurnummer F0 wordt verbruikt zonder boeking | gat in de factuurnummering, UFC-bestand zonder boeking |
| 17 | BH 32 KLIFAK5 | regel 4600 toont "BETAALCODE" maar vraagt niets: B8 blijft 0 | nooit contante betaling bij het maken van de factuur |
| 18 | BH 32 KLIFAK5 | korting contant (enkel klant 15886) wordt bij het totaal T terug bijgeteld | te betalen bedrag = zonder korting, btw wel op het verminderde bedrag |
| 19 | BH 32 KLIFAK5 | bij creditnota (of betaald): bedrag op de overschrijving "XXXXXXX.XX+" en lege mededeling | zoals global5 afgedrukt |
| 20 | BH 32 KLIFAK5 | tekstlijnen (LINPUT -) en verkoopcode blijven staan van de vorige lijn en de vorige factuur | snel invoeren, maar ook oude tekst als je niet wist |
| 21 | BH 32 KLIFAK5 | "1000" in letters wordt "EEN DUIZEND" (de tak "DUIZEND" alleen is onbereikbaar) | tekst op de factuur |
| 22 | BH 32 KLIFAK5 | afwijking: "ANDERE PRINTER=-1" vraagt enkel opnieuw (alles naar PDF); een nieuwe verkoopfile komt in de werkkopie (zoals INVERKGR) | bewust |
| 23 | BH 33 FAKTMND3 | het deel "DOORREKENEN KOSTEN" (KOSTFAKA) is onbereikbaar: Y0=1 springt altijd naar de maandelijkse facturen | niet omgezet, zoals global5 |
| 24 | BH 33 FAKTMND3 | een wijziging van aantal/tekst/prijs/btw tijdens het factureren wordt blijvend in FAKGEGE bewaard | de volgende keer weer die waarde |
| 25 | BH 33 FAKTMND3 | een vervolglijn overslaan (0) gebruikt het "volgende lijn"-veld van die overgeslagen lijn; een vervolglijn die nog niet vervalt wordt overgeslagen en de volgende vervallen lijn (ook van een andere klant) komt op dezelfde factuur | lijn op de verkeerde factuur mogelijk |
| 26 | BH 33 FAKTMND3 | na een factuur met totaal (bijna) 0 wordt G$ blanco: de mededeling van de volgende facturen in dezelfde ronde staat zonder *** | mededeling zonder sterretjes |
| 27 | BH 33 FAKTMND3 | meer dan 3 btw-codes op één factuur: STOP in global5; Python toont de melding en stopt de ronde | factuur half afgewerkt |
| 28 | BH 33 FAKTMND3 | controle bij GEGEVENS INBR: lijn 56 met "volgende lijn" geeft in global5 een fout (K0(57)); negatieve klantnrs worden aanvaard | invoerfout niet opgevangen |
| 29 | BH 33 FAKTMND3 | bedrag in letters bij een negatief totaal: global5 geeft een fout (T8$(T)), Python schrijft het bedrag zonder MIN | enkel klanten met C(7)=1x |
| 30 | BH 33 FAKTMND3 | factuurdatum = de datum van het menu (D1), niet gevraagd; bij een fout in het jaartal wordt een nieuwe datum gevraagd (in global5 geldt die daarna voor alle programma's, in Python enkel voor FAKTMND3) | bewust (COM D1) |
| 31 | BH 34 FACTBON1 | verzamelfactuur: de naam van klant 4000 is gewijzigd en klopt niet meer met de vaste naam in het programma (N01$(1)): STOP "FOUT IN KLANTNAAM" (ook in global5); klanten die nog de oude naam dragen gaan altijd de verzamelweg op | verzamelfactuur onmogelijk tot naam of programma aangepast |
| 32 | BH 34 FACTBON1 | verzamelfactuur: op het einde wordt klant 4000 opnieuw gelezen, een tijdens de lijnen ingegeven attestdatum (P(10)) gaat verloren | attestdatum niet bewaard |
| 33 | BH 34 FACTBON1 | fout na een gedrukte lijn (attest, btw-code 2 met attest, >3 btw-codes, .1): de statistiek is al geschreven, het UFC-bestand blijft staan en het factuurnr wordt niet verhoogd (de volgende factuur overschrijft het) | statistieklijnen van een niet-geboekte factuur |
| 34 | BH 34 FACTBON1 | bedrag in letters: ,10 wordt "KOMMA  TIEN" (twee spaties); negatief bedrag < 20 geeft een ERROR in global5 (Python: zonder MIN) | enkel klanten met C(7)=1x |
| 35 | BH 34 FACTBON1 | na een volledig betaalde bon wordt G$ blanco: mededeling zonder *** bij de volgende facturen (zoals 26) | mededeling zonder sterretjes |
| 36 | BH 34 FACTBON1 | statistiek: negatieve bedragen/aantallen worden zonder teken (PACK zonder +) bewaard | statistiek fout bij negatieve lijnen |
| 37 | BH 34 FACTBON1 | voorlopig: enkel bons op de D1D-kopie (+ werkkopie); bons die de Python-BNLEVC5 als JSON in de werkkopie maakte worden nog niet gevonden | samenvoegen bij overstap |
| 38 | BH 34 FACTBON1 | "ANDER BONNR ZELFDE KLANT" controleert in global5 via een FOR-lus of de bon al op de factuur staat; omgezet als "staat al in de lijst" | aanname over de Wang-FOR-lus |
| 39 | BH 35 NEWFLOP5 | als een zone als afgewerkt geboekt wordt (na het verwerken of met job 4) komt de eindopname (met "1" vooraan) op de plaats van de beginopname; job 4 toont daardoor geen datum | beginopname van de zone kwijt |
| 40 | BH 35 NEWFLOP5 | betaling via OGM: het klantnummer uit de OGM wordt niet vergeleken met de klant van de factuur (alleen bij een manueel ingegeven factuurnr) | OGM met fout klantnr toch geboekt |
| 41 | BH 35 NEWFLOP5 | na een manueel geboekte betaling worden de opnames 2.3/3.1/3.2 van die betaling niet gewist (S7 blijft 0) | blijven op de lijst staan |
| 42 | BH 35 NEWFLOP5 | zoeken op naam (KL=1): global5 leest KLIKEY nog als 12-byte sleutels (oud formaat, X=0 tekens) en vindt zo niets bruikbaars; Python zoekt met de huidige sleutels zoals ZOEKKL5 | afwijking: zoeken werkt (enkel tonen) |
| 43 | BH 35 NEWFLOP5 | na "DISPLAY CODA FILE" of een verwerkt bestand blijft Y2$ op de bestandsnaam: RETURN zoekt dan het volgende nummer (CODAnnn+1) i.p.v. de lijst; CODA99.COD + 1 wordt "CODA100COD" | onverwachte "GEEN CODA-BESTAND MEER" |
| 44 | BH 35 NEWFLOP5 | blijft er een betaling onverwerkt, dan vraagt RETURN bij "GEGEVENS NU VERWERKEN" telkens opnieuw alle open betalingen (lus tot LATER=1) | enkel bediening |
| 45 | BH 35 NEWFLOP5 | "FACTUUR NIET VAN KLIENT" / foute betaling: de klant wordt toch weggeschreven met CHANGE | onnodige wijziging |
| 46 | BH 38 FCTMAIL1 | "ZIJN FACTUREN GECONVERTEERD NAAR XML": een ander antwoord dan 0/1 (ook RETURN) laat global5 eindeloos op regel 1186 lussen; Python vraagt opnieuw | global5 hangt |
| 47 | BH 38 FCTMAIL1 | elke verstuurde of gewiste mail verlaagt FE(1,2) (eerste vrije record), ook als een hogere lijn bleef staan: de volgende factuur van KLIFAK5/FACTBON1 overschrijft dan die lijn | mail van een overgeslagen factuur kan verdwijnen |
| 48 | BH 38 FCTMAIL1 | PEPPOL wordt enkel gestart als er een XML in UITGFACT\XML staat (oude XML-stap), terwijl peppol_txt geen XML meer nodig heeft; "KLANT=2" zou zonder --test (productie) versturen | Python: voorlopig altijd --test |
| 49 | BH 38 FCTMAIL1 | voorlopig: mail via het standaard mailprogramma van de pc (Simple MAPI) i.p.v. emailFacturen.vbs/Outlook, naar het eigen adres van de pc ("mail_test", "mail_eigen_adres" in stations/<PC>.json); PEPPOL via PEPPOL\OUT\peppol_txt.py ("peppol_test"); het .ML-bestand komt in MAIL-OUT\UITGFACT\<jaar> van de SERVER2012-kopie | terugzetten bij productie |
| 50 | BH 21 INKFCT1 | goederencode 1 = 26 zonder verschil (of een ongeldige code) springt terug naar 12760: bij een factuur met niet-aftrekbare goederen (A1=1) wordt het goederenbedrag dan opnieuw gesplitst (telkens P(10) % minder) | bedragen kloppen niet meer, controle 15770 vangt het op |
| 51 | BH 21 INKFCT1 | betaald bedrag: het voorstel is totaal - bedrag code 26 (J0); bij een negatief verschil (korting) is dat groter dan het totaal en springt het programma terug (15590) tot een kleiner bedrag getypt wordt | RETURN werkt niet |
| 52 | BH 21 INKFCT1 | controle dubbele factuur (20800): MAT SEARCH zoekt het ene nummer IN het andere (een kort factuurnr zoals 1 geeft al een melding bij elke factuur van dezelfde dag met een 1); bij een factuurnr van 9 cijfers valt het eerste cijfer weg | enkel een melding |
| 53 | BH 21 INKFCT1 | AANKOP0j: U1(49)=1 wordt ook gezet als er geen enkele factuur werd ingebracht | |
| 54 | BH 21 INKFCT1 | FOUT IN LINK ONKOST stopt het programma midden in het boeken: factuur, leverancier, I(2) en dagboek zijn al geschreven, de onkostennota niet (en het dagboek blijft bezet) | half geboekte factuur |
| 55 | BH 21 INKFCT1 | de vervaldag wordt overgeslagen (GOTO 10050): FI1(3) is altijd 0; bij het starten volzet vanaf factuur 38000, na het boeken pas vanaf 99000 | |
| 56 | BH 21 INKFCT1 | cosmetisch: "(ONDERDELEN)" loopt door op de volgende lijn; de laatste kolom van de lijst goederencodes wordt bij het wissen niet gewist | |
| 57 | BH 21 INKFCT1 | afwijkingen Python: bezet zetten (dagboek, leverancier, onkostenrekening) en de muisklik niet nagebootst; keuze 1 in het menu start INKFAKBK zoals vanuit het menu (de keten met LEVFICH ... niet); alfavelden: leeg = getoonde waarde, anders de getypte tekst (op de Wang overschrijven de getypte tekens de oude waarde) | |
| 58 | BH 11 KLIWIJS1 | volledig schrappen: de sleutel van het adres opstelling wordt BIJGEVOEGD (3670 GOSUB 14060) in plaats van verwijderd; bij een VIP-klant (code 6) wordt de sleutel verwijderd met de S8 van de vorige sleutelbewerking (soort 1 = adres) in plaats van 2 | verweesde sleutels in KLIKEY, HAALKLI1 lost het op |
| 59 | BH 11 KLIWIJS1 | nieuwe klant: de naamsleutel wordt enkel gemaakt als N8$ (de tekst van de vorige sleutelbewerking, bij de eerste klant leeg) niet met "." begint; na het schrappen van een klant met naam "." komt er geen naamsleutel | klant niet vindbaar op naam |
| 60 | BH 11 KLIWIJS1 | het aanpassen van de verkoopgegevens (CHANGE, 16550) staat in de bron uit (N9=0: GOTO 16650) | bewust? |
| 61 | BH 11 KLIWIJS1 | afwijkingen Python: een klant wordt bij het ophalen niet bezet gezet (wel vrijgemaakt met "z" bij het wegschrijven); geen adrescontrole via Google; de verkoopfile (C7=1) wordt bij het schrappen niet gewist; lijst postcodes: kiezen met het volgnummer in plaats van de muis; alfavelden: leeg = getoonde waarde | |
| 62 | AF 1 VERBET | klant >= 4499 (geen abonnee): D39 wordt toch weggeschreven met K011 en COOR$ van de vorige abonnee die in VERBET geopend werd, en de toestelcodes CDBR/CDON/CDAUDA/CDONDA van die vorige klant komen in N02$() (positie 16-17) van deze klant | extra info van een andere klant overgenomen |
| 63 | AF 1 VERBET | leverancier/onkostenrekening: T() wordt niet uitgepakt (30-37 tonen de waarden van de vorige klant) en niet weggeschreven (wijzigen gaat verloren) | |
| 64 | AF 1 VERBET | STOP "FOUT IN LEZEN SECTORNR" bij een onkostennota of uitgaande factuur die niet bestaat (programma stopt); financieel boek: bij het juiste jaar wordt de bezetcontrole overgeslagen (5140 -> 5220) en blijft "ALLE BEDRAGEN IN" de munt van een vorige keuze tonen | |
| 65 | AF 1 VERBET | klant/leverancier bezet door een andere terminal: RETURN leest het record niet opnieuw, dus de melding blijft terugkomen tot 0 getypt wordt | |
| 66 | AF 1 VERBET | tikfouten in de bron: jaarcontrole S0111 (4730) gebruikt S011 i.p.v. S111; label "16=S011(7,3)" bij T8; vraag CDONDA toont W-65 | cosmetisch |
| 67 | AF 1 VERBET | afwijkingen Python: een onbestaand nummer (bv. 41 in het financieel boek) wordt opnieuw gevraagd i.p.v. een Wang-fout; de "speciale modules" (7840-10760, enkel met de hand te starten) zijn niet omgezet | |
| 68 | AF 3 FINVERE | referentie en datum van een transferverrichting (codes 74-91) blijven staan: een gewone verrichting daarna krijgt in het financieel dagboek de referentie (D(2)) en datum (D(3)) van die transfer i.p.v. 0 en de datum van vandaag; het bedrag van de vorige verrichting staat als voorstel | foute referentie/datum in FINBKA-lijnen |
| 69 | AF 3 FINVERE | menu op het einde: 3 = UITFCBTY bestaat niet in Python (wel UITFCBT0); de printerkeuze voor KLISTAAT/FINDBK wordt overgeslagen (die programma's kiezen zelf, alles naar PDF) | |
| 70 | AF 5 INVEST | bij verbeteren (job 2) wordt de factuurdatum niet gevraagd: het btw-tarief (B9: voor/na 1996) komt van de datum van vandaag of van de vorige ingave, niet van de factuurdatum | enkel voor heel oude investeringen |
| 71 | AF 5 INVEST | regel 2510 begint met GOTO 2520: de koppen VERKOOPDATUM/Omsch VERKOOP worden nooit aangepast (dode code); CHANGE (D16) staat uit | |
| 72 | AF 5 INVEST | KLIENTA bezet door terminal >= 4 kan enkel door terminals 1-3 met 9 vrijgemaakt worden; klopt A(29) niet met het nr, dan STOP "INVEST. NIET WEGGESCHREVEN" en blijft KLIENTA bezet | |
| 73 | AF 6 INVESTLI | verkochte investeringen (verkoopdatum <> 0) komen in elke lijst tot en met vorig jaar (ook "compleet afgeschreven" en "nog lopend"): regel 1820 slaat de selectie dan over | lijsten 2 en 3 zijn langer dan hun titel zegt |
| 74 | AF 6 INVESTLI | de hoofding komt bij de eerste investering (ook als die niet in de lijst komt); de kolomkoppen worden afgekapt (INV N, TOT AFGESC); een aard 0 telt in T(0) (op de Wang een fout) | |
| 75 | AF 6 INVESTLI | Python: de afdruk wordt niet opgeslagen in de afsluitmap I:\platters\<jaar> (automatische print-out) en VERFICHE wordt daarna niet automatisch gestart; printerkeuze vervangen door PDF | test: de bijgeboekte onkostenrekeningen 21140-21145 waren identiek aan wat global5 er al had staan |
| 76 | AF 8 KASBH0 | de totalen lopen over de bladen door (T() wordt niet per blad op 0 gezet) en de kolommen bonnr/datum van de totaallijn zijn altijd 0; de btw op code 8 (NEG&EA) wordt berekend met het tarief van code 4 | |
| 77 | AF 8 KASBH0 | een STOP (verkeerde muntcd, bondatum, bonbedrag verschillend van betaald bedrag) stopt het programma; een bon met waardecheques (Siemens) wordt nooit opgenomen | |
| 78 | AF 8 KASBH0 | Python: werkbons (W + nr) niet omgezet; VFU/HEX(0B)-sturing voor werkbonpapier (terminal 3/7) weggelaten; een lijnnr buiten het bestand wordt opnieuw gevraagd; tussenvoegen = lege lijn vóór de gekozen lijn | AKAS001/002 zijn nu leeg (kasboek niet meer gebruikt?) |
| 79 | AF 14 PREAFSL | bij "BESTAAT REEDS" leidt 0=EINDE niet tot stoppen: er volgt toch "BESTAANDE GEGEVENS WORDEN OVERSCHREVEN (1=VERDER/0=EINDE)"; in de keten slaat INVERKGR klanten met C(7)<>1 over | test 2025: investeringen lopend jaar en onkostenfiches byte-gelijk aan I:\platters\2025, de rest verschilt enkel door gewijzigde data |
| 80 | AF 14 PREAFSL | Python: BELAST0 (proefbalans) is nog niet omgezet, de keten stopt daar met een melding; I:\platters\JJJJ = SERVER2012\nplplatv6\platters\JJJJ; de kopie van de platters na afsluiten december komt in de werkkopie (c:\nplplat\copy31-12-JJJJ) | |
| 81 | BH INVERKGR/LEVALFA | Python (verbeterd naar global5): lijst zakencijfers had een eigen opmaak (geen "ALAIN", datum van vandaag i.p.v. menudatum, CD-kolom); nu zoals 2990-3360. Beide lijsten schrijven nu dezelfde bytes als de Wang (ook voor I:\platters) | |
| 82 | AF 15 SLUITAFN | BTW-listing: bij de tweede doorloop (XML) wordt de laatste groep (hoogste btw-nummer) niet weggeschreven terwijl die wel in de totalen zit; dan volgt "VERSCHIL IN TOTALEN" en stopt het afsluiten. Een particuliere huurder (.7) met btw-nummer en P(3)<>0 geeft altijd "FOUT IN LINK KL - FACT" (F(7) wordt in de nieuwe structuur nooit gevuld). De kopie van de XML naar I:\platters\JJJJ wordt nooit uitgevoerd (sprong over de code) | test 2025 op "Vr afsluiten jr": VATLIST-2025.XML en Overzicht BTW aangiften.txt byte-gelijk |
| 83 | AF 15 SLUITAFN | overboeken investeringen gebruikt P(8) van de laatst gelezen onkostenrekening (21254) i.p.v. van de investering om "verkocht" te bepalen; bij degressief (C(4)=8) na 7 jaar zou C0(21+C(1)) buiten de tabel vallen (Wang-fout, Python: 0) | |
| 84 | AF 15 SLUITAFN | Python: geen printerkeuze en geen afdruk (global5 drukt ook niets af: K01=0 aan het einde, het overzicht staat enkel in I:\platters\JJJJ); D1=0 (menudatum opnieuw vragen) niet nagebootst; bezet zetten niet nagebootst; de mail gaat via het standaard mailprogramma (test: eigen adres) i.p.v. emailBoekjaar.vbs/Outlook | |
| 85 | AF 15 SLUITAFN / platters | Python schrijft dezelfde waarden als global5 (test: D19 21768 sectoren, FINBKA, AANKOP06 en 287 verkoopfiles gelijk aan "Na afsluiten jr"), maar laat de bytes na het recordeinde (FD) en het tijdstempel in de END-sector ongewijzigd; global5 zet daar nullen/datum | |
