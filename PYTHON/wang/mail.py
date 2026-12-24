"""
Mail versturen via het standaard mailprogramma van deze pc (Simple MAPI), met het eigen adres van de pc als
afzender. In global5 deed c:\\wangprint\\emailFacturen.vbs dat via Outlook (venster tonen, en bij
"zonder verzendknop" meteen versturen).
Webversie (Pi) en elke pc met "mail_via": "o365" in het stationsbestand: via het eigen Office 365-account van de
gebruiker (o365.py, Microsoft Graph).
"""
import ctypes
import os
import sys

MAPI_LOGON_UI = 0x1
MAPI_DIALOG = 0x8
MAPI_TO = 1


class MailFout(Exception):
    pass


def _structuren():
    from ctypes import POINTER, Structure, c_ulong, c_void_p, c_wchar_p

    class Recip(Structure):
        _fields_ = [("ulReserved", c_ulong), ("ulRecipClass", c_ulong), ("lpszName", c_wchar_p),
                    ("lpszAddress", c_wchar_p), ("ulEIDSize", c_ulong), ("lpEntryID", c_void_p)]

    class Bestand(Structure):
        _fields_ = [("ulReserved", c_ulong), ("flFlags", c_ulong), ("nPosition", c_ulong),
                    ("lpszPathName", c_wchar_p), ("lpszFileName", c_wchar_p), ("lpFileType", c_void_p)]

    class Bericht(Structure):
        _fields_ = [("ulReserved", c_ulong), ("lpszSubject", c_wchar_p), ("lpszNoteText", c_wchar_p),
                    ("lpszMessageType", c_wchar_p), ("lpszDateReceived", c_wchar_p),
                    ("lpszConversationID", c_wchar_p), ("flFlags", c_ulong), ("lpOriginator", POINTER(Recip)),
                    ("nRecipCount", c_ulong), ("lpRecips", POINTER(Recip)), ("nFileCount", c_ulong),
                    ("lpFiles", POINTER(Bestand))]

    return Recip, Bestand, Bericht


def via_o365():
    """Office 365 (Graph) i.p.v. het standaard mailprogramma: altijd buiten Windows, anders met "mail_via": "o365"."""
    from . import config
    return sys.platform != "win32" or str(config.station().get("mail_via", "")).lower() == "o365"


def verstuur(aan, onderwerp, tekst, bijlagen=(), tonen=True, t=None):
    """Maakt de mail in het standaard mailprogramma. tonen=True: het venster blijft open en de gebruiker
    verstuurt zelf (MET verzendknop); tonen=False: meteen versturen. Fout -> MailFout.
    Via Office 365 (via_o365): t = de terminal (aanmelden en bevestigen op het scherm)."""
    if via_o365():
        from . import o365
        try:
            return o365.verstuur(aan, onderwerp, tekst, bijlagen, tonen, t)
        except o365.Fout as e:
            raise MailFout(str(e)) from e
    Recip, Bestand, Bericht = _structuren()
    ontv = (Recip * 1)()
    ontv[0].ulRecipClass = MAPI_TO
    ontv[0].lpszName = aan
    ontv[0].lpszAddress = "SMTP:" + aan
    bij = [b for b in bijlagen if b]
    for b in bij:
        if not os.path.exists(b):
            raise MailFout(f"BIJLAGE ONTBREEKT: {os.path.basename(b)}")
    files = (Bestand * max(1, len(bij)))()
    for i, b in enumerate(bij):
        files[i].nPosition = 0xFFFFFFFF
        files[i].lpszPathName = os.path.abspath(b)
        files[i].lpszFileName = os.path.basename(b)
    msg = Bericht()
    msg.lpszSubject = onderwerp
    msg.lpszNoteText = tekst
    msg.nRecipCount = 1
    msg.lpRecips = ontv
    msg.nFileCount = len(bij)
    msg.lpFiles = files if bij else None
    try:
        mapi = ctypes.WinDLL("mapi32.dll")
        f = mapi.MAPISendMailW
    except (OSError, AttributeError) as e:
        raise MailFout(f"GEEN STANDAARD MAILPROGRAMMA ({e})") from e
    f.argtypes = [ctypes.c_size_t, ctypes.c_size_t, ctypes.POINTER(Bericht), ctypes.c_ulong, ctypes.c_ulong]
    f.restype = ctypes.c_ulong
    rc = f(0, 0, ctypes.byref(msg), MAPI_LOGON_UI | (MAPI_DIALOG if tonen else 0), 0)
    if rc not in (0, 1):  # 1 = MAPI_USER_ABORT: venster gesloten zonder versturen
        raise MailFout(f"MAPI-FOUT {rc}")
    return rc == 0
