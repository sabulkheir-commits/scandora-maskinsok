"""Bevakning av konkursanbud: konkursförvaltare och advokatbyråer som listar försäljningar från konkursbon.

Hämtar varje källas listsida, plockar ut länkar till försäljningar (sidor eller anbudsunderlag i PDF),
läser nya sidor för att hitta sista anbudsdag och vad som säljs, och aviserar nya träffar.
"""
import asyncio
import hashlib
import re
import urllib.parse
from datetime import datetime

import databas

NYCKELORD = re.compile(r"konkurs|anbud|till salu|till-salu|försäljning|forsaljning|utförsäljning|utforsaljning|varulager|"
                       r"rörelse|tillgångar|nätauktion|natauktion|överlåtes|overlates", re.I)
UTESLUT = re.compile(r"medarbetare|kontakt|om-oss|about|karriar|career|cookie|integritet|privacy|personuppgift|villkor|"
                     r"/category/|/tag/|/page/|kompetens|rattsomraden|verksamhetsomraden|expertis|/tjanster|guider|"
                     r"mailto:|tel:|facebook|linkedin|instagram|twitter|youtube|tender-document|english|#$|/(anbud|konkursanbud|nyheter|aktuellt|forsaljning|forsaljningar|uppdrag)/?$", re.I)
STRIKT = re.compile(r"konkurs|anbud|till salu|utförsäljning|utforsaljning|varulager|överlåtes|overlates|nätauktion|natauktion", re.I)
SALD = re.compile(r"\[?\s*(såld|sålt|sålda|sold)\s*\]?", re.I)
GENERISK_TEXT = re.compile(r"^(läs mer|las mer|mer info|read more|här|klicka här|anbudsunderlag|prospekt|bilder?|"
                           r"\d{4}|årsredovisning.*|english version)$", re.I)

TYPER = [
    ("Varulager", r"varulager|lager(?!lokal)|partier?\b|restlager|sortiment|butik|e-handel|ehandel|webbutik"),
    ("Maskiner", r"maskin|verktyg|inventarier|truck|grävmaskin|lastare|kran|verkstad|produktion|utrustning"),
    ("Fordon", r"fordon|lastbil|personbil|bilar\b|släp|traktor|bil(handel|firma)|åkeri"),
    # Inte "Telefon:"/"Mobil:" i kontaktuppgifter – bara när det är varor det gäller
    ("Elektronik/mobil", r"mobiltelefoner|mobiltillbehör|mobilbutik|mobiler\b|smartphones?|elektronik|datorer|surfplatt|"
                         r"telecom|telekom|iphone|samsung galaxy|hörlurar|laddare"),
    ("Rörelse", r"rörelse|verksamhet(en)? (till salu|utbjuds|överlåt)|hela verksamheten"),
    ("Fastighet", r"fastighet|tomt|hyreshus"),
    ("Varumärke/IP", r"varumärk|domän|patent|immateriell|aktier"),
]
INTRESSANT = {"Varulager", "Maskiner", "Fordon", "Elektronik/mobil"}

MANADER = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "maj": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "okt": 10, "nov": 11, "dec": 12}

LANKAR_JS = """
() => [...document.querySelectorAll('a[href]')].map(a => {
  let text = (a.innerText || a.textContent || '').replace(/\\s+/g, ' ').trim();
  const kort = a.closest('article, li, .card, .post, .item, section, div');
  const rubrik = kort ? (kort.querySelector('h1,h2,h3,h4,strong')?.innerText || '').replace(/\\s+/g, ' ').trim() : '';
  const omgivning = kort ? (kort.innerText || '').replace(/\\s+/g, ' ').trim().slice(0, 400) : '';
  return { href: a.href, text, rubrik, omgivning };
})
"""
RUBRIKER_JS = """
() => [...document.querySelectorAll('h1,h2,h3,h4')].map(h => {
  let t = '', n = h.nextElementSibling, i = 0;
  while (n && i < 6 && !/^H[1-4]$/.test(n.tagName)) { t += ' ' + (n.innerText || ''); n = n.nextElementSibling; i++; }
  return { rubrik: h.innerText.replace(/\\s+/g, ' ').trim(), text: t.replace(/\\s+/g, ' ').trim().slice(0, 600) };
})
"""


def typer_for(text):
    return [namn for namn, m in TYPER if re.search(m, text or "", re.I)]


def sista_dag(text):
    """Sista anbudsdag, t.ex. "senast den 20 november 2026" eller "senast 2026-02-10"."""
    t = text or ""
    m = re.search(r"senast(?: den)?\s*\**\s*(\d{4}-\d{2}-\d{2})", t, re.I)
    if m:
        return m.group(1)
    m = re.search(r"senast(?: den)?\s+(\d{1,2})\s+([a-zåäö]{3,9})\.?\s+(\d{4})", t, re.I)
    if m and m.group(2)[:3].lower() in MANADER:
        try:
            return datetime(int(m.group(3)), MANADER[m.group(2)[:3].lower()], int(m.group(1))).date().isoformat()
        except ValueError:
            return None
    return None


def titel_av(l, kalla_url):
    text = re.sub(r"^(läs mer om|läs mer|read more about)\s*", "", l["text"] or "", flags=re.I)
    if not text or GENERISK_TEXT.match(text) or len(text) < 6:
        text = l["rubrik"] or text
    if not text or GENERISK_TEXT.match(text):
        slug = urllib.parse.unquote(urllib.parse.urlparse(l["href"]).path.rstrip("/").split("/")[-1])
        text = re.sub(r"\.pdf$", "", slug, flags=re.I).replace("-", " ").replace("_", " ").strip().capitalize()
    return text[:160]


async def las_kalla(kontext, kalla, robotar, ua):
    from hamtning import samma_sajt
    sida = await kontext.new_page()
    hittade = []
    try:
        if not robotar.tillats(kalla["url"]):
            return [], "Stoppad av robots.txt"
        await sida.goto(kalla["url"], wait_until="domcontentloaded", timeout=45000)
        await sida.wait_for_timeout(2500)
        lankar = await sida.evaluate(LANKAR_JS)
        sett = set()
        for l in lankar:
            href = l["href"].split("#")[0]
            if not href.startswith("http") or href.rstrip("/") == kalla["url"].rstrip("/") or href in sett:
                continue
            if not samma_sajt(href, kalla["url"]) and "storyblok" not in href:
                continue
            if UTESLUT.search(href):
                continue
            if kalla.get("bara_rubriker"):
                continue
            if kalla.get("lank_monster"):
                if not re.search(kalla["lank_monster"], href, re.I):
                    continue
            else:
                # Utan eget mönster: inga bilagor (PDF) och rubriken måste handla om en försäljning från ett konkursbo
                if href.lower().endswith(".pdf"):
                    continue
                if not STRIKT.search(f"{l['text']} {urllib.parse.unquote(href.rstrip('/').split('/')[-1]).replace('-', ' ')}"):
                    continue
            if SALD.search(l["text"] or ""):
                continue
            if re.search(r"english version|årsredovisning|^bilder$|^prospekt$|maskiner/verktyg", l["text"] or "", re.I):
                continue
            sett.add(href)
            hittade.append({"url": href, "titel": titel_av(l, kalla["url"]), "utdrag": l["omgivning"][:400]})
        # Sidor utan egna undersidor: varje rubrik som handlar om en konkurs blir en post
        if not hittade or kalla.get("rubriker") or kalla.get("bara_rubriker"):
            for r in await sida.evaluate(RUBRIKER_JS):
                if re.search(r"konkurs|anbud|varulager|till salu|försäljning", r["rubrik"], re.I) and 8 <= len(r["rubrik"]) <= 150 \
                        and not SALD.search(r["rubrik"]) \
                        and not re.search(r"^(konkursanbud|försäljning(ar)?|anbud|aktuellt)$", r["rubrik"], re.I):
                    url = kalla["url"].split("#")[0] + "#" + re.sub(r"[^a-z0-9]+", "-", r["rubrik"].lower())[:60]
                    if url not in sett:
                        sett.add(url)
                        hittade.append({"url": url, "titel": r["rubrik"][:160], "utdrag": r["text"][:400], "text": r["text"]})
        return hittade, None
    except Exception as e:
        return hittade, str(e).splitlines()[0][:150]
    finally:
        await sida.close()


async def las_detalj(kontext, post, robotar):
    """Läser en ny försäljningssida (inte PDF) för att få beskrivning och sista anbudsdag."""
    if post["url"].lower().endswith(".pdf"):
        return ""  # Omgivande text på listsidan gäller ofta andra försäljningar – använd bara titeln
    if "#" in post["url"] or not robotar.tillats(post["url"]):
        return post.get("text") or post.get("utdrag") or ""
    sida = await kontext.new_page()
    try:
        await sida.goto(post["url"], wait_until="domcontentloaded", timeout=40000)
        await sida.wait_for_timeout(1500)
        text = await sida.evaluate("() => (document.querySelector('main, article') || document.body).innerText")
        return re.sub(r"[ \t]+", " ", text or "")[:6000]
    except Exception:
        return post.get("utdrag") or ""
    finally:
        await sida.close()


async def kor_konkurs(browser, config, robotar, status=None):
    from hamtning import UA
    import notiser
    kallor = [k for k in config.get("konkurskallor", []) if k.get("aktiv", True)]
    if not kallor:
        return
    nu = datetime.now().isoformat(timespec="seconds")
    forsta_gangen = databas.konkurs_antal() == 0  # Ingen avisering för allt som redan finns vid första körningen
    kontext = await browser.new_context(user_agent=UA, locale="sv-SE")
    nya_intressanta = []
    try:
        for kalla in kallor:
            if status is not None:
                status["meddelande"] = f"Konkursanbud: {kalla['namn']} …"
            poster, fel = await las_kalla(kontext, kalla, robotar, UA)
            databas.logga("konkurs:" + kalla["id"], nu, "Fel" if fel and not poster else "OK", len(poster), fel or "")
            for p in poster[:60]:
                pid = hashlib.sha1(p["url"].encode()).hexdigest()[:16]
                gammal = databas.konkurspost(pid)
                if gammal:
                    databas.konkurs_sedd(pid, nu)
                    continue
                text = await las_detalj(kontext, p, robotar)
                hela = f"{p['titel']} {text}"
                post = {"id": pid, "kalla": kalla["namn"], "titel": p["titel"], "url": p["url"],
                        "utdrag": re.sub(r"\s+", " ", text or p.get("utdrag") or "")[:1500],
                        "typer": ",".join(typer_for(hela)), "sista_dag": sista_dag(hela), "forst_sedd": nu, "senast_sedd": nu}
                databas.spara_konkurspost(post)
                if INTRESSANT & set(post["typer"].split(",")):
                    nya_intressanta.append(post)
    finally:
        await kontext.close()
    if nya_intressanta and not forsta_gangen:
        if len(nya_intressanta) == 1:
            p = nya_intressanta[0]
            notiser.avisera("Nytt konkursanbud", f"{p['titel'][:90]} ({p['kalla']}) – {p['typer'].replace(',', ', ')}")
        else:
            notiser.avisera("Nya konkursanbud", f"{len(nya_intressanta)} nya med varulager, maskiner, fordon eller elektronik")


async def kor_bara_konkurs(config, status):
    from playwright.async_api import async_playwright
    from hamtning import Robotar, starta_webblasare
    status.update(kor=True, start=datetime.now().isoformat(timespec="seconds"), klar=None)
    try:
        async with async_playwright() as pw:
            browser = await starta_webblasare(pw)
            await kor_konkurs(browser, config, Robotar(), status)
            await browser.close()
        status["meddelande"] = "Konkursanbud uppdaterade."
    except Exception as e:
        status["meddelande"] = f"Konkursbevakningen avbröts: {e}"
    finally:
        status.update(kor=False, klar=datetime.now().isoformat(timespec="seconds"))


def omklassa():
    """Räknar om varutyperna för sparade konkursanbud och tar bort bilagor och sålda poster som kom med tidigare."""
    with databas._las, databas.anslut() as con:
        con.execute("DELETE FROM konkurs WHERE url LIKE '%advokatgruppen.net/gallery/%' OR url LIKE '%styrks.se/content/files/%' "
                    "OR url = 'https://styrks.se/nyheter/anbud/' OR titel LIKE '%rådgivare vid%' OR titel LIKE '%[SÅLD]%' OR titel LIKE '%[SÅLT]%'")
        for r in con.execute("SELECT id, titel, utdrag, url FROM konkurs").fetchall():
            pdf = r["url"].lower().endswith(".pdf")
            titel = re.sub(r"^(läs mer om|läs mer)\s*", "", r["titel"], flags=re.I)
            con.execute("UPDATE konkurs SET typer=?, titel=?, utdrag=? WHERE id=?",
                        (",".join(typer_for(titel if pdf else f"{titel} {r['utdrag']}")), titel, "" if pdf else r["utdrag"], r["id"]))
