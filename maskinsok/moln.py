"""Scandora Maskinsök – molnhämtning.

Körs av GitHub Actions (se .github/workflows/hamta.yml). Hämtar annonser med samma kod som PC-versionen
och skriver resultatet som JSON-filer i mappen docs/data, som iPhone/iPad-appen läser.

Personliga uppgifter (kassa, favoriter, anteckningar, köplogg, bevakningar) sparas aldrig här –
de ligger bara på din iPhone/iPad.

Kör lokalt:  python moln.py            (hämtar och exporterar)
             python moln.py --exportera  (exporterar bara det som redan finns i databasen)
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

MAPP = Path(__file__).parent
os.chdir(MAPP)
sys.path.insert(0, str(MAPP))

import databas  # noqa: E402
import hamtning  # noqa: E402

UT = MAPP.parent / "docs" / "data"
DETALJ = UT / "detalj"
SPARA_AVSLUTADE_DAGAR = 365


def las_config():
    cfg = json.loads((MAPP / "config.json").read_text(encoding="utf-8"))
    inst = cfg["installningar"]
    # Hemliga värden kommer från GitHub Secrets, inte från den publika config-filen
    if os.environ.get("NOMINATIM_EPOST"):
        inst["nominatim_epost"] = os.environ["NOMINATIM_EPOST"]
    if os.environ.get("ANTHROPIC_API_KEY"):
        inst["anthropic_api_nyckel"] = os.environ["ANTHROPIC_API_KEY"]
    return cfg


def skriv(namn, data):
    fil = UT / namn
    fil.parent.mkdir(parents=True, exist_ok=True)
    fil.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


def exportera(cfg, hamtat=True):
    grans = (datetime.now() - timedelta(days=SPARA_AVSLUTADE_DAGAR)).isoformat(timespec="minutes")
    annonser = []
    for a in databas.alla_annonser():
        if a.get("status") == "avslutad" and (a.get("senast_sedd") or "") < grans:
            continue
        # Favoriter, anteckningar och säljpriser hör till telefonen, inte molnet
        for k in ("fav", "anteckning", "salj_pris"):
            a.pop(k, None)
        annonser.append(a)
    skriv("annonser.json", annonser)

    # Detaljer (text och bilder) per aktiv annons, en fil per annons så att appen bara laddar det som öppnas
    DETALJ.mkdir(parents=True, exist_ok=True)
    aktiva = set()
    for a in annonser:
        if a.get("status") == "avslutad":
            continue
        d = databas.annons_detalj(a["id"])
        if d:
            d["text"] = (d.get("text") or "")[:12000]
            skriv(f"detalj/{a['id']}.json", d)
            aktiva.add(a["id"] + ".json")
    for f in DETALJ.glob("*.json"):
        if f.name not in aktiva:
            f.unlink()

    konkurs = {"poster": databas.alla_konkurs(), "kallor": cfg.get("konkurskallor", []),
               "logg": [l for l in databas.korlogg() if l["sajt"].startswith("konkurs:")]}
    skriv("konkurs.json", konkurs)

    inst = dict(cfg["installningar"])
    inst["anthropic_api_nyckel"] = ""
    inst["nominatim_epost"] = ""
    skriv("installningar.json", {
        "installningar": inst,
        "sajter": [{k: s.get(k) for k in ("id", "namn", "typ", "aktiv", "avgift", "avgift_info", "egen_avgift_procent", "notering")}
                   for s in cfg["sajter"]]})

    status = {k: hamtning.STATUS.get(k) for k in ("meddelande", "start", "klar")}
    status.update(kor=False, logg=databas.korlogg(), aviseringar=[], moln=True, antal=len(annonser),
                  uppdaterad=datetime.now().isoformat(timespec="seconds") if hamtat else None)
    if not hamtat and not annonser:
        status["meddelande"] = "Molnet har inte hämtat några annonser än. Första hämtningen sker automatiskt."
    skriv("status.json", status)
    print(f"Exporterade {len(annonser)} annonser ({len(aktiva)} aktiva) och {len(konkurs['poster'])} konkursposter.")


def main():
    databas.skapa()
    import tolkning
    databas.tolka_om(tolkning)
    databas.tolka_om_matt(tolkning)
    import konkurs
    konkurs.omklassa()
    cfg = las_config()
    if "--exportera" not in sys.argv:
        print("Hämtar annonser …")
        asyncio.run(hamtning.kor_allt(cfg))
        print("Hämtning:", hamtning.STATUS.get("meddelande"))
        for rad in sorted(databas.korlogg(), key=lambda r: r["sajt"]):
            print(f"  {rad['sajt']:<28} {rad['status']:<10} {rad['antal']:>4}  {rad['meddelande'] or ''}")
    exportera(cfg, hamtat="--exportera" not in sys.argv)


if __name__ == "__main__":
    main()
