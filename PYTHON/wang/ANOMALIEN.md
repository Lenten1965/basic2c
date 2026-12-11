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
