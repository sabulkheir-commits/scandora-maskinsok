"""Tolkar text från annonssidor: pris, årsmodell, timmar, sluttid, ort, märke och kategori."""
import re
from datetime import datetime, timedelta

NBSP = " "

MANADER = {
    "jan": 1, "januari": 1, "january": 1,
    "feb": 2, "februari": 2, "february": 2,
    "mar": 3, "mars": 3, "march": 3,
    "apr": 4, "april": 4,
    "maj": 5, "may": 5,
    "jun": 6, "juni": 6, "june": 6,
    "jul": 7, "juli": 7, "july": 7,
    "aug": 8, "augusti": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "okt": 10, "oktober": 10, "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

MARKEN = [
    "Volvo", "Caterpillar", "Cat", "Komatsu", "Hitachi", "Liebherr", "JCB", "Doosan", "Develon",
    "Hyundai", "Case", "New Holland", "John Deere", "Kubota", "Takeuchi", "Wacker Neuson", "Bobcat",
    "Atlas Copco", "Epiroc", "Sandvik", "Scania", "Mercedes", "MAN", "Huddig", "Lundberg", "Ljungby",
    "Kramer", "Manitou", "Merlo", "Toyota", "Linde", "Jungheinrich", "Hamm", "Bomag", "Dynapac",
    "Sany", "XCMG", "Kobelco", "Yanmar", "Kato", "Terex", "Mecalac", "Massey Ferguson", "Valtra",
    "Fendt", "Claas", "Deutz-Fahr", "Ponsse", "Rottne", "Avant", "Weidemann", "Schäffer", "Giant",
    "Genie", "JLG", "Haulotte", "Hiab", "Palfinger", "Zeppelin", "Lännen", "Sennebogen", "Neuson",
]

KATEGORIER = [
    ("Kompaktmaskiner", ["minigrävare", "minigraver", "midigrävare", "minilastare", "kompaktlastare", "kompaktlast", "skid steer",
                         "mini excavator", "minibagger", "minidumper", "bandlastare", "kx0", "u10", "u17", "301.", "302.", "303.",
                         "ec15", "ec18", "ec20", "ecr25", "tb1", "vio1", "vio2"]),
    ("Liftar & teleskoplastare", ["saxlift", "bomlift", "pelarlift", "skylift", "arbetsplattform", "personlift", "boom lift", "scissor",
                                  "teleskoplastare", "telehandler", "teleskoptruck", "genie", "jlg", "haulotte", "manitou mt", "merlo"]),
    ("Lastbilar med kran & lastväxlare", ["lastväxlare", "kranbil", "krokbil", "hiab", "palfinger", "med kran", "lastbil med kran",
                                          "kranväxlare", "hook lift", "abrollkipper"]),
    ("Betongutrustning", ["betongpump", "betongblandare", "blandarbil", "betongbil", "betongvibrator", "betongstation", "concrete",
                          "mixer truck", "betong"]),
    ("Krossar & sorterverk", ["kross", "sorterverk", "sikt ", "siktverk", "screener", "crusher", "trumsikt", "kompostsikt"]),
    ("Grävmaskiner", ["grävmaskin", "grävare", "bandgrävare", "hjulgrävare", "excavator", "grävlastare", "traktorgrävare",
                      "backhoe", "huddig", "bagger"]),
    ("Hjullastare", ["hjullastare", "lastmaskin", "wheel loader", "radlader"]),
    ("Dumprar", ["dumper", "dumprar", "ramstyrd", "articulated dump", "dump truck", "bandtransportör"]),
    ("Väg & packning", ["vält", "vibroplatta", "markvibrator", "asfalt", "väghyvel", "grader", "compactor",
                        "roller", "paver", "läggare", "vägfräs", "kallfräs"]),
    ("Kranar", ["mobilkran", "tornkran", "byggkran", "crane", "kran "]),
    ("Bussar & specialfordon", ["buss", " bus", "sopbil", "tankbil", "vattenbil", "slamsug", "spolbil", "brandbil", "sopmaskin",
                                "renhållning", "specialfordon", "ambulans"]),
    ("Lastbilar & fordon", ["lastbil", "dragbil", "släp", "trailer", "tippbil", "skåpbil",
                            "pickup", "truck tractor", "semitrailer", "heavy truck",
                            "6x2", "6x4", "8x4", "4x2", "volvo fh", "volvo fm", "scania r", "scania g", "scania p"]),
    ("Truckar & lager", ["gaffeltruck", "motviktstruck", "forklift", "ledstaplare", "skjutstativ", "reach truck", "truck",
                         "terminaltraktor", "påhängstruck", "pallyft", "staplare", "pallställ"]),
    ("Skog", ["skotare", "skördare", "forwarder", "harvester", "skogsmaskin", "skogsvagn", "skogskran", "vedprocessor", "sågverk",
                                                         "mobilt sågverk", "vedmaskin", "flishugg", "kedjesåg"]),
    ("Lantbruk", ["traktor", "tractor", "lantbruk", "tröska", "combine", "balpress", "slåtter", "plog",
                  "harv", "såmaskin", "gödsel", "agriculture", "frontlastare", "bevattning", "spannmål", "spruta"]),
    ("Containrar & bodar", ["container", "byggbod", "manskapsbod", "kontorsbod", "personalvagn", "bodvagn", "modulhus",
                            "boendemodul", "kontorsmodul", "förrådscontainer", "sjöcontainer", "bod "]),
    ("Kraft, el & kompressorer", ["elverk", "generator", "aggregat", "ljusmast", "ljustorn", "kompressor", "compressor",
                                  "transformator", "solcell", "batterilager"]),
    ("Redskap & reservdelar", ["skopa", "skopor", "redskap", "tiltrotator", "rototilt", "hydraulhammare",
                               "spett", "sorteringsgrip", "gaffel", "pallgafflar", "snöblad", "reservdel",
                               "motor", "hydraulpump", "larvband", "band ", "däck", "attachment", "bucket",
                               "breaker", "spare part", "löffel", "reifen", "fäste", "planerskopa", "kabelskopa",
                               "sorteringsskopa", "grip", "klo", "pallgaffel", "reservdelar", "tyre", "tire", "fälg"]),
    ("Verkstad & industri", ["svarv", "fräsmaskin", "cnc", "kantvik", "kantpress", "bockmaskin", "svets", "pelarborr",
                             "industri", "verkstad", "plåtsax", "bandsåg", "fleroperationsmaskin",
                             "slipmaskin", "kapmaskin", "laserskär", "plasmaskär", "vattenskär", "hydraulpress", "excenterpress"]),
]


def rensa(text):
    return (text or "").replace(NBSP, " ").replace(" ", " ")


def tal(s):
    s = re.sub(r"\s", "", rensa(s))
    if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", s):  # "260,000" / "1,000.50" (engelskt format)
        s = s.replace(",", "")
        try:
            return float(s)
        except ValueError:
            return None
    s = s.replace(".", "")
    s = s.replace(",", ".")
    try:
        return float(s)
    except ValueError:
        return None


PRIS_ETIKETTER = (
    r"Ledande bud|Högsta bud|Aktuellt bud|Nuvarande bud|Senaste bud|Leading bid|Highest bid|Current bid|"
    r"Closing bid|Slutbud|Slutpris|Klubbat|Utropspris|Utgångspris|Startpris|Starting price|Fast pris|Köp nu|Buy now|"
    r"Høyeste bud|Høyeste bud|Højeste bud|Højeste bud|Pris|Price"
)


def hitta_pris(text, jsonld=None):
    """Returnerar (belopp, valuta, inkl_moms) där inkl_moms är True/False/None."""
    if jsonld:
        for obj in jsonld:
            offers = obj.get("offers") if isinstance(obj, dict) else None
            if isinstance(offers, list):
                offers = offers[0] if offers else None
            if isinstance(offers, dict) and offers.get("price"):
                try:
                    v = float(str(offers.get("price")).replace(",", "."))
                except ValueError:
                    v = None
                if v:
                    exkl = re.search(r"moms tillkommer|tillkommer moms|exkl\.? moms|exklusive moms|excl\.? vat", rensa(text), re.I)
                    return v, (offers.get("priceCurrency") or "SEK").upper(), (False if exkl else None)
    t = rensa(text)
    monster = re.compile(
        r"(?P<lab>" + PRIS_ETIKETTER + r")(?P<mellan>[^\d]{0,40}?)(?P<n>\d[\d\s.,]{1,12}\d|\d)\s*(?P<val>kr|SEK|:-|,-|EUR|€|GBP|£|NOK|DKK)?"
        r"(?P<efter>[^\n]{0,30})", re.I)
    kandidater = []
    for m in monster.finditer(t):
        v = tal(m.group("n"))
        if v is None or v < 50:
            continue
        omrade = (m.group("lab") + m.group("mellan") + m.group("efter")).lower()
        val = (m.group("val") or "").upper()
        if val in ("€", "EUR"):
            valuta = "EUR"
        elif val in ("£", "GBP"):
            valuta = "GBP"
        elif val in ("NOK", "DKK"):
            valuta = val
        elif val:
            valuta = "SEK"
        elif re.search(r"£|\bgbp\b", omrade):
            valuta = "GBP"
        elif re.search(r"\bdkk\b", omrade):
            valuta = "DKK"
        elif re.search(r"\bnok\b", omrade):
            valuta = "NOK"
        else:
            valuta = "EUR" if re.search(r"\beur\b|€", omrade) else "SEK"
        if re.search(r"exkl|excl|exklusive|ex\.? ?moms|ex vat", omrade):
            moms = False
        elif re.search(r"inkl|incl|inkl\. moms|incl\. vat", omrade):
            moms = True
        else:
            moms = None
        kandidater.append((v, valuta, moms))
    if not kandidater:
        return None, None, None
    # Sajter som skriver "moms tillkommer" någonstans visar priser exklusive moms
    if re.search(r"moms tillkommer|tillkommer moms|\+ ?moms|exkl\.? moms|exklusive moms|excl\.? vat|plus vat|vat will be added", t, re.I):
        kandidater = [(v, val, False if m is None else m) for v, val, m in kandidater]
    # Föredra pris exklusive moms när sidan visar båda
    for k in kandidater:
        if k[2] is False:
            return k
    return kandidater[0]


def hitta_ar(text, titel=""):
    t = rensa(text)
    m = re.search(r"(Årsmodell|Tillverkningsår|Årtal|Modellår|Year of manufacture|Year Model|Year|Baujahr|Årsmod\.?|Tillv\.?år)"
                  r"\D{0,20}?((?:19[5-9]|20[0-3])\d)\b", t, re.I)
    if m:
        return int(m.group(2))
    m = re.search(r"(?<![A-Za-zÅÄÖåäö])År(?![A-Za-zåäö])\s*:?\s*((?:19[5-9]|20[0-3])\d)\b", t)
    if m:
        return int(m.group(1))
    m = re.match(r"\s*((?:19[5-9]|20[0-3])\d)\s", titel or "")
    if m:
        return int(m.group(1))
    m = re.search(r"\b((?:19[5-9]|20[0-3])\d)\s*/\s*[\d ]+\s*h\b", t)
    if m:
        return int(m.group(1))
    m = re.search(r"[-–(]\s*((?:19[89]|20[0-3])\d)\s*\)?\s*$", titel or "")
    if m:
        return int(m.group(1))
    return None


def hitta_timmar(text):
    t = rensa(text)
    m = (re.search(r"(Drifttimmar|Använda timmar|Brugte timer|Brukte timer|Driftstimer|Gångtid|Usage|Hours used|Timräknare|Hour meter|Betriebsstunden|Mätarställning timmar)"
                   r"[^\d\n]{0,20}\n?[^\d\n]{0,10}(\d[\d ,.]{0,9})\s*(h|tim|hrs|timmar)?\b", t, re.I)
         or re.search(r"(Timmar|Tim)\s*:\s*(\d[\d ,.]{0,9})\s*(h)?\b", t))
    if m:
        siffra = m.group(2).strip()
        # "3324,5h" / "1026.00" är decimaltal, "12 500" och "12.500" tusental
        v = decimal(siffra) if re.fullmatch(r"\d+[.,]\d{1,2}", siffra) else tal(re.sub(r"[ ,.]", "", siffra))
        if v is not None and v < 200000:
            return int(v)
    m = re.search(r"\b(?:19|20)\d\d\s*/\s*(\d[\d ]{0,8})\s*h\b", t)
    if m:
        return int(tal(m.group(1)))
    return None


def _manad(s):
    return MANADER.get(s.lower().strip(".")[:9]) or MANADER.get(s.lower()[:3])


def tolka_datum(s, nu=None):
    nu = nu or datetime.now()
    s = rensa(s).strip()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})[ T](\d{1,2})[:.](\d{2})", s)
    if m:
        return datetime(*map(int, m.groups()))
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return datetime(*map(int, m.groups()), 23, 59)
    m = re.search(r"([A-Za-zåäö]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4}),?\s+(\d{1,2}):(\d{2})\s*(AM|PM)?", s, re.I)
    if m and _manad(m.group(1)):
        h = int(m.group(4))
        if m.group(6):
            h = h % 12 + (12 if m.group(6).upper() == "PM" else 0)
        return datetime(int(m.group(3)), _manad(m.group(1)), int(m.group(2)), h, int(m.group(5)))
    m = re.search(r"([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{1,2}):(\d{2})\s*(am|pm)", s, re.I)
    if m and _manad(m.group(1)):
        h = int(m.group(3)) % 12 + (12 if m.group(5).lower() == "pm" else 0)
        dt = datetime(nu.year, _manad(m.group(1)), int(m.group(2)), h, int(m.group(4)))
        return dt.replace(year=nu.year + 1) if dt < nu - timedelta(days=60) else dt
    m = re.search(r"(\d{1,2})\s+([A-Za-zåäö]{3,9})\.?\s*(\d{4})?,?\s*(?:kl\.?\s*)?(\d{1,2})[:.](\d{2})", s, re.I)
    if m and _manad(m.group(2)):
        ar = int(m.group(3)) if m.group(3) else nu.year
        dt = datetime(ar, _manad(m.group(2)), int(m.group(1)), int(m.group(4)), int(m.group(5)))
        if not m.group(3) and dt < nu - timedelta(days=60):
            dt = dt.replace(year=ar + 1)
        return dt
    m = re.search(r"(\d{1,2})\s*(?:d|dagar|days)\b\D{0,6}(\d{1,2})\s*(?:h|tim|timmar|hours)\b\D{0,6}(\d{1,2})\s*m", s, re.I)
    if m:
        d, h, mi = map(int, m.groups())
        return nu + timedelta(days=d, hours=h, minutes=mi)
    m = re.search(r"(idag|i dag|today|imorgon|i morgon|tomorrow)\D{0,6}(\d{1,2})[:.](\d{2})", s, re.I)
    if m:
        dag = nu.date() + timedelta(days=0 if m.group(1).lower() in ("idag", "i dag", "today") else 1)
        return datetime(dag.year, dag.month, dag.day, int(m.group(2)), int(m.group(3)))
    return None


def hitta_sluttid(text, jsonld=None, nu=None):
    if jsonld:
        for obj in jsonld:
            if isinstance(obj, dict):
                offers = obj.get("offers") if isinstance(obj.get("offers"), dict) else {}
                for k in ("endDate", "availabilityEnds", "validThrough", "priceValidUntil"):
                    v = obj.get(k) or offers.get(k)
                    if v:
                        d = tolka_datum(str(v), nu)
                        if d:
                            return d
    t = rensa(text)
    for m in re.finditer(r"(Avslutas|Slutar|Auktionen avslutas|Budgivningen avslutas|Sluttid|Bidding ends|Bidding closed at|"
                         r"Stänger om|Closes in|Closes|Ends in|Ends|Avslut|Stänger|Tid kvar)\s*:?\s*([\s\S]{0,140})", t, re.I):
        d = tolka_datum(m.group(2), nu)
        if d:
            return d
    return None


FEL_ORT = re.compile(r"märkt|digital|frakt|visning|okänd|se bild|enligt|^(Ja|Nej|Yes|No)$", re.I)


def hitta_ort(text):
    t = rensa(text)
    m = re.search(r"\n([A-ZÅÄÖ][a-zåäöé\- ]{1,30}), [A-ZÅÄÖ][A-Za-zåäöÅÄÖ ]{2,30} län\b", t)
    if m:
        return m.group(1).strip()
    m = re.search(r"(LocationIcon|Objektets placering|Utlämningsort|Upphämtningsort|Uppställningsplats|Placering|Is in|Står i|"
                  r"Finns i|Located|Location|Ort|Plats)[ \t]*(?::|\n)\s*([A-ZÅÄÖ][^\n,]{1,40})", t)
    if m:
        ort = m.group(2).strip()
        ort = re.sub(r"\s*(IdIcon|PickUpIcon|\(|Sweden|Sverige|SWE).*$", "", ort).strip(" ,-/")
        if 1 < len(ort) < 40 and not FEL_ORT.search(ort):
            return ort
    m = re.search(r"\b(\d{3}\s?\d{2})\s+([A-ZÅÄÖ][A-Za-zåäöÅÄÖ\-]{2,25})", t)
    if m:
        return m.group(2)
    m = re.search(r"(?:^|\n)(?:DK-|N-)?\d{4}\s+([A-ZÆØÅ][a-zæøåé\-]{2,25})[ \t]*(?:\n|$)", t)  # "2040 Kløfta", "DK-9700 Brønderslev"
    if m:
        return m.group(1)
    return None


def hitta_marke(titel, text=""):
    m = re.search(r"(?:Märke|Fabrikat|Tillverkare|Brand|Make|Hersteller)[ \t]*(?::|\n)\s*([^\n]{2,30})", rensa(text or ""))
    if m:
        titel = f"{titel or ''} {m.group(1)}"
    for kalla, flagga in ((titel or "", re.I), ((text or "")[:600], 0)):
        for mk in MARKEN:
            if flagga == 0 and len(mk) <= 4 and mk not in ("JCB", "MAN", "JLG"):
                continue
            if re.search(r"(?<![A-Za-zåäö])" + re.escape(mk) + r"(?![A-Za-zåäö])", kalla, flagga):
                return "Caterpillar" if mk.lower() == "cat" else ("Develon" if mk == "Develon" else mk)
    return None


def hitta_kategori(titel, text="", brodsmulor=""):
    """Rubriken avgör först, sedan sajtens egen kategori (brödsmulor/"Kategori:"), sist ord som återkommer i texten."""
    t = rensa(text)
    m = re.search(r"(?:Kategori|Category|Typ av maskin|Maskintyp)[ \t]*(?::|\n)\s*([^\n]{2,40})", t)
    egen = (m.group(1) if m else "") + " " + (brodsmulor or "")
    for kalla in ((titel or "").lower(), egen.lower()):
        if not kalla.strip():
            continue
        for namn, ord_ in KATEGORIER:
            for o in ord_:
                if o in " " + kalla:
                    return namn
    # Sista utväg: ett ord måste förekomma minst tre gånger, så att menyer och sidfötter inte styr
    lag = " " + t.lower()
    bast, antal = "Övrigt", 2
    for namn, ord_ in KATEGORIER:
        n = sum(lag.count(o) for o in ord_ if len(o) > 4)
        if n > antal:
            bast, antal = namn, n
    return bast


def hitta_saljtyp(text, sajt_typ):
    t = (text or "").lower()
    if "konkurs" in t:
        return "Konkurs"
    if sajt_typ == "Fast pris" or re.search(r"\b(fast pris|köp nu|buy now)\b", t):
        return "Fast pris"
    return "Auktion"


def hitta_export(text):
    m = re.search(r"Export\s*[:\n]\s*(Yes|Ja|No|Nej|Ej möjlig|Inte möjlig|Möjlig)", rensa(text), re.I)
    if not m:
        return None
    return m.group(1).lower() in ("yes", "ja", "möjlig")


AVGIFT_ETIKETTER = (r"Serviceavgift|Slagavgift|Inropsavgift|Förmedlingsavgift|Klubbavgift|Auktionsavgift|Köparavgift|"
                    r"Köparprovision|Buyer'?s fee|Buyer'?s premium|Bidding fee|Transaction fee|Auksjonsgebyr|Kjøpergebyr|Købergebyr")


def hitta_avgift(text):
    """Köparavgift som annonsen själv anger. Returnerar {"procent", "min", "max", "fast"} (kr exkl. moms) eller None."""
    t = rensa(text)
    for m in re.finditer(r"(?:" + AVGIFT_ETIKETTER + r")([^\n\d]{0,40}\n?[^\n\d]{0,10})(\d[\d ]{0,9}(?:[.,]\d+)?)\s*(%|kr|SEK|:-|,-)([^\n]{0,80})", t, re.I):
        efter = m.group(4)
        if m.group(3) == "%":
            p = tal(m.group(2))
            if p is None or not 0 < p < 40:
                continue
            mn = re.search(r"(?:minst|min\.?|minimum)\s*(\d[\d ]{0,9})", efter, re.I)
            mx = re.search(r"(?:max\.?|högst|maximum)\s*(\d[\d ]{0,9})", efter, re.I)
            return {"procent": p, "min": tal(mn.group(1)) if mn else 0, "max": tal(mx.group(1)) if mx else None, "fast": 0}
        v = tal(m.group(2))
        if v is None or v <= 0:
            continue
        if re.search(r"inkl", m.group(1) + efter[:20], re.I) and not re.search(r"exkl|eks", m.group(1) + efter[:20], re.I):
            v = v / 1.25
        return {"procent": 0, "min": 0, "max": None, "fast": round(v)}
    return None


def ar_annonssida(url, text, har_jsonld_produkt, monster):
    if monster:
        return re.search(monster, url) is not None
    if har_jsonld_produkt:
        return True
    if not re.search(r"\d{4,}", url):
        return False
    t = rensa(text)
    signaler = 0
    if re.search(PRIS_ETIKETTER, t, re.I):
        signaler += 1
    if re.search(r"Årsmodell|Tillverkningsår|Year|Timmar|Drifttimmar|Usage", t, re.I):
        signaler += 1
    if re.search(r"Avslutas|Bidding ends|Closes|Slutar|Lägg bud|Place bid|Bjud", t, re.I):
        signaler += 1
    return signaler >= 2


def decimal(s):
    try:
        return float(rensa(s).strip().replace(" ", "").replace(",", "."))
    except ValueError:
        return None


VIKT_ETIKETTER = (r"Driftvikt|Tjänstevikt|Arbetsvikt|Transportvikt|Totalvikt|Egenvikt|Maskinvikt|Operating weight|"
                  r"Transport weight|Betriebsgewicht|Gewicht|Vikt|Weight|Vægt|Egenvægt|Vekt|Egenvekt")


def hitta_vikt(text):
    """Maskinens vikt i kg (driftvikt/tjänstevikt/vikt). Etiketten måste följas av ':' , '(kg)' eller radbrytning."""
    t = rensa(text)
    # "Tjänstevikt (kg)\n5910" – enheten står i etiketten
    m = re.search(r"(?<![a-zåäöæø])(?:" + VIKT_ETIKETTER + r")\s*\((kg|ton|t)\)\s*[:|]?\s*\n?\s*(\d[\d ,.]{0,8})", t, re.I)
    if m:
        enhet, siffra = m.group(1), m.group(2)
    else:
        m = re.search(r"(?<![a-zåäöæø])(?:" + VIKT_ETIKETTER + r")(?![a-zåäöæø])[ \t]*(?:\([^)\n]{0,15}\))?[ \t]*(?::|\||\n)"
                      r"[^\d\n]{0,12}\n?[^\d\n]{0,8}(\d[\d ,.]{0,8})\s*(kg|ton|t)\b", t, re.I)
        if not m:
            return None
        siffra, enhet = m.group(1), m.group(2)
    enhet = enhet.lower()
    if enhet in ("ton", "t"):
        v = decimal(siffra)
        kg = v * 1000 if v is not None else None
    else:
        v = decimal(siffra) if re.fullmatch(r"\d+[.,]\d{1,2}", siffra.strip()) else tal(re.sub(r"[ ,.]", "", siffra))
        kg = v
    if kg is None:
        return None
    return round(kg) if 20 <= kg <= 200000 else None


def _tal_rad(s):
    s = s.strip()
    if re.fullmatch(r"\d+[.,]\d{1,2}", s):
        return decimal(s)
    return tal(re.sub(r"[ ,.]", "", s))


RIMLIGT = ((0.3, 25), (0.3, 5), (0.3, 6))   # längd, bredd, höjd i meter


def _meter(v, enhet, axel=0):
    enhet = enhet.lower()
    s = v.strip()
    if enhet == "m" and re.fullmatch(r"[0-3][.,]\d{3}", s):
        tal_ = decimal(s)          # "2.350 m"
    else:
        tal_ = _tal_rad(s)
    if tal_ is None:
        return None
    if enhet == "mm":
        m = tal_ / 1000
    elif enhet == "cm":
        m = tal_ / 100
    else:
        m = tal_
        if m > 30:                 # Retrade m.fl. skriver "1700.00 m"/"365.00 m" men menar mm eller cm
            lo, hi = RIMLIGT[axel]
            m = next((x for x in (m / 100, m / 1000) if lo <= x <= hi), m / 1000)
    return round(m, 3) if 0.1 <= m <= 30 else None


MATT_ETIKETTER = (
    r"Transportlängd|Totallängd|Längd|Length|Länge|Længde|Lengde",
    r"Transportbredd|Totalbredd|Bredd|Width|Breite|Bredde",
    r"Transporthöjd|Totalhöjd|Höjd|Height|Höhe|Højde|Høyde",
)
_VAL = r"(\d[\d ,.]{0,7}?)\s*(mm|cm|m)?\b"


def hitta_matt(text):
    """(längd, bredd, höjd) i meter, None där uppgift saknas."""
    t = rensa(text)
    ut, etikettenhet = [], []
    for axel, etiketter in enumerate(MATT_ETIKETTER):
        varde, fran_etikett = None, None
        # "Längd (mm)\n4900", "Bredd mm: 2000", "Längd (m)\n480cm" – enhet i etiketten, ev. egen enhet efter talet
        m = re.search(r"(?<![a-zåäöæø])(?:" + etiketter + r")\s*(?:\((mm|cm|m)\)|(mm|cm|m)(?=\s*:))\s*[:|]?[ \t]*\n?[ \t]*"
                      + _VAL, t, re.I)
        if m:
            fran_etikett = (m.group(1) or m.group(2)).lower()
            enhet = (m.group(4) or fran_etikett).lower()
            varde = _meter(m.group(3), enhet, axel)
            if m.group(4):
                fran_etikett = None
            else:
                fran_etikett = (fran_etikett, _tal_rad(m.group(3)))
        if varde is None:
            fran_etikett = None
            m = re.search(r"(?<![a-zåäöæø])(?:" + etiketter + r")(?![a-zåäöæø])[^\d\n]{0,25}\n?[^\d\n]{0,8}(\d[\d ,.]{0,7})\s*(mm|cm|m)\b", t, re.I)
            if m:
                varde = _meter(m.group(1), m.group(2), axel)
        ut.append(varde)
        etikettenhet.append(fran_etikett)
    # Registerdata där "(mm)" egentligen är cm, t.ex. "Längd (mm): 405" för en personbil
    mm = [e for e in etikettenhet if e and e[0] == "mm" and e[1]]
    if mm and all(100 <= e[1] < 1000 for e in mm) and len(mm) >= 2:
        ut = [round(e[1] / 100, 3) if e and e[0] == "mm" and e[1] else v for v, e in zip(ut, etikettenhet)]
    # Mascus: "Transportmått (LxBxH)\n16.5. 3.0. 3.4 m"
    if None in ut:
        m = re.search(r"Transportmått\s*\(LxBxH\)\s*\n?\s*(\d+(?:[.,]\d+)?)[.,]?\s+(\d+(?:[.,]\d+)?)[.,]?\s+(\d+(?:[.,]\d+)?)\s*(mm|cm|m)\b", t, re.I)
        if m:
            trio = [_meter(m.group(i + 1), m.group(4), i) for i in range(3)]
            ut = [a if a is not None else b for a, b in zip(ut, trio)]
    # "Mått: 4900x2490x2600 mm"
    if None in ut:
        m = re.search(r"(?:Mått|Dimensions?|Mål|LxBxH|L×B×H|LxWxH)[^\d\n]{0,20}(\d[\d,.]{0,6})\s*[x×*]\s*(\d[\d,.]{0,6})\s*[x×*]\s*(\d[\d,.]{0,6})\s*(mm|cm|m)\b", t, re.I)
        if m:
            trio = [_meter(m.group(i + 1), m.group(4), i) for i in range(3)]
            ut = [a if a is not None else b for a, b in zip(ut, trio)]
    return tuple(ut)


def hitta_valuta(text):
    """Valuta som sajten anger för hela sidan, t.ex. Retrades "Alla belopp är i DKK"."""
    m = re.search(r"(?:Alla belopp är i|All amounts are in|Valuta:?)\s*(SEK|DKK|NOK|EUR|GBP)", rensa(text), re.I)
    return m.group(1).upper() if m else None


def ar_avslutad(text):
    return re.search(r"Slutpris\s*:|Auktionen är avslutad|Denna auktion har avslutats|Auction (has )?ended|Sold for", rensa(text), re.I) is not None


def ar_robotsparr(text):
    return re.search(r"Utför säkerhetsverifiering|Verifying you are human|Just a moment\.\.\.|Checking your browser|"
                     r"verifierar att du inte är någon robot|Attention Required|Access Denied|Request blocked|403 Forbidden|"
                     r"You don't have permission to access|Pardon Our Interruption", rensa(text)[:2000], re.I) is not None


def hitta_reservationspris(text):
    """'inget', 'uppnatt', 'ej_uppnatt' eller None."""
    t = rensa(text)
    if re.search(r"Inget reservationspris|Utan reservationspris|Inget res\.?pris|No reserve", t, re.I):
        return "inget"
    if re.search(r"Reservationspris(et)?[:\s]*\(?\s*(ej|inte) uppn|Reservation price is not reached|Reserve not met", t, re.I):
        return "ej_uppnatt"
    if re.search(r"Reservationspris(et)?[:\s]*\(?\s*uppn[åa]|Reservation price (is )?reached|Reserve met", t, re.I):
        return "uppnatt"
    return None


FLAGGOR = {
    "ac": r"luftkonditionering|klimatanläggning|klimatanlägg|\bAC\b|A/C|air ?con|klimat ?anl|aircondition|ECC",
    "redskap": r"med skop|med redskap|redskap ingår|skopor ingår|tiltrotator|rototilt|engcon|steelwrist|med tillbehör|inkl\.? skop|flera skopor",
    "ce": r"CE-märk|CE märk|CE mark(?!.{0,10}not found)|CE-certifi",
    "servicebok": r"servicebok|servicehistorik|servicejournal|service history|servad hos|serviceprotokoll|fullservad",
    "regbevis": r"registreringsbevis|reg\.? ?bevis|registration document|reg\.nr|regnr",
    "vinter": r"snöblad|snöplog|vikplog|dubbdäck|sandspridare|saltspridare|snöslunga|vinterdäck|plogblad",
    "hogerstyrd": r"högerstyrd|right[- ]hand drive|\bRHD\b",
}


def hitta_flaggor(text):
    t = rensa(text)
    return [namn for namn, monster in FLAGGOR.items() if re.search(monster, t, re.I)]


def justera_kategori(kategori, vikt_kg):
    """Grävmaskiner och lastare under 6 ton räknas som kompaktmaskiner."""
    if kategori in ("Grävmaskiner", "Hjullastare") and vikt_kg and vikt_kg < 6000:
        return "Kompaktmaskiner"
    return kategori
