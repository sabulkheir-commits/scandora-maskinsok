"""Hämtar annonser från sajterna med en riktig webbläsare (Playwright/Chromium).

Respekterar robots.txt, besöker en sida i taget per flik och sparar allt i maskiner.db.
"""
import asyncio
import hashlib
import json
import math
import re
import time
import urllib.parse
import urllib.request
import urllib.robotparser
from datetime import datetime

import databas
import tolkning

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ScandoraMaskinsok/1.0"
VARBERG = (57.1057, 12.2502)
GOTEBORG = (57.7089, 11.9746)

STATUS = {"kor": False, "sajt": "", "meddelande": "Ingen hämtning har körts än.", "start": None, "klar": None}

UTDRAG_JS = r"""
() => {
  const meta = (n) => (document.querySelector(`meta[property="${n}"]`) || document.querySelector(`meta[name="${n}"]`) || {}).content || "";
  const ld = [];
  document.querySelectorAll('script[type="application/ld+json"]').forEach(s => {
    try { const j = JSON.parse(s.textContent); (Array.isArray(j) ? j : (j['@graph'] || [j])).forEach(x => ld.push(x)); } catch (e) {}
  });
  let bild = meta("og:image");
  if (!bild) {
    let bast = null, yta = 0;
    document.querySelectorAll("img").forEach(i => { const a = (i.naturalWidth || i.width) * (i.naturalHeight || i.height);
      if (a > yta && !/logo|icon|sprite/i.test(i.src)) { yta = a; bast = i.currentSrc || i.src; } });
    bild = bast || "";
  }
  const bilder = [];
  if (bild) bilder.push(bild);
  document.querySelectorAll("img").forEach(i => {
    const w = i.naturalWidth || i.width, h = i.naturalHeight || i.height, src = i.currentSrc || i.src;
    if (src && w >= 300 && h >= 200 && !/logo|icon|sprite|avatar|flag/i.test(src) && !bilder.includes(src)) bilder.push(src);
  });
  const h1 = (document.querySelector("h1") || {}).innerText || "";
  const lankar = [];
  document.querySelectorAll("a[href]").forEach(a => {
    const kort = a.closest('article, li, [class*="card"], [class*="Card"], [class*="item"], [class*="Item"]');
    lankar.push({href: a.href, harBild: !!a.querySelector("img"), text: (a.innerText || "").trim().slice(0, 120),
                 kort: kort ? (kort.innerText || "").slice(0, 300) : ""});
  });
  const smulor = [];
  ld.forEach(x => { if (x && x["@type"] === "BreadcrumbList" && Array.isArray(x.itemListElement))
    x.itemListElement.forEach(e => smulor.push(e.name || (e.item && e.item.name) || "")); });
  document.querySelectorAll('nav[aria-label*="read"] a, [class*="breadcrumb"] a, [class*="Breadcrumb"] a').forEach(a => smulor.push(a.innerText));
  let extra = "";
  const kvd = document.documentElement.innerHTML.match(/"biddingFeeCorporate"\s*:\s*"?([\d.]+)/);
  if (kvd) extra += "\nKöparavgift: " + Math.round(parseFloat(kvd[1])) + " kr exkl. moms";
  return {titel: (h1 || meta("og:title") || document.title || "").trim(), bild, bilder: bilder.slice(0, 20), ld, smulor: smulor.join(" / "),
          text: ((document.body ? document.body.innerText : "").slice(0, 25000) + extra), lankar};
}
"""


def km(a, b):
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    d = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(d))


def geokoda(ort, epost):
    if not ort:
        return None
    sparad = databas.plats(ort)
    if sparad:
        return sparad
    q = urllib.parse.urlencode({"q": ort + ", Sverige", "format": "json", "limit": 1, "countrycodes": "se", "email": epost})
    try:
        req = urllib.request.Request("https://nominatim.openstreetmap.org/search?" + q, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read())
        time.sleep(1.1)  # Nominatim tillåter högst ett anrop per sekund
        if data:
            lat, lon = float(data[0]["lat"]), float(data[0]["lon"])
            databas.spara_plats(ort, lat, lon)
            return lat, lon
    except Exception:
        pass
    return None


class Robotar:
    def __init__(self):
        self.cache = {}

    def tillats(self, url):
        p = urllib.parse.urlparse(url)
        bas = f"{p.scheme}://{p.netloc}"
        if bas not in self.cache:
            rp = urllib.robotparser.RobotFileParser()
            try:
                req = urllib.request.Request(bas + "/robots.txt", headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=10) as r:
                    rp.parse(r.read().decode("utf-8", "ignore").splitlines())
            except Exception:
                rp = None  # robots.txt saknas: tillåtet
            self.cache[bas] = rp
        rp = self.cache[bas]
        return True if rp is None else rp.can_fetch(UA, url)


def samma_sajt(a, b):
    na = urllib.parse.urlparse(a).netloc.replace("www.", "")
    nb = urllib.parse.urlparse(b).netloc.replace("www.", "")
    return na == nb or na.endswith("." + nb) or nb.endswith("." + na)


NAV_ORD = re.compile(r"login|logga|konto|account|kontakt|contact|villkor|terms|cookie|privacy|integritet|om-oss|about|"
                     r"faq|hjalp|help|press|jobb|career|salj|sell|mailto:|tel:|facebook|instagram|linkedin|youtube", re.I)
SIDNR = re.compile(r"([?&](page|sida|p)=\d+|/page/\d+|/sida/\d+)", re.I)


def berakna(annons, sajt, inst):
    if annons.get("pris"):
        pris = annons["pris"]
        kurs = {"EUR": inst.get("eur_till_sek", 11), "DKK": inst.get("dkk_till_sek", 1.47), "NOK": inst.get("nok_till_sek", 0.95),
                "GBP": inst.get("gbp_till_sek", 13.2), "USD": inst.get("usd_till_sek", 9.7)}
        if annons.get("valuta") in kurs:
            pris *= kurs[annons["valuta"]]
            # Avgift som annonsen anger i utländsk valuta räknas om till kronor
            if annons.get("avgift"):
                g = json.loads(annons["avgift"])
                for k in ("fast", "min", "max"):
                    if g.get(k):
                        g[k] = round(g[k] * kurs[annons["valuta"]])
                annons["avgift"] = json.dumps(g)
        if annons.get("pris_inkl_moms") is True or (annons.get("pris_inkl_moms") is None and sajt.get("pris_inkl_moms_standard")):
            pris = pris / 1.25
        annons["pris_sek_exkl"] = round(pris)


async def hamta_sajt(browser, sajt, inst, robotar):
    namn = sajt["namn"]
    monster = sajt.get("annons_monster") or ""
    maste = sajt.get("maste_innehalla")
    lista_monster = sajt.get("lista_monster") or ""
    kort_maste = sajt.get("kort_maste_innehalla") or ""
    max_annonser = inst["max_annonser_per_sajt"]
    max_sidor = inst["max_sidor_per_sajt"]
    ko = [(u, 0) for u in sajt["start"]]
    sedda, hittade, blockerade, fel, robotsparr = set(), 0, 0, 0, 0
    diagnos = ""
    kontext = await browser.new_context(user_agent=UA, locale="sv-SE")
    sida = await kontext.new_page()
    besokta = 0
    try:
        while ko and besokta < max_sidor and hittade < max_annonser:
            url, djup = ko.pop(0)
            url = url.split("#")[0]
            if url in sedda:
                continue
            sedda.add(url)
            if not robotar.tillats(url):
                blockerade += 1
                continue
            STATUS["meddelande"] = f"{namn}: läser sida {besokta + 1} ({hittade} annonser hittade)"
            try:
                await sida.goto(url, wait_until="domcontentloaded", timeout=45000)
                try:
                    await sida.wait_for_load_state("networkidle", timeout=8000)
                except Exception:
                    pass
                if sajt.get("vanta_pa") and djup == 0:
                    # Listor som byggs upp med JavaScript: vänta på annonslänkarna och skrolla ner en gång
                    try:
                        await sida.wait_for_selector(sajt["vanta_pa"], timeout=15000)
                    except Exception:
                        pass
                    await sida.evaluate("window.scrollTo(0, document.body.scrollHeight)")
                    await sida.wait_for_timeout(1500)
                d = await sida.evaluate(UTDRAG_JS)
                if sajt.get("md_version") and re.search(monster or r"$^", url):
                    # Budi har en textversion av varje annons med bud och serviceavgift
                    d["text"] += "\n" + await sida.evaluate(
                        "fetch(location.pathname + '.md').then(r => r.ok ? r.text() : '').catch(() => '')")
            except Exception:
                fel += 1
                continue
            besokta += 1
            if tolkning.ar_robotsparr(d["text"]):
                robotsparr += 1
                if robotsparr >= 3 and not hittade:
                    break
                continue
            har_produkt = any(isinstance(x, dict) and str(x.get("@type", "")).lower() in ("product", "vehicle", "offer")
                              for x in d["ld"])
            if djup > 0 or monster:
                if tolkning.ar_annonssida(url, d["text"], har_produkt, monster) and djup > 0:
                    if maste and not re.search(maste, d["text"], re.I):
                        continue
                    if spara(url, d, sajt, inst):
                        hittade += 1
                    continue
            # Listsida: köa annonslänkar, undersidor och nästa sida
            if djup == 0 and monster and not any(re.search(monster, l["href"]) for l in d["lankar"]) and not diagnos:
                # Sparas i sajtstatus så att man ser vad programmet fick se
                diagnos = f"Startsidan {url[:80]} gav inga annonslänkar ({len(d['lankar'])} länkar totalt). Sidan visade: " \
                          + re.sub(r"\s+", " ", d["text"])[:160]
            for l in d["lankar"]:
                h = l["href"].split("#")[0]
                if not h.startswith("http") or not samma_sajt(h, url) or h in sedda or NAV_ORD.search(h):
                    continue
                samma_lista = urllib.parse.urlparse(h).path.rstrip("/") == urllib.parse.urlparse(url).path.rstrip("/")
                if monster:
                    if re.search(monster, h):
                        if kort_maste and l.get("kort") and not re.search(kort_maste, l["kort"], re.I):
                            continue
                        ko.insert(0, (h, djup + 1))
                    elif lista_monster and re.search(lista_monster, h) and djup < 2:
                        ko.append((h, djup))
                    elif SIDNR.search(h) and samma_lista and djup < 3:
                        ko.append((h, djup))
                else:
                    if re.search(r"\d{4,}", h) and (l["harBild"] or len(l["text"]) > 15) and djup < 2:
                        ko.insert(0, (h, djup + 1))
                    elif SIDNR.search(h) and djup < 2:
                        ko.append((h, djup))
        meddelande = f"{hittade} annonser från {besokta} sidor"
        if blockerade:
            meddelande += f", {blockerade} sidor stoppade av sajtens robots.txt"
        if fel:
            meddelande += f", {fel} sidor gick inte att läsa"
        if robotsparr:
            meddelande += f", {robotsparr} sidor stoppades av sajtens robotskydd"
        if not hittade and diagnos:
            meddelande += ". " + diagnos
        status = "OK" if hittade else ("Blockerad" if (blockerade and not besokta) or robotsparr else "Inga annonser")
    except Exception as e:  # Sajten får inte stoppa övriga
        status, meddelande = "Fel", str(e)[:200]
    finally:
        await kontext.close()
    databas.logga(sajt["id"], datetime.now().isoformat(timespec="seconds"), status, hittade, meddelande)


def spara(url, d, sajt, inst):
    text = d["text"]
    titel = d["titel"][:200]
    if not titel:
        return False
    pris, valuta, moms = tolkning.hitta_pris(text, d["ld"])
    sidvaluta = tolkning.hitta_valuta(text) or sajt.get("valuta")
    if pris is not None and sidvaluta and valuta == "SEK":
        valuta = sidvaluta
    if sajt.get("ignorera_pris_om") and re.search(sajt["ignorera_pris_om"], text, re.I):
        pris = None  # T.ex. förhandsbud före en liveauktion – inte ett marknadspris
    if sajt.get("pris_exkl_moms"):  # T.ex. Auktionshuset: budet visas exkl. moms och salär
        moms = False
    slut = tolkning.hitta_sluttid(text, d["ld"])
    ar = tolkning.hitta_ar(text, titel)
    kategori = tolkning.hitta_kategori(titel, text, d.get("smulor", ""))
    marke = tolkning.hitta_marke(titel, text)
    # Blandade sajter: spara bara sådant som ser ut som maskiner, fordon eller delar
    if sajt.get("bara_maskiner") and kategori == "Övrigt" and not marke:
        return False
    nu = datetime.now().isoformat(timespec="seconds")
    annons = {
        "id": hashlib.sha1(url.encode()).hexdigest()[:16], "sajt": sajt["id"], "sajt_namn": sajt["namn"], "url": url,
        "titel": titel, "bild": d["bild"], "pris": pris, "valuta": valuta, "pris_inkl_moms": moms,
        "ar": ar, "ar_kalla": "annons" if ar else None,
        "timmar": tolkning.hitta_timmar(text), "sluttid": slut.isoformat(timespec="minutes") if slut else None,
        "ort": tolkning.hitta_ort(text), "marke": marke,
        "kategori": kategori, "saljtyp": tolkning.hitta_saljtyp(text, sajt.get("typ")),
        "export_ok": tolkning.hitta_export(text), "avgift": json.dumps(tolkning.hitta_avgift(text)) if tolkning.hitta_avgift(text) else None, "forst_sedd": nu, "senast_sedd": nu,
        "status": "avslutad" if (slut and slut < datetime.now()) or tolkning.ar_avslutad(text) else "aktiv", "text": text[:8000],
        "bilder": json.dumps(d.get("bilder") or []), "vikt_kg": tolkning.hitta_vikt(text),
    }
    annons["langd_m"], annons["bredd_m"], annons["hojd_m"] = tolkning.hitta_matt(text)
    annons["kategori"] = tolkning.justera_kategori(annons["kategori"], annons.get("vikt_kg"))
    annons["res_status"] = tolkning.hitta_reservationspris(text)
    annons["flaggor"] = json.dumps(tolkning.hitta_flaggor(text))
    berakna(annons, sajt, inst)
    databas.spara_annons(annons)
    return True


def berika_platser(inst):
    STATUS["meddelande"] = "Räknar avstånd från Varberg …"
    for a in databas.alla_annonser():
        if a.get("ort") and a.get("lat") is None:
            p = geokoda(a["ort"], inst.get("nominatim_epost", ""))
            if p:
                databas.uppdatera(a["id"], lat=p[0], lon=p[1], km_varberg=round(km(VARBERG, p) * 1.3),
                                  km_goteborg=round(km(GOTEBORG, p) * 1.3))


def ai_arsmodell(inst):
    nyckel = (inst.get("anthropic_api_nyckel") or "").strip()
    saknas = databas.annonser_utan_ar()
    if not nyckel or not saknas:
        return
    STATUS["meddelande"] = f"Claude uppskattar årsmodell för {len(saknas)} annonser …"
    for i in range(0, len(saknas), 15):
        grupp = saknas[i:i + 15]
        rader = "\n".join(f'{a["id"]}: {a["titel"]} | {a.get("marke") or ""} | {(a.get("text") or "")[:400].replace(chr(10), " ")}'
                          for a in grupp)
        fraga = ("Du hjälper ett exportföretag att uppskatta tillverkningsår för begagnade maskiner. För varje rad, "
                 "uppskatta tillverkningsåret utifrån modellbeteckning, generation, motor- och utsläppsklass (t.ex. Stage V, Tier 4) "
                 "och övrig text. Svara ENDAST med JSON: {\"<id>\": {\"ar\": 2014, \"lag\": 2012, \"hog\": 2016, \"motiv\": \"kort motivering på svenska\"}}. "
                 "Om det inte går att uppskatta, sätt ar till null.\n\n" + rader)
        kropp = json.dumps({"model": inst.get("ai_modell", "claude-haiku-5-5"), "max_tokens": 2000,
                            "messages": [{"role": "user", "content": fraga}]}).encode()
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=kropp, headers={
            "x-api-key": nyckel, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                svar = json.loads(r.read())
            txt = "".join(b.get("text", "") for b in svar.get("content", []))
            m = re.search(r"\{.*\}", txt, re.S)
            data = json.loads(m.group(0)) if m else {}
            for id_, v in data.items():
                if isinstance(v, dict) and v.get("ar"):
                    databas.uppdatera(id_, ar=int(v["ar"]), ar_kalla="ai", ar_ai_lag=v.get("lag"), ar_ai_hog=v.get("hog"),
                                      ar_ai_motiv=(v.get("motiv") or "")[:300])
        except Exception as e:
            STATUS["meddelande"] = f"AI-uppskattningen misslyckades: {e}"
            return


async def starta_webblasare(pw):
    """Playwrights Chromium i första hand, annars Edge eller Chrome som redan finns på datorn."""
    fel = []
    for kanal in (None, "msedge", "chrome"):
        try:
            return await pw.chromium.launch(headless=True, channel=kanal) if kanal else await pw.chromium.launch(headless=True)
        except Exception as e:
            fel.append(f"{kanal or 'chromium'}: {str(e).splitlines()[0]}")
    raise RuntimeError("Ingen webbläsare kunde startas. " + " | ".join(fel))


async def kor_allt(config):
    from playwright.async_api import async_playwright
    inst = config["installningar"]
    robotar = Robotar()
    STATUS.update(kor=True, start=datetime.now().isoformat(timespec="seconds"), klar=None)
    try:
        async with async_playwright() as pw:
            browser = await starta_webblasare(pw)
            sajter = [s for s in config["sajter"] if s.get("aktiv", True)]
            sem = asyncio.Semaphore(inst.get("samtidiga_flikar", 3))

            async def en(s):
                async with sem:
                    STATUS["sajt"] = s["namn"]
                    await hamta_sajt(browser, s, inst, robotar)

            await asyncio.gather(*(en(s) for s in sajter))
            try:
                import konkurs
                STATUS["sajt"] = "Konkursanbud"
                await konkurs.kor_konkurs(browser, config, robotar, STATUS)
            except Exception as e:  # Konkursbevakningen får inte stoppa maskinhämtningen
                STATUS["meddelande"] = f"Konkursbevakningen misslyckades: {e}"
            await browser.close()
        databas.markera_avslutade(datetime.now().isoformat(timespec="minutes"))
        await asyncio.to_thread(berika_platser, inst)
        await asyncio.to_thread(ai_arsmodell, inst)
        STATUS["meddelande"] = "Klart."
    except Exception as e:
        STATUS["meddelande"] = f"Hämtningen avbröts: {e}"
    finally:
        STATUS.update(kor=False, klar=datetime.now().isoformat(timespec="seconds"))
