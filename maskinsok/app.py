"""Scandora Maskinsök – startar en lokal webbserver och öppnar sidan i webbläsaren."""
import asyncio
import os
import json
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import urllib.parse

import databas
import hamtning
import notiser

MAPP = Path(__file__).parent
CONFIG = MAPP / "config.json"
PORT = 8765


def las_config():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def spara_config(c):
    CONFIG.write_text(json.dumps(c, ensure_ascii=False, indent=2), encoding="utf-8")


def starta_hamtning():
    if hamtning.STATUS["kor"]:
        return False
    cfg = las_config()
    threading.Thread(target=lambda: asyncio.run(hamtning.kor_allt(cfg)), daemon=True).start()
    return True


class Hanterare(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(MAPP / "webb"), **k)

    def log_message(self, *a):
        pass

    def svara(self, data, kod=200):
        b = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(kod)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def las_kropp(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        if self.path.startswith("/api/annonser"):
            return self.svara(databas.alla_annonser())
        if self.path.startswith("/api/status"):
            return self.svara({**hamtning.STATUS, "logg": databas.korlogg(), "aviseringar": notiser.SENASTE[-10:]})
        if self.path.startswith("/api/annons?"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            return self.svara(databas.annons_detalj((q.get("id") or [""])[0]))
        if self.path.startswith("/api/bevakningar"):
            return self.svara(databas.bevakningar())
        if self.path.startswith("/api/konkurs"):
            return self.svara({"poster": databas.alla_konkurs(), "kallor": las_config().get("konkurskallor", []),
                               "logg": [l for l in databas.korlogg() if l["sajt"].startswith("konkurs:")]})
        if self.path.startswith("/api/koplogg"):
            return self.svara(databas.koplogg())
        if self.path.startswith("/api/installningar"):
            c = las_config()
            inst = dict(c["installningar"])
            inst["anthropic_api_nyckel"] = "****" if inst.get("anthropic_api_nyckel") else ""
            return self.svara({"installningar": inst,
                               "sajter": [{k: s.get(k) for k in ("id", "namn", "typ", "aktiv", "avgift", "avgift_info", "egen_avgift_procent", "notering")}
                                          for s in c["sajter"]]})
        return super().do_GET()

    def do_POST(self):
        if self.path == "/api/hamta":
            return self.svara({"startad": starta_hamtning()})
        if self.path == "/api/favorit":
            d = self.las_kropp()
            databas.satt_favorit(d["id"], d.get("pa", True), d.get("anteckning"), datetime.now().isoformat(timespec="minutes"))
            return self.svara({"ok": True})
        nu = datetime.now().isoformat(timespec="seconds")
        if self.path == "/api/kalkyl":
            d = self.las_kropp()
            databas.satt_salj_pris(d["id"], d.get("salj_pris"))
            return self.svara({"ok": True})
        if self.path == "/api/bevakningar":
            databas.spara_bevakning(self.las_kropp(), nu)
            return self.svara({"ok": True})
        if self.path == "/api/bevakningar/ta-bort":
            databas.ta_bort_bevakning(self.las_kropp()["id"])
            return self.svara({"ok": True})
        if self.path == "/api/bevakningar/visad":
            databas.markera_bevakning(self.las_kropp()["id"], "senast_visad", nu)
            return self.svara({"ok": True})
        if self.path == "/api/koplogg":
            databas.spara_kop(self.las_kropp())
            return self.svara({"ok": True})
        if self.path == "/api/koplogg/ta-bort":
            databas.ta_bort_kop(self.las_kropp()["id"])
            return self.svara({"ok": True})
        if self.path == "/api/konkurs/hamta":
            if hamtning.STATUS["kor"]:
                return self.svara({"startad": False})
            import konkurs
            cfg = las_config()
            threading.Thread(target=lambda: asyncio.run(konkurs.kor_bara_konkurs(cfg, hamtning.STATUS)), daemon=True).start()
            return self.svara({"startad": True})
        if self.path == "/api/konkurs/markera":
            d = self.las_kropp()
            databas.markera_konkurs(d["id"], d["falt"], int(d.get("varde", 1)))
            return self.svara({"ok": True})
        if self.path == "/api/uppskatta":
            import uppskatta
            d = self.las_kropp()
            return self.svara(uppskatta.uppskatta(d["id"], las_config()["installningar"], bool(d.get("tvinga"))))
        if self.path == "/api/installningar":
            d = self.las_kropp()
            c = las_config()
            for k, v in (d.get("installningar") or {}).items():
                if k == "anthropic_api_nyckel" and v == "****":
                    continue
                if k in c["installningar"]:
                    c["installningar"][k] = v
            avg = {s["id"]: s for s in d.get("sajter") or []}
            for s in c["sajter"]:
                if s["id"] in avg:
                    s["aktiv"] = bool(avg[s["id"]].get("aktiv", s.get("aktiv", True)))
                    s["egen_avgift_procent"] = float(avg[s["id"]].get("egen_avgift_procent") or 0)
            spara_config(c)
            return self.svara({"ok": True})
        self.send_error(404)


def main():
    databas.skapa()
    import tolkning
    databas.tolka_om(tolkning)
    databas.tolka_om_matt(tolkning)
    import konkurs
    konkurs.omklassa()
    url = f"http://127.0.0.1:{PORT}/"
    if os.name == "nt":  # På Windows skulle annars två program kunna dela samma port
        ThreadingHTTPServer.allow_reuse_address = False
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Hanterare)
    except OSError:
        print("Maskinsök verkar redan vara igång. Öppnar sidan.")
        webbrowser.open(url)
        return
    print("Scandora Maskinsök körs på", url)
    print("Stäng det här fönstret för att avsluta.")
    if "--ingen-webblasare" not in sys.argv:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    notiser.Schema(las_config, starta_hamtning, hamtning.STATUS).start()
    if "--hamta" in sys.argv:
        starta_hamtning()
    server.serve_forever()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception:
        import traceback
        text = traceback.format_exc()
        (MAPP / "fellogg.txt").write_text(text, encoding="utf-8")
        print(text)
        sys.exit(1)
