"""Aviseringar och schemaläggning: automatisk hämtning, bevakningar och påminnelser innan auktioner slutar."""
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta

import databas

POWERSHELL_AVISERING = r"""
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$mall = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$rader = $mall.GetElementsByTagName('text')
$rader.Item(0).AppendChild($mall.CreateTextNode($env:SCANDORA_TITEL)) | Out-Null
$rader.Item(1).AppendChild($mall.CreateTextNode($env:SCANDORA_TEXT)) | Out-Null
$notis = [Windows.UI.Notifications.ToastNotification]::new($mall)
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($notis)
"""

# Senaste aviseringarna visas också på sidan (för den som har den öppen)
SENASTE = []


def avisera(titel, text):
    SENASTE.append({"tid": datetime.now().isoformat(timespec="seconds"), "titel": titel, "text": text})
    del SENASTE[:-30]
    print(f"[{datetime.now():%H:%M}] {titel}: {text}")
    if os.name != "nt":
        return
    try:
        env = dict(os.environ, SCANDORA_TITEL=titel[:120], SCANDORA_TEXT=text[:240])
        subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", POWERSHELL_AVISERING],
                         env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception as e:  # Aviseringen får aldrig stoppa programmet
        print("Kunde inte visa avisering:", e)


def matchar(a, f, nu_ar):
    """Samma regler som sidans filter, för sparade bevakningar."""
    if a.get("status") == "avslutad":
        return False
    sok = (f.get("sok") or "").strip().lower()
    if sok and sok not in f"{a.get('titel')} {a.get('marke')} {a.get('ort')} {a.get('sajt_namn')} {a.get('kategori')}".lower():
        return False
    for falt, nyckel in (("kategori", "kategori"), ("saljtyp", "saljtyp"), ("kalla", "sajt_namn")):
        if f.get(falt) and a.get(nyckel) not in f[falt]:
            return False
    if f.get("maxpris") and a.get("pris_sek_exkl") is not None and a["pris_sek_exkl"] > f["maxpris"]:
        return False
    if f.get("marken") and (a.get("marke") or "").lower() not in [m.lower() for m in f["marken"]]:
        return False
    if f.get("max_alder") and a.get("ar") and a["ar"] < nu_ar - int(f["max_alder"]):
        return False
    return True


def kolla_bevakningar():
    nu = datetime.now()
    annonser = databas.alla_annonser()
    for b in databas.bevakningar():
        nya = [a for a in annonser if (a.get("forst_sedd") or "") > (b.get("senast_aviserad") or "") and matchar(a, b["filter"], nu.year)]
        if nya:
            billigast = min((a["pris_sek_exkl"] for a in nya if a.get("pris_sek_exkl")), default=None)
            text = f"{len(nya)} nya maskiner" + (", billigast " + f"{billigast:,.0f}".replace(",", " ") + " kr" if billigast else "")
            avisera(f"Bevakning: {b['namn']}", text)
        databas.markera_bevakning(b["id"], "senast_aviserad", nu.isoformat(timespec="seconds"))


class Schema(threading.Thread):
    """Körs i bakgrunden så länge programmet är öppet."""

    def __init__(self, las_config, starta_hamtning, status):
        super().__init__(daemon=True)
        self.las_config, self.starta_hamtning, self.status = las_config, starta_hamtning, status
        self.paminda = set()
        self.senaste_auto = None
        self.korde = False

    def run(self):
        while True:
            try:
                self.varv()
            except Exception as e:
                print("Schemaläggaren:", e)
            time.sleep(60)

    def varv(self):
        inst = self.las_config()["installningar"]
        nu = datetime.now()
        # 1. Automatisk hämtning vid en klockslag och/eller med jämna mellanrum
        klockan = (inst.get("auto_hamta_klockan") or "").strip()
        intervall = float(inst.get("auto_hamta_intervall_timmar") or 0)
        dags = False
        if klockan and nu.strftime("%H:%M") >= klockan and (self.senaste_auto is None or self.senaste_auto.date() < nu.date()):
            dags = True
        if intervall > 0 and (self.senaste_auto is None or nu - self.senaste_auto >= timedelta(hours=intervall)):
            dags = True
        if dags and not self.status["kor"]:
            self.senaste_auto = nu
            self.starta_hamtning()
        # 2. Efter varje hämtning: avisera nya träffar på bevakningar
        if self.korde and not self.status["kor"]:
            kolla_bevakningar()
        self.korde = self.status["kor"]
        # 3. Påminnelse innan en bevakad (stjärnmärkt) auktion slutar
        minuter = int(inst.get("paminn_minuter_fore_slut") or 0)
        if minuter > 0:
            grans = (nu + timedelta(minutes=minuter)).isoformat(timespec="minutes")
            for a in databas.alla_annonser():
                if a.get("fav") and a.get("sluttid") and nu.isoformat(timespec="minutes") < a["sluttid"] <= grans \
                        and a["id"] not in self.paminda:
                    self.paminda.add(a["id"])
                    kvar = int((datetime.fromisoformat(a["sluttid"]) - nu).total_seconds() // 60)
                    avisera("Auktionen slutar snart", f"{a['titel'][:80]} – {kvar} min kvar ({a.get('sajt_namn')})")
