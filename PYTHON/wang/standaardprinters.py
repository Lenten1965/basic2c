"""
standaardprinters.py - de standaardprinter (PN01) per programma en per terminal, zoals ze in global5 in de
programma's zelf staan ("Printer voorkeuze", bv. IF T0=1 OR T0=2 ... THEN PN01=8). Uit de bron op D52 gehaald
op 28-12-2026. Terminal 1 t/m 20 van links naar rechts; de nummers zijn die van de printertabel (printers.json).

Facturen (KLIFAK5, FACTBON1, FAKTMND3, E-FACT2) gaan in global5 op ELKE terminal naar printer 7 (HP P3015 P1);
de andere programma's kijken naar het terminalnummer (bv. terminal 9 MICHELE: meestal printer 2).
Een programma dat hier niet staat, volgt ALGEMEEN (de keuze in FREEPRNT).
OFFERTES = OFFERTE1 in global5. FAKTMND3 drukt zijn gegevenslijst in global5 op printer 8 af, de facturen op 7: hier 7.
"""
#             T: 1   2   3   4   5   6   7   8   9  10  11  12  13  14  15  16  17  18  19  20
ALGEMEEN = (8, 8, 9, 17, 18, 18, 1, 8, 2, 17, 1, 8, 17, 19, 8, 6, 8, 8, 8, 8)

_GROEPEN = [
    ((1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1),
     """APERSVER"""),
    ((8, 8, 1, 17, 2, 2, 8, 8, 2, 2, 1, 8, 17, 19, 8, 8, 8, 8, 8, 8),
     """ARTIDEM0 BTWIDEM ENDART0 FILEART1 INKSTAT INVERKGR INVESTLI JRREST KASBH0 LEVALFA LISTKL1
        LKFACPST LOOKFAC3 LOOKFAC4 LOOKFCT"""),
    ((8, 8, 9, 17, 2, 2, 8, 8, 2, 2, 1, 8, 17, 19, 8, 8, 8, 8, 8, 8),
     """BELAST0 KLIWIJS1 OMZWINS0 PERSBETA"""),
    ((1, 1, 9, 7, 8, 8, 3, 1, 2, 7, 1, 1, 7, 9, 9, 6, 9, 9, 9, 9),
     """BESTELB6 BNLEVC5 COPBEST6 INBKBST7 INVENT0 KASVERK0 LIJSTCD0 OFFERTES ONVERKB PRIJSLS2
        PRSETIK0 STOCKLS0"""),
    ((8, 1, 9, 7, 8, 8, 3, 8, 2, 7, 1, 1, 7, 9, 9, 6, 9, 9, 9, 9),
     """BONCOPY0 OFFCOPY0"""),
    ((8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8, 8),
     """BTWAAN4 FILEWIJ0 FINDBK INKFAKBK KLFICHE KLISTAAT LEVFICH LEVSTAAT MCFILE1 NEWFLOP5 ONKFICH
        PAYDISK5 SPLGOEDY UFAKBOEK VERFICHE"""),
    ((8, 8, 9, 17, 18, 18, 1, 8, 2, 17, 1, 8, 17, 19, 8, 8, 8, 8, 8, 8),
     """CHEQKAS0"""),
    ((8, 8, 1, 17, 18, 18, 8, 8, 2, 2, 1, 8, 17, 19, 8, 8, 8, 8, 8, 8),
     """CONTROL0 HISTOST0 NSTOCK0"""),
    ((7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7, 7),
     """E-FACT2 FACTBON1 FAKTMND3 KLIFAK5 UITREKS5"""),
    ((8, 8, 1, 17, 2, 2, 1, 8, 2, 2, 1, 8, 17, 19, 8, 6, 8, 8, 8, 8),
     """FINVERE"""),
    ((8, 8, 1, 17, 18, 18, 1, 8, 2, 17, 1, 8, 17, 19, 8, 8, 8, 8, 8, 8),
     """KLIJALF"""),
    ((1, 1, 9, 7, 8, 8, 3, 1, 7, 7, 1, 1, 7, 9, 9, 9, 9, 9, 9, 9),
     """LIJCH0"""),
    ((8, 8, 1, 17, 18, 18, 1, 8, 2, 2, 1, 8, 17, 19, 8, 6, 8, 8, 8, 8),
     """LOOKFACT"""),
    ((8, 1, 9, 7, 8, 8, 1, 8, 2, 7, 1, 1, 7, 9, 9, 6, 9, 9, 9, 9),
     """LSTWRKB2"""),
    ((8, 8, 9, 17, 18, 18, 8, 8, 2, 2, 1, 8, 17, 19, 8, 8, 8, 8, 8, 8),
     """MISTERC1"""),
    ((6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6, 6),
     """SLUITAFN STOCKEND"""),
    ((8, 8, 9, 17, 2, 2, 1, 8, 2, 2, 1, 8, 17, 19, 8, 6, 8, 8, 8, 8),
     """TOEDEPA"""),
]
PER_PROGRAMMA = {naam: printers for printers, namen in _GROEPEN for naam in namen.split()}

# Facturen: hiervoor kan een station of terminal een eigen printer hebben ("printer_facturen")
FACTUREN = {"KLIFAK5", "FACTBON1", "FAKTMND3", "E-FACT2"}

# Programma's die op printer 3 (het kopietoestel) op A3 liggend afdrukken: IF PN01=3 THEN A03$=" /A3"
A3_OP_KOPIETOESTEL = set("""APERSVER ARTIDEM0 BELAST0 BTWAAN4 BTWIDEM CHEQKAS0 CONTROL0 ENDART0 FAKTMND3 FILEART1
    FILEWIJ0 FINDBK FINVERE FREEPRNT HISTOST0 INKFAKBK INKSTAT INVENT0 INVERKGR INVESTLI JRREST
    KLFICHE KLIJALF KLISTAAT LEVALFA LEVFICH LEVSTAAT LIJCH0 LIJSTCD0 LISTKL1 LKFACPST LOOKFAC3
    LOOKFAC4 LOOKFACT LOOKFCT MISTERC1 NEWFLOP5 NSTOCK0 OMZWINS0 ONVERKB PAYDISK5 PERSBETA
    PRIJSLS2 SLUITAFN SPLGOEDY STOCKEND STOCKLS0 TOEDEPA UFAKBOEK VERFICHE""".split())


def global5(programma, terminal):
    """Printernummer dat global5 voorstelt voor dit programma op deze terminal."""
    rij = PER_PROGRAMMA.get(programma or "", ALGEMEEN)
    return rij[terminal - 1] if 1 <= terminal <= len(rij) else 8
