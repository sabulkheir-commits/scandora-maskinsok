"""Lokal SQLite-databas för annonser, favoriter, platser och körlogg."""
import json
import sqlite3
import threading
from pathlib import Path

DB_FIL = Path(__file__).with_name("maskiner.db")
_las = threading.Lock()

KOLUMNER = [
    "id", "sajt", "sajt_namn", "url", "titel", "bild", "pris", "valuta", "pris_inkl_moms", "pris_sek_exkl",
    "ar", "ar_kalla", "ar_ai_lag", "ar_ai_hog", "ar_ai_motiv", "timmar", "sluttid", "ort", "lat", "lon",
    "km_varberg", "km_goteborg", "marke", "kategori", "saljtyp", "export_ok", "forst_sedd", "senast_sedd",
    "status", "text", "avgift", "bilder", "vikt_kg", "langd_m", "bredd_m", "hojd_m", "res_status", "flaggor",
]
NYA_KOLUMNER = {"avgift": "TEXT", "bilder": "TEXT", "vikt_kg": "REAL", "langd_m": "REAL", "bredd_m": "REAL",
                "hojd_m": "REAL", "slutpris": "REAL",
                "res_status": "TEXT", "flaggor": "TEXT"}


def anslut():
    con = sqlite3.connect(DB_FIL, check_same_thread=False)
    con.row_factory = sqlite3.Row
    return con


def skapa():
    with _las, anslut() as con:
        con.execute(f"""CREATE TABLE IF NOT EXISTS annonser (
            id TEXT PRIMARY KEY, sajt TEXT, sajt_namn TEXT, url TEXT, titel TEXT, bild TEXT, pris REAL, valuta TEXT,
            pris_inkl_moms INTEGER, pris_sek_exkl REAL, ar INTEGER, ar_kalla TEXT, ar_ai_lag INTEGER, ar_ai_hog INTEGER,
            ar_ai_motiv TEXT, timmar INTEGER, sluttid TEXT, ort TEXT, lat REAL, lon REAL, km_varberg REAL,
            km_goteborg REAL, marke TEXT, kategori TEXT, saljtyp TEXT, export_ok INTEGER, forst_sedd TEXT,
            senast_sedd TEXT, status TEXT, text TEXT)""")
        con.execute("CREATE TABLE IF NOT EXISTS favoriter (id TEXT PRIMARY KEY, anteckning TEXT, tillagd TEXT)")
        con.execute("CREATE TABLE IF NOT EXISTS platser (ort TEXT PRIMARY KEY, lat REAL, lon REAL)")
        con.execute("CREATE TABLE IF NOT EXISTS korlogg (sajt TEXT PRIMARY KEY, tid TEXT, status TEXT, antal INTEGER, meddelande TEXT)")
        kolumner = [r[1] for r in con.execute("PRAGMA table_info(annonser)")]
        for namn, typ in NYA_KOLUMNER.items():
            if namn not in kolumner:
                con.execute(f"ALTER TABLE annonser ADD COLUMN {namn} {typ}")
        con.execute("CREATE TABLE IF NOT EXISTS kalkyl (id TEXT PRIMARY KEY, salj_pris REAL)")
        con.execute("""CREATE TABLE IF NOT EXISTS bevakningar (id INTEGER PRIMARY KEY AUTOINCREMENT, namn TEXT, filter TEXT,
            skapad TEXT, senast_visad TEXT, senast_aviserad TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS koplogg (id INTEGER PRIMARY KEY AUTOINCREMENT, annons_id TEXT, titel TEXT, url TEXT,
            sajt TEXT, kopdatum TEXT, kop_pris REAL, avgift REAL, transport REAL, frakt REAL, ovrigt REAL,
            salj_pris REAL, salj_datum TEXT, kund TEXT, status TEXT, anteckning TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS uppskattning (id TEXT PRIMARY KEY, langd_m REAL, bredd_m REAL, hojd_m REAL,
            vikt_kg REAL, metod TEXT, kalla TEXT, url TEXT, motiv TEXT, tid TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS konkurs (id TEXT PRIMARY KEY, kalla TEXT, titel TEXT, url TEXT, utdrag TEXT,
            typer TEXT, sista_dag TEXT, forst_sedd TEXT, senast_sedd TEXT, last INTEGER DEFAULT 0, dold INTEGER DEFAULT 0)""")
        kop_kolumner = [r[1] for r in con.execute("PRAGMA table_info(koplogg)")]
        for namn in ("kategori", "marknad"):
            if namn not in kop_kolumner:
                con.execute(f"ALTER TABLE koplogg ADD COLUMN {namn} TEXT")
        # Version 2 tolkar sidorna bättre: rensa annonser från version 1 (favoriter och platser behålls)
        if con.execute("PRAGMA user_version").fetchone()[0] < 2:
            con.execute("DELETE FROM annonser")
            con.execute("DELETE FROM korlogg")
            con.execute("PRAGMA user_version = 2")
        # Version 3: ta bort robotspärrsidor från Blinto och felmärkta utrop från Tovek (hämtas om korrekt)
        if con.execute("PRAGMA user_version").fetchone()[0] < 3:
            con.execute("DELETE FROM annonser WHERE sajt IN ('blinto', 'tovek') OR titel LIKE 'www.%'")
            con.execute("PRAGMA user_version = 3")


def spara_annons(a):
    with _las, anslut() as con:
        gammal = con.execute("SELECT forst_sedd, ar, ar_kalla, ar_ai_lag, ar_ai_hog, ar_ai_motiv, lat, lon, km_varberg, km_goteborg "
                             "FROM annonser WHERE id=?", (a["id"],)).fetchone()
        if gammal:
            a["forst_sedd"] = gammal["forst_sedd"]
            if not a.get("ar") and gammal["ar_kalla"] == "ai":
                for k in ("ar", "ar_kalla", "ar_ai_lag", "ar_ai_hog", "ar_ai_motiv"):
                    a[k] = gammal[k]
            if a.get("ort") and gammal["lat"] is not None and a.get("lat") is None:
                for k in ("lat", "lon", "km_varberg", "km_goteborg"):
                    a[k] = gammal[k]
        rad = [a.get(k) for k in KOLUMNER]
        con.execute(f"INSERT OR REPLACE INTO annonser ({','.join(KOLUMNER)}) VALUES ({','.join('?' * len(KOLUMNER))})", rad)


def uppdatera(id_, **falt):
    with _las, anslut() as con:
        sats = ",".join(f"{k}=?" for k in falt)
        con.execute(f"UPDATE annonser SET {sats} WHERE id=?", (*falt.values(), id_))


def alla_annonser():
    with anslut() as con:
        rader = con.execute("SELECT a.*, f.id AS fav, f.anteckning, k.salj_pris, u.langd_m AS u_langd, u.bredd_m AS u_bredd, "
                            "u.hojd_m AS u_hojd, u.vikt_kg AS u_vikt, u.metod AS u_metod, u.kalla AS u_kalla, u.url AS u_url "
                            "FROM annonser a LEFT JOIN favoriter f ON a.id=f.id LEFT JOIN kalkyl k ON a.id=k.id "
                            "LEFT JOIN uppskattning u ON a.id=u.id").fetchall()
    ut = []
    for r in rader:
        d = dict(r)
        d.pop("text", None)
        d.pop("bilder", None)
        d["fav"] = bool(d["fav"])
        d["avgift"] = json.loads(d["avgift"]) if d.get("avgift") else None
        d["flaggor"] = json.loads(d["flaggor"]) if d.get("flaggor") else []
        u = {k: d.pop("u_" + k) for k in ("langd", "bredd", "hojd", "vikt", "metod", "kalla", "url")}
        d["uppskattat"] = u if u["metod"] else None
        ut.append(d)
    return ut


def annonser_utan_ar():
    with anslut() as con:
        return [dict(r) for r in con.execute(
            "SELECT id, titel, text, marke, kategori FROM annonser WHERE ar IS NULL AND status='aktiv'").fetchall()]


def satt_favorit(id_, pa, anteckning=None, tid=None):
    with _las, anslut() as con:
        if pa:
            con.execute("INSERT OR REPLACE INTO favoriter VALUES (?,?,?)", (id_, anteckning or "", tid))
        else:
            con.execute("DELETE FROM favoriter WHERE id=?", (id_,))


def plats(ort):
    with anslut() as con:
        r = con.execute("SELECT lat, lon FROM platser WHERE ort=?", (ort.lower(),)).fetchone()
    return (r["lat"], r["lon"]) if r else None


def spara_plats(ort, lat, lon):
    with _las, anslut() as con:
        con.execute("INSERT OR REPLACE INTO platser VALUES (?,?,?)", (ort.lower(), lat, lon))


def logga(sajt, tid, status, antal, meddelande):
    with _las, anslut() as con:
        con.execute("INSERT OR REPLACE INTO korlogg VALUES (?,?,?,?,?)", (sajt, tid, status, antal, meddelande))


def korlogg():
    with anslut() as con:
        return [dict(r) for r in con.execute("SELECT * FROM korlogg").fetchall()]


def markera_avslutade(nu_iso):
    with _las, anslut() as con:
        # Sista kända priset sparas som slutpris och bygger upp prishistoriken
        con.execute("UPDATE annonser SET status='avslutad', slutpris=pris_sek_exkl "
                    "WHERE sluttid IS NOT NULL AND sluttid < ? AND status='aktiv'", (nu_iso,))


def dump_json():
    return json.dumps(alla_annonser(), ensure_ascii=False)


def annons_detalj(id_):
    with anslut() as con:
        r = con.execute("SELECT id, titel, url, text, bilder, bild, sajt, sajt_namn, marke, kategori, ar, timmar, ort, "
                        "vikt_kg, langd_m, bredd_m, hojd_m, pris_sek_exkl, sluttid FROM annonser WHERE id=?", (id_,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["bilder"] = json.loads(d["bilder"]) if d.get("bilder") else ([d["bild"]] if d.get("bild") else [])
    return d


def satt_salj_pris(id_, pris):
    with _las, anslut() as con:
        if pris:
            con.execute("INSERT OR REPLACE INTO kalkyl VALUES (?,?)", (id_, float(pris)))
        else:
            con.execute("DELETE FROM kalkyl WHERE id=?", (id_,))


# --- Bevakningar (sparade sökningar) ---
def bevakningar():
    with anslut() as con:
        ut = [dict(r) for r in con.execute("SELECT * FROM bevakningar ORDER BY id").fetchall()]
    for b in ut:
        b["filter"] = json.loads(b["filter"] or "{}")
    return ut


def spara_bevakning(b, nu):
    with _las, anslut() as con:
        if b.get("id"):
            con.execute("UPDATE bevakningar SET namn=?, filter=? WHERE id=?", (b["namn"], json.dumps(b["filter"]), b["id"]))
        else:
            con.execute("INSERT INTO bevakningar (namn, filter, skapad, senast_visad, senast_aviserad) VALUES (?,?,?,?,?)",
                        (b["namn"], json.dumps(b["filter"]), nu, nu, nu))


def ta_bort_bevakning(id_):
    with _las, anslut() as con:
        con.execute("DELETE FROM bevakningar WHERE id=?", (id_,))


def markera_bevakning(id_, falt, nu):
    with _las, anslut() as con:
        con.execute(f"UPDATE bevakningar SET {falt}=? WHERE id=?", (nu, id_))


# --- Köplogg ---
KOP_FALT = ["annons_id", "titel", "url", "sajt", "kategori", "marknad", "kopdatum", "kop_pris", "avgift", "transport", "frakt", "ovrigt",
            "salj_pris", "salj_datum", "kund", "status", "anteckning"]


def koplogg():
    with anslut() as con:
        return [dict(r) for r in con.execute("SELECT * FROM koplogg ORDER BY kopdatum DESC, id DESC").fetchall()]


def spara_kop(k):
    varden = [k.get(f) for f in KOP_FALT]
    with _las, anslut() as con:
        if k.get("id"):
            con.execute(f"UPDATE koplogg SET {','.join(f + '=?' for f in KOP_FALT)} WHERE id=?", (*varden, k["id"]))
        else:
            con.execute(f"INSERT INTO koplogg ({','.join(KOP_FALT)}) VALUES ({','.join('?' * len(KOP_FALT))})", varden)


def ta_bort_kop(id_):
    with _las, anslut() as con:
        con.execute("DELETE FROM koplogg WHERE id=?", (id_,))


def tolka_om(tolkning):
    """Version 5: nya kategorier, reservationspris och utrustningsflaggor för annonser som redan finns."""
    with _las, anslut() as con:
        if con.execute("PRAGMA user_version").fetchone()[0] >= 5:
            return
        for r in con.execute("SELECT id, titel, text, vikt_kg FROM annonser").fetchall():
            text = r["text"] or ""
            kat = tolkning.justera_kategori(tolkning.hitta_kategori(r["titel"], text), r["vikt_kg"])
            con.execute("UPDATE annonser SET kategori=?, res_status=?, flaggor=? WHERE id=?",
                        (kat, tolkning.hitta_reservationspris(text), json.dumps(tolkning.hitta_flaggor(text)), r["id"]))
        con.execute("PRAGMA user_version = 5")


def tolka_om_matt(tolkning):
    """Version 6: bättre tolkning av vikt och mått (enhet i etiketten, mm skrivet som m, danska/norska etiketter)."""
    with _las, anslut() as con:
        if con.execute("PRAGMA user_version").fetchone()[0] >= 6:
            return
        for r in con.execute("SELECT id, text FROM annonser").fetchall():
            text = r["text"] or ""
            l, b, h = tolkning.hitta_matt(text)
            con.execute("UPDATE annonser SET vikt_kg=?, langd_m=?, bredd_m=?, hojd_m=?, timmar=COALESCE(?, timmar) WHERE id=?",
                        (tolkning.hitta_vikt(text), l, b, h, tolkning.hitta_timmar(text), r["id"]))
        con.execute("PRAGMA user_version = 6")


# --- Uppskattade mått ---
def uppskattning(id_):
    with anslut() as con:
        r = con.execute("SELECT * FROM uppskattning WHERE id=?", (id_,)).fetchone()
    return dict(r) if r else None


def spara_uppskattning(id_, u):
    with _las, anslut() as con:
        con.execute("INSERT OR REPLACE INTO uppskattning VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (id_, u.get("langd_m"), u.get("bredd_m"), u.get("hojd_m"), u.get("vikt_kg"), u.get("metod"),
                     u.get("kalla"), u.get("url"), u.get("motiv"), u.get("tid")))


# --- Konkursanbud ---
def konkurspost(id_):
    with anslut() as con:
        r = con.execute("SELECT * FROM konkurs WHERE id=?", (id_,)).fetchone()
    return dict(r) if r else None


def spara_konkurspost(p):
    with _las, anslut() as con:
        con.execute("INSERT OR REPLACE INTO konkurs (id, kalla, titel, url, utdrag, typer, sista_dag, forst_sedd, senast_sedd) "
                    "VALUES (?,?,?,?,?,?,?,?,?)", (p["id"], p["kalla"], p["titel"], p["url"], p["utdrag"], p["typer"],
                                                  p["sista_dag"], p["forst_sedd"], p["senast_sedd"]))


def konkurs_sedd(id_, tid):
    with _las, anslut() as con:
        con.execute("UPDATE konkurs SET senast_sedd=? WHERE id=?", (tid, id_))


def konkurs_antal():
    with anslut() as con:
        return con.execute("SELECT COUNT(*) FROM konkurs").fetchone()[0]


def alla_konkurs():
    with anslut() as con:
        return [dict(r) for r in con.execute("SELECT * FROM konkurs WHERE dold=0 ORDER BY forst_sedd DESC, titel").fetchall()]


def markera_konkurs(id_, falt, varde):
    if falt not in ("last", "dold"):
        return
    with _las, anslut() as con:
        if id_ == "*":
            con.execute(f"UPDATE konkurs SET {falt}=?", (varde,))
        else:
            con.execute(f"UPDATE konkurs SET {falt}=? WHERE id=?", (varde, id_))
