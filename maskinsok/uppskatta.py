"""Uppskattade mått och vikt när annonsen saknar dem.

1. Med Anthropic-nyckel: Claude söker tillverkarens data på webben (verktyget web_search) och anger källa.
2. Utan nyckel, eller om sökningen inte ger något: schablon per kategori och viktklass.
Uppskattningar sparas i en egen tabell och skrivs aldrig över av en ny hämtning.
"""
import json
import re
import urllib.request
from datetime import datetime

import databas

# Typiska transportmått (längd, bredd, höjd i m, vikt i kg) per kategori och viktklass (övre gräns i kg).
SCHABLON = {
    "Kompaktmaskiner": [(1800, (3.6, 1.0, 2.3, 1600)), (3500, (4.4, 1.5, 2.5, 2900)), (6000, (5.5, 1.9, 2.6, 5200))],
    "Grävmaskiner": [(10000, (6.3, 2.3, 2.7, 8500)), (16000, (7.6, 2.5, 2.9, 14000)), (25000, (9.5, 2.8, 3.0, 21000)),
                     (999999, (11.2, 3.2, 3.3, 32000))],
    "Hjullastare": [(6000, (5.0, 1.8, 2.6, 4800)), (12000, (6.5, 2.4, 3.0, 9500)), (20000, (7.9, 2.7, 3.4, 16000)),
                    (999999, (9.0, 3.0, 3.6, 25000))],
    "Dumprar": [(4000, (3.6, 1.6, 2.3, 2500)), (15000, (6.0, 2.3, 3.0, 9000)), (999999, (10.2, 2.9, 3.5, 23000))],
    "Väg & packning": [(2500, (2.6, 1.0, 2.5, 1500)), (8000, (4.5, 1.8, 2.8, 4500)), (999999, (5.9, 2.3, 3.0, 11000))],
    "Liftar & teleskoplastare": [(4000, (2.5, 1.2, 2.3, 2500)), (999999, (4.8, 2.3, 2.5, 8000))],
    "Truckar & lager": [(5000, (3.6, 1.2, 2.2, 3800)), (999999, (5.0, 2.2, 3.0, 9000))],
    "Lastbilar & fordon": [(3500, (5.5, 2.0, 2.5, 2600)), (999999, (8.5, 2.55, 3.4, 12000))],
    "Lastbilar med kran & lastväxlare": [(999999, (9.0, 2.55, 3.6, 18000))],
    "Bussar & specialfordon": [(999999, (12.0, 2.55, 3.3, 12500))],
    "Kranar": [(999999, (10.0, 2.55, 3.5, 22000))],
    "Krossar & sorterverk": [(999999, (14.0, 3.0, 3.4, 28000))],
    "Betongutrustning": [(999999, (4.0, 2.0, 2.5, 3000))],
    "Skog": [(999999, (9.5, 2.8, 3.8, 15000))],
    "Lantbruk": [(3000, (3.2, 1.6, 2.4, 2000)), (999999, (4.5, 2.3, 3.0, 6000))],
    "Containrar & bodar": [(999999, (6.06, 2.44, 2.59, 2300))],
    "Kraft el & kompressorer": [(1500, (3.0, 1.4, 1.5, 900)), (999999, (3.8, 1.5, 2.1, 3000))],
    "Redskap & reservdelar": [(999999, (1.6, 1.2, 1.0, 400))],
    "Verkstad & industri": [(999999, (2.0, 1.2, 1.8, 1500))],
}
STANDARD = (4.0, 2.0, 2.4, 3000)


def schablon(a):
    lista = SCHABLON.get(a.get("kategori") or "", [])
    vikt = a.get("vikt_kg")
    if not vikt:
        m = re.search(r"(\d+(?:[.,]\d)?)\s*(?:ton|t)\b", a.get("titel") or "", re.I)
        vikt = float(m.group(1).replace(",", ".")) * 1000 if m else None
    if a.get("kategori") in ("Grävmaskiner", "Hjullastare"):
        lista = SCHABLON["Kompaktmaskiner"] + lista
    if not lista:
        val = STANDARD
    elif not vikt and a.get("langd_m"):  # Längden från annonsen avgör storleksklassen
        val = min((v for _, v in lista), key=lambda v: abs(v[0] - a["langd_m"]))
    elif vikt:
        val = next((v for grans, v in lista if vikt <= grans), lista[-1][1])
    else:
        val = lista[(len(lista) - 1) // 2][1]
    return {"langd_m": val[0], "bredd_m": val[1], "hojd_m": val[2], "vikt_kg": vikt or val[3], "metod": "schablon",
            "kalla": f"Schablon för {a.get('kategori') or 'okänd kategori'}" + (f" ({round(vikt)} kg)" if vikt else ""),
            "url": None, "motiv": "Typiska transportmått för kategorin – kontrollera före bokning."}


def _anrop(nyckel, kropp):
    req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(kropp).encode(), headers={
        "x-api-key": nyckel, "anthropic-version": "2023-06-01", "content-type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())


def webbsok(a, inst):
    nyckel = (inst.get("anthropic_api_nyckel") or "").strip()
    if not nyckel:
        return None
    kanda = {k: a.get(k) for k in ("langd_m", "bredd_m", "hojd_m", "vikt_kg") if a.get(k)}
    fraga = (
        "Ta reda på transportmått och vikt för den här begagnade maskinen så att den kan planeras in i en container. "
        "Sök efter tillverkarens datablad eller en pålitlig specifikationssida för exakt modell (och närmaste generation om "
        "exakt saknas). Ange transportlängd, transportbredd och transporthöjd i meter och drift-/transportvikt i kg.\n\n"
        f"Titel: {a.get('titel')}\nMärke: {a.get('marke') or '-'}\nKategori: {a.get('kategori') or '-'}\n"
        f"Årsmodell: {a.get('ar') or '-'}\nRedan kända uppgifter från annonsen: {json.dumps(kanda) if kanda else 'inga'}\n"
        f"Utdrag ur annonsen: {(a.get('text') or '')[:1500]}\n\n"
        "Svara till sist ENDAST med en JSON-rad: {\"langd_m\": 4.8, \"bredd_m\": 1.7, \"hojd_m\": 2.5, \"vikt_kg\": 3800, "
        "\"kalla\": \"sajtens namn\", \"url\": \"https://...\", \"motiv\": \"kort förklaring på svenska, t.ex. vilken modell värdena gäller\"}. "
        "Sätt null för det du inte hittar. Hitta inte på siffror."
    )
    meddelanden = [{"role": "user", "content": fraga}]
    kropp = {"model": inst.get("ai_modell", "claude-haiku-5-5"), "max_tokens": 2000,
             "tools": [{"type": "web_search_20250305", "name": "web_search", "max_uses": 3}], "messages": meddelanden}
    svar = _anrop(nyckel, kropp)
    for _ in range(2):  # Långa sökningar kan pausas och måste då fortsättas
        if svar.get("stop_reason") != "pause_turn":
            break
        meddelanden.append({"role": "assistant", "content": svar["content"]})
        svar = _anrop(nyckel, kropp)
    txt = "".join(b.get("text", "") for b in svar.get("content", []) if b.get("type") == "text")
    traffar = re.findall(r"\{[^{}]*\"langd_m\"[^{}]*\}", txt, re.S)
    if not traffar:
        return None
    d = json.loads(traffar[-1])
    citat = [c.get("url") for b in svar.get("content", []) for c in (b.get("citations") or []) if c.get("url")]
    ut = {"metod": "webb", "kalla": (d.get("kalla") or "Webbsökning")[:120], "url": d.get("url") or (citat[0] if citat else None),
          "motiv": (d.get("motiv") or "")[:300]}
    for k, lo, hi in (("langd_m", 0.2, 30), ("bredd_m", 0.2, 6), ("hojd_m", 0.2, 6), ("vikt_kg", 10, 200000)):
        try:
            v = float(d.get(k)) if d.get(k) is not None else None
        except (TypeError, ValueError):
            v = None
        ut[k] = v if v is not None and lo <= v <= hi else None
    if not any(ut[k] for k in ("langd_m", "bredd_m", "hojd_m")):
        return None
    return ut


def uppskatta(id_, inst, tvinga=False):
    """Returnerar uppskattningen för annonsen; söker bara om den saknas (eller tvinga=True)."""
    if not tvinga:
        gammal = databas.uppskattning(id_)
        if gammal and (gammal["metod"] == "webb" or not (inst.get("anthropic_api_nyckel") or "").strip()):
            return gammal
    a = databas.annons_detalj(id_)
    if not a:
        return None
    fel = None
    try:
        u = webbsok(a, inst)
    except Exception as e:  # Nätverk, fel nyckel m.m. – falla tillbaka på schablon
        u, fel = None, str(e)[:200]
    s = schablon(a)
    if u:
        for k in ("langd_m", "bredd_m", "hojd_m", "vikt_kg"):  # Fyll luckor med schablon
            if u.get(k) is None:
                u[k] = s[k]
    else:
        u = s
        if fel:
            u["motiv"] += f" (Webbsökningen misslyckades: {fel})"
        elif (inst.get("anthropic_api_nyckel") or "").strip():
            u["motiv"] += " (Webbsökningen hittade inga säkra uppgifter.)"
    u["tid"] = datetime.now().isoformat(timespec="minutes")
    databas.spara_uppskattning(id_, u)
    return databas.uppskattning(id_)
