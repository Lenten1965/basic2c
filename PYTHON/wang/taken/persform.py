"""
PS 15 - PERSFORM (D52, "AFDRUKKEN VERLOFAANVRAAG-WERKSTAAT"): het lege formulier VERLOFAANVRAAG,
een gekozen aantal exemplaren. Jobs 2 en 3 zijn leeg in de bron (terug naar de keuze).
"""
from ..gemeen import Rapport, kies_uitvoer, lever_af

T10 = " " * 10
T15 = " " * 15


def _formulier(r, eerste):
    if eerste:
        r.p("\x1bCH")
        r.p()
        r.p()
    r.p("\x0e" + T10 + "VERLOFAANVRAAG")
    r.p()
    r.p()
    r.p()
    r.p(T10 + "Alle verlofdagen moeten minstens ACHT dagen op voorhand")
    r.p(T10 + "aangevraagd worden. Verlof genomen zonder toestemming wordt")
    r.p(T10 + "als onwettige afwezigheid genoteerd.")
    r.p(T10 + "Halve dagen worden slechts uitzonderlijk toegestaan.")
    r.p()
    r.p()
    r.p(T10 + "Ondergetekende: ___________________________________________")
    r.p()
    r.p(T10 + "Personeel nr  : _________________")
    r.p()
    r.p(T10 + "wenst afwezig te zijn op volgende data: ___________________")
    r.p()
    r.p(T10 + "___________________________________________________________")
    r.p()
    r.p(T10 + "om volgende reden:")
    r.p()
    r.p(T15 + "0 - Verlofdag naar keuze")
    r.p(T15 + "0 - Inhaalverlof overuren")
    r.p(T15 + "0 - Toegestane afwezigheid")
    r.p(T15 + "0 - Vergoed verlet")
    r.p(T15 + "0 - Compensatiedagen")
    r.p(T15 + "0 - ______________________")
    r.p()
    r.p()
    r.p((T10 + "Datum:___/___/______").ljust(45) + "Datum: ___/___/______")
    r.p((T10 + "Handtekening Werknemer").ljust(45) + "Goedkeuring Werkleider")
    r.p()
    r.p()
    r.p()
    r.p()
    r.p(T10 + "Verlof TOEGESTAAN - GEWEIGERD")
    r.p()
    r.p(T10 + "Datum: ___/___/______")
    r.p(T10 + "Handtekening werkgever")
    r.p()
    r.p()
    r.p()
    r.p()
    r.p(T10 + "NB: - Af te geven aan de administratieve bediende na goedkeuring")
    r.p(T10 + "      werkleider.")
    r.p("\f")


def start(t, d):
    t.cls()
    t.at(2, 10).p("UITPRINTEN VERLOFAANVRAGEN")
    keuze = kies_uitvoer(t, 10, 2)
    if keuze == 0:
        return
    while True:
        t.cls()
        t.at(8, 10).box(6, 50)
        t.at(9, 12).p("- VERLOFAANVRAAG   = 1")
        t.at(10, 12).p("-                  = 2")
        t.at(11, 12).p("-                  = 3")
        t.at(13, 11).p("- EINDE             = 0")
        while True:
            t.at(16, 1, 79)
            j = t.getal("GEKOZEN JOB? ", 3, "", leeg=0)
            if not isinstance(j, int) or j <= 0:
                return
            if j == 1:
                break
        t.at(17, 1, 79)
        a = t.getal("AANT EXEMPLAREN? ", 3, "", leeg=0)
        if not isinstance(a, int) or a <= 0:
            continue
        r = Rapport("VERLOFAANVRAAG", liggend=False)
        for i in range(a):
            _formulier(r, i == 0)
        lever_af(t, r, keuze)
