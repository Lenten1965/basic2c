#!/usr/bin/env python3
"""
peppol_txt.py - DHOLLANDER facturen en creditnota's doorsturen via recommand.eu,
                zonder XML: alle gegevens komen uit de Epson-TXT (of, als die ontbreekt, uit de PDF).

Gebruik:
    peppol_txt.py 19769 [--test] [--pdf] [--droog]   een document
    peppol_txt.py [--test] [--pdf] [--droog]         nummer per nummer (Enter = volgende, 0 = stop)

    --test   playground-account van recommand.eu, toont samenvatting en payload
    --pdf    PDF meesturen als bijlage (als hij bestaat)
    --droog  alleen de payload tonen, niets versturen

De API-sleutels staan in peppol_config.json naast dit programma.
Voor documenten zonder TXT is de module pypdf nodig (pip install pypdf).

Opbouw:
    1. Instellingen
    2. Bestanden lezen   (TXT of PDF -> tekstregels)
    3. Tekst ontleden    (kop, lijnen, totalen)
    4. Payload bouwen    (recommand-formaat)
    5. Versturen         (recommand API)
    6. Bediening
"""

import base64
import calendar
import datetime
import json
import logging
import os
import re
import socket
import sys
import time
import urllib.error
import urllib.request
from copy import deepcopy

# ---------------------------------------------------------------------------
# 1. Instellingen
# ---------------------------------------------------------------------------

API_URL = "https://peppol.recommand.eu/api/peppol"
# Map van het programma: naast de .exe (PyInstaller) of naast dit script. Config en log staan daar.
PROGRAM_DIR = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
CONFIG_FILE = os.path.join(PROGRAM_DIR, "peppol_config.json")
DEFAULT_PATHS = r'["\\SERVER2012\Boekhouding\global_data\UITGFACT", "PDF", "XML"]'

DEFAULT_IBAN = "BE90280055968532"
DEFAULT_BIC = "GEBABEBB"
PAYMENT_DAYS = 30  # standaard "30 d einde maand"; afwijkingen per klant in peppol_config.json
AVV_NOTE = "Algemene verkoopsvoorwaarden: https://dhollander.be/algemene-verkoopsvoorwaarden/"
REVERSE_CHARGE_REASON = "Btw verlegd naar medecontractant, KB nr. 1, art. 20"
MAX_PDF_SIZE = 50 * 1024 * 1024

# Btw-codes van het facturatieprogramma: code -> (categorie, vrijstellingscode, reden)
ZERO_RATE_CODES = {
    5: ("AE", "VATEX-EU-AE", REVERSE_CHARGE_REASON),  # CODE 5: btw verlegd naar medecontractant
    6: ("Z", "", ""),                                  # CD 6: vrij van btw
    8: ("E", "", "Vrij van btw art. 39 of 42 par. 1,2 W.B.T.W."),  # CODE 8, bv. waarborg (UFC22228)
}

AMOUNT = r"[-+]?\d{1,3}(?:,\d{3})*\.\d{2}"

logging.basicConfig(
    level=logging.ERROR,
    format="%(asctime)s - %(levelname)s - %(message)s",
    datefmt="%Y-%m-%d %H:%M",
    handlers=[logging.StreamHandler(sys.stdout),
              logging.FileHandler(os.path.join(PROGRAM_DIR, "peppol.log"), mode="a", encoding="utf-8")],
)
log = logging.getLogger(__name__)
logging.getLogger("pypdf").setLevel(logging.CRITICAL)


class DocumentFout(Exception):
    """Document kan niet verwerkt worden; de tekst komt in peppol.log."""


def load_config(test_mode):
    with open(CONFIG_FILE, encoding="utf-8") as f:
        data = json.load(f)
    return dict(data["playground" if test_mode else "productie"], betalingstermijnen=data.get("betalingstermijnen", {}))


def amount(text):
    return float(text.replace(",", "").replace("+", ""))


def money(value):
    return f"{value:.2f}"


# ---------------------------------------------------------------------------
# 2. Bestanden lezen
# ---------------------------------------------------------------------------

def document_paths(nr):
    """Geeft (txt, pdf)."""
    raw = os.environ.get("PEPPOL", DEFAULT_PATHS)
    base, pdf_dir = [s.strip().strip('"') for s in raw.strip("[]").split(",")][:2]
    return (_bestaand(os.path.join(base, f"UFC{nr}.txt")),
            _bestaand(os.path.join(base, pdf_dir, f"UFC{nr}.pdf")))


def _bestaand(pad):
    """Op de Pi (Linux) telt hoofdletter/kleine letter: UFC23950.TXT of .txt, .pdf of .PDF."""
    if os.path.exists(pad):
        return pad
    stam, ext = os.path.splitext(pad)
    for e in (ext.upper(), ext.lower()):
        if os.path.exists(stam + e):
            return stam + e
    return pad


def text_from_txt(path):
    """Epson-printbestand: stuurcodes (ESC + 1 teken en andere besturingstekens) eruit."""
    with open(path, "rb") as f:
        raw = f.read()
    raw = re.sub(rb"\x1b.", b"", raw, flags=re.DOTALL)
    raw = re.sub(rb"[\x00-\x08\x0b-\x1f]", b"", raw)
    return raw.decode("latin-1")


def text_from_pdf(path):
    try:
        import pypdf
    except ImportError:
        raise DocumentFout("TXT niet gevonden en pypdf niet geïnstalleerd (pip install pypdf)")
    reader = pypdf.PdfReader(path)
    text = "\n".join(page.extract_text(extraction_mode="layout") for page in reader.pages)
    # Voorgedrukte tekst van het briefpapier die aan de factuurgegevens vastplakt.
    return re.sub(r"Elektro en Gas :ons vak !|(?<=\d)Brugge,", "", text)


def read_source(txt_path, pdf_path):
    """Tekst van het document: de TXT, of anders de PDF."""
    if os.path.exists(txt_path):
        return text_from_txt(txt_path)
    if os.path.exists(pdf_path):
        return text_from_pdf(pdf_path)
    raise DocumentFout("TXT en PDF niet gevonden")


def read_pdf_base64(path):
    if not os.path.exists(path):
        return None
    if os.stat(path).st_size > MAX_PDF_SIZE:
        raise DocumentFout("PDF te groot")
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


# ---------------------------------------------------------------------------
# 3. Tekst ontleden
# ---------------------------------------------------------------------------

ITEM = re.compile(rf"^\s+([-+]?\d+(?:\.\d+)?)\s{{2,}}(\S.*?)\s{{2,}}({AMOUNT})\s+({AMOUNT})\s+(\d)\s*$")
ITEM_START = re.compile(r"^\s{8,}([-+]?\d+(?:\.\d+)?)\s{2,}(\S.*?)\s*$")
ITEM_END = re.compile(rf"^\s{{10,}}(\S.*?)\s{{2,}}({AMOUNT})\s+({AMOUNT})\s+(\d)\s*$")
ITEM_SINGLE = re.compile(rf"^\s{{10,}}(\S.*?)\s{{2,}}({AMOUNT})\s+(\d)\s*$")
RECUPEL = re.compile(rf"RECUPEL BIJDRAGE\s+({AMOUNT})")
KORTING = re.compile(rf"KORTING( CONTANT)?:\s+({AMOUNT})")
BETAALD = re.compile(r"BETAALD\s+\w+\s+\d\d,\d\d,\d\d\s*([-+]?\d+(?:\.\d+)?)\s*EURO")
TOTALS_HEADER = re.compile(r"TE BETALEN BEDRAG|TE GOED|TOTAAL BEDRAG")


def parse_header(text):
    """Documentsoort, nummer, datum en klantgegevens."""
    head = re.search(r"(FACTUUR|CREDITNOTA|CREDIETNOTA) NR\s*:\s*(\d+)", text)
    if not head:
        raise DocumentFout("Geen factuur- of creditnotanummer gevonden")
    date = (re.search(r"^\s*(\d{1,2})[,/](\d\d)[,/](\d\d)(?!\d)", text, re.M)
            or re.search(r"NR\s*:\s*\d+\s+(\d{1,2})[,/](\d\d)[,/](\d\d)(?!\d)", text))  # oude opmaak: datum achter het nummer
    if not date:
        raise DocumentFout("Geen factuurdatum gevonden")
    vat = re.search(r"^\s*BE\s?([\d,.]{9,13})", text, re.M)  # klant; die van D'hollander staat na "BTW"
    digits = re.sub(r"\D", "", vat.group(1)).zfill(10) if vat else ""

    h = {
        "type": "invoice" if head.group(1) == "FACTUUR" else "creditNote",
        "nr": head.group(2),
        "issueDate": datetime.date(2000 + int(date.group(3)), int(date.group(2)), int(date.group(1))),
        "vatDigits": "" if set(digits) <= {"0"} else digits,
        "name": "", "street": "", "postalZone": "", "city": "",
    }
    lines = text.split("\n")
    for i, line in enumerate(lines):
        if re.match(r"^\s{30,}M\.\s", line):
            h["name"] = line.strip()[2:].strip()
            following = [l for l in lines[i + 1:i + 7] if l.strip()]
            if following:
                street = re.sub(r"BE\s?[\d,.]{9,13}|BTW-NR", "", following[0])
                h["street"] = re.sub(r"\s{2,}", " ", street).strip()
            for l in following[1:5]:
                m = re.match(r"^\s+(\d{4})\s+(\S.*?)\s*$", l)
                if m:
                    h["postalZone"], h["city"] = m.groups()
                    break
            break
    ref = re.search(r"\*{3}(\d{3}/\d{4}/\d{5})\*{3}", text)
    h["paymentReference"] = f"***{ref.group(1)}***" if ref else ""
    iban = re.search(r"IBAN:?\s+(BE\d\d(?: ?\d{4}){3})", text)
    h["iban"] = iban.group(1).replace(" ", "") if iban else DEFAULT_IBAN
    return h


def parse_body(text):
    """Lijnen, Recupel, kortingen en het totalenblok."""
    body = {"items": [], "korting": 0.0, "korting_contant": 0.0, "betaald": 0.0}
    lines = text.split("\n")
    pending = None
    last_code = None

    def add(qty, txt, total, code):
        nonlocal last_code
        body["items"].append({"qty": qty, "text": txt, "total": total, "code": code})
        last_code = code

    for i, line in enumerate(lines):
        if TOTALS_HEADER.search(line):
            body["totals"] = parse_totals(line, lines[i + 1:i + 6])
            break
        m = ITEM.match(line)
        if m:
            q, t, _price, tot, c = m.groups()
            add(amount(q), t.strip(), amount(tot), int(c))
            pending = None
            continue
        m = ITEM_END.match(line)
        if m and pending:
            t, _price, tot, c = m.groups()
            add(pending["qty"], " - ".join(pending["text"] + [t.strip()]), amount(tot), int(c))
            pending = None
            continue
        m = ITEM_SINGLE.match(line)
        if m and not pending:
            t, tot, c = m.groups()
            add(1.0, t.strip(), amount(tot), int(c))
            continue
        m = RECUPEL.search(line)
        if m:
            add(1.0, "Recupel bijdrage", amount(m.group(1)), last_code)
            continue
        m = KORTING.search(line)
        if m:
            body["korting_contant" if m.group(1) else "korting"] += amount(m.group(2))
            continue
        m = BETAALD.search(line)
        if m:
            body["betaald"] = abs(float(m.group(1)))
            continue
        m = ITEM_START.match(line)
        if m and not re.search(AMOUNT, line):
            pending = {"qty": amount(m.group(1)), "text": [m.group(2).strip()]}
            continue
        if pending and line.strip() and not re.search(AMOUNT, line) and line.strip() != ".":
            pending["text"].append(line.strip())
    if "totals" not in body:
        raise DocumentFout("Geen totalenblok gevonden")
    return body


def parse_totals(header_line, next_lines):
    """
    Het totalenblok heeft drie vormen:
      TXT nieuw: [b1 b2 b3 excl incl] [v1 v2 v3 btw]
      TXT oud:   [b1 b2 b3 excl] [incl] [v1 v2 v3 btw]
      PDF:       [b1 b2 b3 excl] [v1 v2 v3 btw incl]
    """
    columns = [(int(c), float(r)) for c, r in re.findall(r"(\d)=(\d\d\.\d)%", header_line)]
    rows = [[amount(x) for x in re.findall(AMOUNT, l)] for l in next_lines]
    rows = [r for r in rows if r]
    if not rows or len(rows[0]) < 4:
        raise DocumentFout("Totalenblok onleesbaar")
    bases, rest = rows[0], rows[1:]
    incl = bases[4] if len(bases) >= 5 else None
    vat_row = next((r for r in rest if len(r) >= 4), None)
    if vat_row is None:
        raise DocumentFout("Btw-regel in totalenblok onleesbaar")
    if incl is None:
        single = next((r[0] for r in rest if len(r) == 1), None)
        incl = vat_row[4] if len(vat_row) >= 5 else single
    if incl is None:
        raise DocumentFout("Te betalen bedrag niet gevonden")
    slots = [{"code": c, "rate": r, "base": b, "vat": v}
             for (c, r), b, v in zip(columns, bases[:3], vat_row[:3]) if c != 0]
    return {"slots": slots, "excl": bases[3], "vat": vat_row[3], "topay": incl}


def order_info(text, nr):
    """(referentie, note), zelfde regels als peppol_nieuw.py."""
    bonnrs = dict.fromkeys(re.findall(r"Onze leveringsbon nr:\s*(\d{1,5})\b", text, re.IGNORECASE))
    orders = dict.fromkeys(o.strip()[:30] for o in re.findall(r"Uw bestelling:\s*([^\n]{1,30})\b", text, re.IGNORECASE) if o.strip())
    note = " | ".join([f"Bonnr: {b}" for b in bonnrs] + [f"Bestelling: {o}" for o in orders])

    referentie = ""
    for line in text.split("\n"):
        line = line.strip()
        credit_nr = re.search(r"CREDIE?TNOTA NR\s*:", line, re.IGNORECASE)
        if credit_nr:
            referentie = re.match(r"\s*\S+", line[credit_nr.end():] + " ").group(0).strip()[:35]
            break
        creditering = re.search(r"creditering", line, re.IGNORECASE)
        if creditering:
            referentie = line[creditering.start():creditering.start() + 35].strip()
            break
    werken = re.search(r"CD\s*1: WERKEN.*", text, re.IGNORECASE)
    if werken:
        referentie = re.sub(r"^(CD)\s*1", r"\g<1>1", werken.group(0).rstrip(), flags=re.IGNORECASE)[:51].strip()

    if referentie in ("", str(nr)) and not note:
        for keyword in ("project", "bestelling"):
            found = re.search(rf"\b{keyword}\b[^\n]{{0,20}}", text, re.IGNORECASE)
            if found:
                referentie = re.split(r"\s{2,}", found.group(0))[0]
                break
    return referentie.strip(), note.strip()


# ---------------------------------------------------------------------------
# 4. Payload bouwen
# ---------------------------------------------------------------------------

def vat_info(code, rates):
    rate = rates.get(code)
    if rate is None:
        raise DocumentFout(f"Btw-code {code} staat niet in het totalenblok")
    if rate > 0:
        return {"category": "S", "percentage": money(rate), "exemptionReason": "", "exemptionReasonCode": ""}
    if code not in ZERO_RATE_CODES:
        raise DocumentFout(f"Onbekende 0%-btwcode {code}")
    category, reason_code, reason = ZERO_RATE_CODES[code]
    return {"category": category, "percentage": "0.00", "exemptionReason": reason, "exemptionReasonCode": reason_code}


def split_article(text):
    """'5WG1125 1AB22,S KNX VOEDING' -> ('KNX VOEDING', '5WG1125 1AB22'); '/montage' -> ('montage', '').

    Artikelnr, komma zonder spatie, eventueel een merkcode van 1-3 letters ('S ', 'MW, '), omschrijving."""
    # Geen artikelnr bij een meerregelige omschrijving (' - ') of een decimale komma ('0,05 euro').
    m = re.match(r"^([^/,\s][^,]*?),(?!\d)(?:[A-Za-z]{1,3}[, ]\s*)?(\S.*)$", text)
    if m and " - " in m.group(1):
        m = None
    if m:
        return m.group(2).strip(), m.group(1).strip()
    return text.lstrip("/ ").strip(), ""


def build_line(item, sign, rates):
    """Een TXT-lijn als recommand-lijn. sign = -1 bij creditnota's (TXT toont die bedragen negatief)."""
    total = round(sign * item["total"], 2)
    qty = abs(item["qty"]) or 1.0
    if total < 0:
        qty = -qty  # bv. kosten op een creditnota: negatieve hoeveelheid, prijs blijft positief
    name, sellers_id = split_article(item["text"])
    return {
        "name": name,
        "description": "",
        "sellersId": sellers_id,
        "quantity": money(qty),
        "unitCode": "EA",
        "netPriceAmount": money(abs(total) / abs(qty)),
        "vat": {k: v for k, v in vat_info(item["code"], rates).items() if k in ("category", "percentage")},
    }


def recuperatie_vermelding(text):
    """'RECUPERATIEPRODUKTEN - BTW NIET TOEGEPAST rondschrijven ...' (over twee regels) als referentie (UFC22221)."""
    m = re.search(r"RECUPERATIEPRODUKTEN[^\n]*(?:\n[ \t]+(?!\s*!)[^\n]*\S)?", text)
    return re.sub(r"\s+", " ", m.group(0)).strip() if m else ""


def credited_invoices(text, nr):
    """Factuurnummers waarnaar een creditnota verwijst, bv. 'creditering factuur 19039', 'van factuu / nr. 19433'
    (over twee lijnen) of 'CN op F23097'. Bedragen en btw-code worden eerst weggelaten, zodat de verwijzing ook
    gevonden wordt als ze over meerdere lijnen loopt."""
    words = re.sub(rf"{AMOUNT}(?:\s+\d\s*$)?", " ", text, flags=re.M)
    found = re.findall(r"(?:factu\w*\.?\s*(?:nr\.?|n°)?\s*:?\s*|\bF\s?)(\d{5})\b", words, re.IGNORECASE)
    return [f for f in dict.fromkeys(found) if f != str(nr)]


def due_date(issue, days):
    """days dagen na factuurdatum, einde van die maand."""
    d = issue + datetime.timedelta(days=days)
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def vat_breakdown(items, slots, sign, rates, excl, vat_total):
    """Btw-overzicht per code, en kortingen (lijnen min basis per code). Moet sluiten op het totalenblok."""
    line_sum = {}
    for item in items:
        line_sum[item["code"]] = line_sum.get(item["code"], 0.0) + sign * item["total"]

    subtotals, discounts = [], []
    for slot in slots:
        vat = vat_info(slot["code"], rates)
        base = sign * slot["base"]
        subtotals.append({"taxableAmount": money(base), "vatAmount": money(sign * slot["vat"]), **vat})
        difference = round(line_sum.get(slot["code"], 0.0) - base, 2)
        if difference < 0:
            raise DocumentFout(f"Lijnen btw-code {slot['code']} kleiner dan de basis in het totalenblok")
        if difference > 0:
            discounts.append({"reasonCode": "95", "reason": "Korting", "amount": money(difference),
                              "vat": {"category": vat["category"], "percentage": vat["percentage"]}})

    if abs(sum(line_sum.values()) - sum(float(d["amount"]) for d in discounts) - excl) > 0.005:
        raise DocumentFout(f"Lijnen sluiten niet op totaal excl. btw {money(excl)}")
    if abs(sum(float(s["vatAmount"]) for s in subtotals) - vat_total) > 0.005:
        raise DocumentFout(f"Btw per code sluit niet op totaal btw {money(vat_total)}")
    return subtotals, discounts


def build_payload(nr, text, pdf_base64=None, payment_days=None):
    """payment_days: {btw-nummer: dagen} voor klanten met een andere termijn dan 30 d einde maand."""
    h = parse_header(text)
    if h["nr"] != str(nr):
        raise DocumentFout(f"Document bevat nummer {h['nr']}, niet {nr}")
    if not h["vatDigits"]:
        raise DocumentFout("Geen btw-nummer (particulier): niet via Peppol")
    body = parse_body(text)

    totals = body["totals"]
    if h["type"] == "invoice" and totals["excl"] < 0:
        h["type"] = "creditNote"  # factuur met negatief totaal (bv. eindejaarsbonus) gaat als creditnota
    is_credit = h["type"] == "creditNote"
    sign = -1 if is_credit else 1
    rates = {s["code"]: s["rate"] for s in totals["slots"]}
    excl, vat_total, topay = sign * totals["excl"], sign * totals["vat"], sign * totals["topay"]
    if body["korting_contant"]:
        # KORTING CONTANT (betalingskorting): het document vraagt lijnen + btw, zonder de korting.
        # Alain (14/10/2026): als gewone korting versturen, te betalen = basis + btw (bv. UCC25645: 712.62).
        topay = excl + vat_total
    lines = [build_line(item, sign, rates) for item in body["items"]]
    subtotals, discounts = vat_breakdown(body["items"], totals["slots"], sign, rates, excl, vat_total)

    referentie, note = order_info(text, nr)
    paid = body["betaald"]
    days = (payment_days or {}).get("BE" + h["vatDigits"], PAYMENT_DAYS)
    document = {
        "issueDate": h["issueDate"].isoformat(),
        "note": "CREDITNOTA" if is_credit else note,
        "buyerReference": recuperatie_vermelding(text) or referentie[:51].strip(),
        "currency": "EUR",
        "buyer": {"vatNumber": "BE" + h["vatDigits"], "name": h["name"], "street": h["street"],
                  "city": h["city"], "postalZone": h["postalZone"], "country": "BE"},
        "paymentMeans": [{
            "paymentMethod": "credit_transfer",
            "reference": h["paymentReference"] or ("verrekenen" if is_credit else ""),
            "iban": h["iban"],
            "financialInstitutionBranch": DEFAULT_BIC,
        }],
        "paymentTerms": {"note": "verrekening" if is_credit else f"{days} d einde maand"},
        "lines": lines,
        "vat": {"totalVatAmount": money(vat_total), "subtotals": subtotals},
        "totals": {  # recommand leest totalen alleen hier; bij creditnota's positief, net als de lijnen
            "taxExclusiveAmount": money(excl),
            "taxInclusiveAmount": money(excl + vat_total),
            "payableAmount": money(topay - paid),
            "paidAmount": money(paid),
        },
    }
    if discounts:
        document["discounts"] = discounts
    if is_credit:
        document["creditNoteNumber"] = str(nr)
        document["invoiceReferences"] = [{"id": f} for f in credited_invoices(text, nr)]
    else:
        document["invoiceNumber"] = str(nr)
        document["dueDate"] = due_date(h["issueDate"], days).isoformat()
    if pdf_base64:
        document["attachments"] = [{
            "id": f"UFC{nr}.pdf", "mimeCode": "application/pdf",
            "filename": f"UFC{nr}.pdf", "embeddedDocument": pdf_base64, "description": "Document in PDF",
        }]
    if not document["buyerReference"]:
        document["buyerReference"] = document["note"]
        document["note"] = AVV_NOTE

    return {"document": document, "documentType": h["type"], "recipient": f"0208:{h['vatDigits']}"}


# ---------------------------------------------------------------------------
# 5. Versturen
# ---------------------------------------------------------------------------

def post_json(url, payload, config, timeout):
    auth = base64.b64encode(f"{config['apiKey']}:{config['apiSecret']}".encode()).decode()
    req = urllib.request.Request(
        url, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"), method="POST",
        headers={"Authorization": f"Basic {auth}", "Content-Type": "application/json"},
    )
    return urllib.request.urlopen(req, timeout=timeout)


def recipient_is_registered(recipient, config):
    try:
        with post_json(f"{API_URL}/verify", {"peppolAddress": recipient}, config, timeout=10) as resp:
            return resp.getcode() == 200 and json.loads(resp.read().decode("utf-8")).get("isValid", False)
    except Exception:
        log.error(f"Recipient check mislukt voor {recipient}")
        return False


def send_document(payload, config, nr):
    """Verstuurt. Netwerkfout: tot 3 pogingen. HTTP-fout: meteen stoppen."""
    url = f"{API_URL}/{config['companyId']}/sendDocument"
    for attempt in range(3):
        try:
            with post_json(url, payload, config, timeout=90) as resp:
                return resp.getcode() == 200
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8")
            except Exception:
                detail = ""
            log.error(f"Document {nr} - HTTP {e.code}: {e.reason} {detail}".rstrip())
            return False
        except (urllib.error.URLError, socket.timeout):
            if attempt < 2:
                time.sleep(2 ** attempt)
        except Exception as e:
            log.error(f"Document {nr} - Onverwachte fout: {e}")
            return False
    log.error(f"Document {nr} - Timeout na 3 pogingen")
    return False


# ---------------------------------------------------------------------------
# 6. Bediening
# ---------------------------------------------------------------------------

def prepare(nr, with_pdf, config, verify=True):
    txt_path, pdf_path = document_paths(nr)
    text = read_source(txt_path, pdf_path)
    pdf_base64 = read_pdf_base64(pdf_path) if with_pdf else None
    payload = build_payload(nr, text, pdf_base64, config.get("betalingstermijnen"))
    if verify and not recipient_is_registered(payload["recipient"], config):
        raise DocumentFout(f"Ongeldige ontvanger {payload['recipient']}")
    return payload


def print_summary(payload):
    doc = payload["document"]
    print("\n=== TEST MODE ===")
    print(f"Factuur: {doc.get('invoiceNumber') or doc.get('creditNoteNumber')} | {payload['documentType'].upper()}")
    print(f"PEPPOL ontvanger: {payload['recipient']}")
    print(f"Lijnen: {len(doc['lines'])}")
    for i, line in enumerate(doc["lines"], 1):
        print(f"  {i}. {line['name'][:50]:50} → {line['vat']['percentage']}% | {line['vat']['category']}")
    print("\n--- PAYLOAD (zonder PDF) ---")
    shown = deepcopy(payload)
    shown["document"].pop("attachments", None)
    print(json.dumps(shown, indent=2, ensure_ascii=False))


def process(nr, opts, config):
    """True = verzonden (of droog), False = mislukt."""
    print(f"\nVerwerken {nr} (PDF={'Ja' if opts['pdf'] else 'Nee'})")
    try:
        payload = prepare(nr, opts["pdf"], config)
    except DocumentFout as e:
        log.error(f"Document {nr} - {e}")
        print(f"ERROR - document niet verwerkt: {e}")
        return False
    if opts["test"] or opts["droog"]:
        print_summary(payload)
    ok = True
    if opts["droog"]:
        print("DROOG - niets verzonden")
    elif send_document(payload, config, nr):
        print("SUCCESVOL VERZONDEN!")
    else:
        print("Verzending mislukt")
        ok = False
    print("\n" + "=" * 70)
    return ok


def main(argv):
    if "--help" in argv or "-h" in argv:
        print(__doc__)
        return
    opts = {flag: f"--{flag}" in argv or f"-{flag}" in argv for flag in ("pdf", "test", "droog")}
    config = load_config(opts["test"])
    print(f"Mode: {'Test' if opts['test'] else 'Productie'}")

    if len(argv) >= 2 and argv[1].isdigit():
        # afsluitcode 1 = mislukt: BASIC2C (FCTMAIL1) toont dan een fout op het scherm
        sys.exit(0 if process(int(argv[1]), opts, config) else 1)

    next_nr = 1
    while True:
        answer = input(f"\nDocumentnr? [{next_nr}] (Enter=volgende, 0=stop): ").strip()
        if answer == "0":
            break
        if answer and not answer.isdigit():
            print("Ongeldig nummer")
            continue
        nr = int(answer) if answer else next_nr
        process(nr, opts, config)
        next_nr = nr + 1


if __name__ == "__main__":
    main(sys.argv)
