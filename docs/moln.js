/* Scandora Maskinsök – iPhone/iPad-version.
 *
 * Sidan (index.html) är samma som i PC-versionen och anropar /api/... som om en lokal server fanns.
 * Den här filen fångar de anropen:
 *  - annonser, status, konkursanbud och inställningar läses från data/*.json, som molnet (GitHub Actions) skriver;
 *  - allt du själv sparar (stjärnor, anteckningar, säljpriser, bevakningar, köplogg, egna inställningar)
 *    sparas bara på den här enheten (localStorage).
 */
(function () {
  "use strict";
  const NYCKEL = "scandoraMoln";
  const DATA = "data/";
  const origFetch = window.fetch.bind(window);

  // ---------- Lokal lagring ----------
  const tom = () => ({ favoriter: {}, kalkyl: {}, bevakningar: [], koplogg: [], inst: {}, sajter: {}, konkurs: {}, nastaId: 1, github: {} });
  function las() {
    try { return Object.assign(tom(), JSON.parse(localStorage.getItem(NYCKEL) || "{}")); } catch (e) { return tom(); }
  }
  function spara(d) {
    try { localStorage.setItem(NYCKEL, JSON.stringify(d)); }
    catch (e) { alert("Kunde inte spara på enheten: " + e.message); }
  }
  const nyId = (d) => d.nastaId++;
  const nu = () => { const t = new Date(); t.setMinutes(t.getMinutes() - t.getTimezoneOffset()); return t.toISOString().slice(0, 19); };

  // ---------- Hjälp ----------
  const svar = (data, kod = 200) => new Response(JSON.stringify(data), { status: kod, headers: { "Content-Type": "application/json" } });
  const cacheBrytare = () => "?t=" + Math.floor(Date.now() / 60000); // högst en minut gammal data
  async function jsonFil(namn, reserv) {
    try {
      const r = await origFetch(DATA + namn + cacheBrytare(), { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      return await r.json();
    } catch (e) {
      // Utan nät: försök med cachen (service worker)
      try { const r = await origFetch(DATA + namn); if (r.ok) return await r.json(); } catch (e2) {}
      return reserv;
    }
  }
  const kropp = (init) => { try { return JSON.parse((init && init.body) || "{}"); } catch (e) { return {}; } };

  // GitHub-repot härleds från adressen: https://<användare>.github.io/<repo>/
  function repo() {
    const d = las();
    if (d.github.agare && d.github.repo) return { agare: d.github.agare, repo: d.github.repo };
    const m = location.hostname.match(/^([^.]+)\.github\.io$/);
    if (!m) return null;
    const seg = location.pathname.split("/").filter(Boolean)[0];
    return { agare: m[1], repo: seg && !seg.includes(".") ? seg : m[1] + ".github.io" };
  }
  const actionsSida = () => { const r = repo(); return r ? `https://github.com/${r.agare}/${r.repo}/actions/workflows/hamta.yml` : null; };

  // ---------- Status för molnhämtningen ----------
  let senastStartad = 0, ghCache = null, ghTid = 0;
  async function senasteKorning() {
    const r = repo();
    if (!r) return null;
    if (Date.now() - ghTid < 25000) return ghCache;
    ghTid = Date.now();
    try {
      const tok = las().github.token;
      const res = await origFetch(`https://api.github.com/repos/${r.agare}/${r.repo}/actions/workflows/hamta.yml/runs?per_page=1`,
        { headers: Object.assign({ Accept: "application/vnd.github+json" }, tok ? { Authorization: "Bearer " + tok } : {}) });
      ghCache = res.ok ? ((await res.json()).workflow_runs || [])[0] || null : null;
    } catch (e) { ghCache = null; }
    return ghCache;
  }

  async function status() {
    const s = await jsonFil("status.json", { kor: false, meddelande: "Molnet har inte hämtat några annonser än.", logg: [], aviseringar: [] });
    s.aviseringar = [];
    // Fråga GitHub bara strax efter att du själv har startat en hämtning (sparar på GitHubs gräns för anrop)
    if (Date.now() - senastStartad < 3 * 3600 * 1000) {
      const k = await senasteKorning();
      if (k && (k.status === "queued" || k.status === "in_progress" || k.status === "waiting")) {
        s.kor = true;
        s.meddelande = k.status === "queued" ? "Molnhämtningen står i kö …" : "Molnet hämtar annonser (tar 10–30 minuter) …";
      } else if (k && k.status === "completed") {
        // Publiceringen av de nya filerna tar någon minut efter att körningen är klar
        const klar = new Date(k.updated_at).getTime();
        if (s.uppdaterad && new Date(s.uppdaterad).getTime() < klar - 60000 && Date.now() - klar < 10 * 60000) {
          s.kor = true; s.meddelande = "Publicerar de nya annonserna …";
        } else if (k.conclusion && k.conclusion !== "success") {
          s.meddelande = "Senaste molnhämtningen misslyckades. Öppna Sajtstatus för detaljer.";
        }
      }
    }
    if (!s.kor && s.uppdaterad) s.klar = s.uppdaterad;
    return s;
  }

  async function startaHamtning() {
    const d = las(), r = repo();
    if (r && d.github.token) {
      try {
        const res = await origFetch(`https://api.github.com/repos/${r.agare}/${r.repo}/actions/workflows/hamta.yml/dispatches`, {
          method: "POST", body: JSON.stringify({ ref: d.github.gren || "main" }),
          headers: { Accept: "application/vnd.github+json", Authorization: "Bearer " + d.github.token, "Content-Type": "application/json" } });
        if (res.status === 204) { senastStartad = Date.now(); ghTid = 0; return { startad: true }; }
        alert("GitHub tog inte emot startkommandot (" + res.status + "). Kontrollera nyckeln under Inställningar → Molnhämtning.");
      } catch (e) { alert("Kunde inte nå GitHub: " + e.message); }
      return { startad: false };
    }
    const sida = actionsSida();
    const text = "Molnet hämtar nya annonser automatiskt två gånger per dygn (ca 05 och 13).\n\n" +
      (sida ? "Vill du hämta nu? Tryck OK, så öppnas GitHub. Tryck där på \"Run workflow\" och sedan den gröna knappen \"Run workflow\".\n\n" +
              "Tips: lägg in en GitHub-nyckel under Inställningar → Molnhämtning, så startar knappen hämtningen direkt."
            : "");
    if (sida && confirm(text)) { senastStartad = Date.now(); ghTid = 0; window.open(sida, "_blank"); }
    else if (!sida) alert(text);
    return { startad: !!sida };
  }

  // ---------- API ----------
  async function api(sokvag, init) {
    const metod = ((init && init.method) || "GET").toUpperCase();
    const url = new URL(sokvag, location.href);
    const vag = url.pathname.replace(/^.*\/api\//, "/api/");
    const d = las();

    if (metod === "GET") {
      if (vag === "/api/annonser") {
        const lista = await jsonFil("annonser.json", []);
        lista.forEach(a => {
          const f = d.favoriter[a.id];
          a.fav = !!f; a.anteckning = f ? f.anteckning : null;
          a.salj_pris = d.kalkyl[a.id] ?? null;
        });
        return svar(lista);
      }
      if (vag === "/api/annons") {
        const id = url.searchParams.get("id");
        return svar(await jsonFil("detalj/" + encodeURIComponent(id) + ".json", { bilder: [], text: "" }));
      }
      if (vag === "/api/installningar") {
        const i = await jsonFil("installningar.json", { installningar: {}, sajter: [] });
        Object.assign(i.installningar, d.inst);
        i.sajter.forEach(s => { const o = d.sajter[s.id]; if (o && o.egen_avgift_procent != null) s.egen_avgift_procent = o.egen_avgift_procent; });
        return svar(i);
      }
      if (vag === "/api/bevakningar") return svar(d.bevakningar);
      if (vag === "/api/koplogg") return svar([...d.koplogg].sort((a, b) => (b.kopdatum || "").localeCompare(a.kopdatum || "") || b.id - a.id));
      if (vag === "/api/status") return svar(await status());
      if (vag === "/api/konkurs") {
        const k = await jsonFil("konkurs.json", { poster: [], kallor: [], logg: [] });
        k.poster = k.poster.map(p => Object.assign(p, d.konkurs[p.id] || {}))
          .filter(p => !p.dold);
        return svar(k);
      }
      return svar({ fel: "okänd" }, 404);
    }

    const b = kropp(init);
    switch (vag) {
      case "/api/hamta":
      case "/api/konkurs/hamta":
        return svar(await startaHamtning());
      case "/api/favorit":
        if (b.pa) d.favoriter[b.id] = { anteckning: b.anteckning || (d.favoriter[b.id] || {}).anteckning || "", tillagd: nu().slice(0, 16) };
        else delete d.favoriter[b.id];
        break;
      case "/api/kalkyl":
        if (b.salj_pris) d.kalkyl[b.id] = Number(b.salj_pris); else delete d.kalkyl[b.id];
        break;
      case "/api/bevakningar":
        if (b.id) { const x = d.bevakningar.find(v => v.id === b.id); if (x) Object.assign(x, { namn: b.namn, filter: b.filter }); }
        else d.bevakningar.push({ id: nyId(d), namn: b.namn, filter: b.filter, skapad: nu(), senast_visad: nu(), senast_aviserad: nu() });
        break;
      case "/api/bevakningar/ta-bort":
        d.bevakningar = d.bevakningar.filter(v => v.id !== b.id); break;
      case "/api/bevakningar/visad": {
        const x = d.bevakningar.find(v => v.id === b.id); if (x) x.senast_visad = nu(); break;
      }
      case "/api/koplogg":
        if (b.id) { const i = d.koplogg.findIndex(k => k.id === b.id); if (i >= 0) d.koplogg[i] = Object.assign(d.koplogg[i], b); }
        else d.koplogg.push(Object.assign({}, b, { id: nyId(d) }));
        break;
      case "/api/koplogg/ta-bort":
        d.koplogg = d.koplogg.filter(k => k.id !== b.id); break;
      case "/api/konkurs/markera":
        if (b.id === "*") {
          // Gäller alla poster som finns just nu
          const k = await jsonFil("konkurs.json", { poster: [] });
          k.poster.forEach(p => { d.konkurs[p.id] = Object.assign(d.konkurs[p.id] || {}, { [b.falt]: Number(b.varde ?? 1) }); });
        } else d.konkurs[b.id] = Object.assign(d.konkurs[b.id] || {}, { [b.falt]: Number(b.varde ?? 1) });
        break;
      case "/api/installningar":
        Object.entries(b.installningar || {}).forEach(([k, v]) => { if (k !== "anthropic_api_nyckel") d.inst[k] = v; });
        (b.sajter || []).forEach(s => { d.sajter[s.id] = { egen_avgift_procent: Number(s.egen_avgift_procent) || 0 }; });
        break;
      case "/api/uppskatta":
        throw new Error("uppskattning av mått finns bara i PC-versionen. Skriv in måtten själv i containertabellen");
      default:
        return svar({ fel: "okänd" }, 404);
    }
    spara(d);
    return svar({ ok: true });
  }

  window.fetch = function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    if (/^\/api\/|\/api\//.test(url) && !/api\.github\.com/.test(url)) return api(url, init);
    return origFetch(input, init);
  };

  // ---------- Säkerhetskopia och molninställningar ----------
  window.scandoraMoln = {
    exportera() {
      const blob = new Blob([JSON.stringify(las(), null, 1)], { type: "application/json" });
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = "Scandora Maskinsök – mina data " + nu().slice(0, 10) + ".json";
      document.body.appendChild(a); a.click(); a.remove();
    },
    importera() {
      const inp = document.createElement("input"); inp.type = "file"; inp.accept = "application/json,.json";
      inp.onchange = async () => {
        try {
          const d = JSON.parse(await inp.files[0].text());
          if (!d || typeof d !== "object" || !("favoriter" in d)) throw new Error("filen är inte en säkerhetskopia från Maskinsök");
          if (!confirm("Ersätta allt som är sparat på den här enheten med säkerhetskopian?")) return;
          spara(Object.assign(tom(), d)); location.reload();
        } catch (e) { alert("Kunde inte läsa säkerhetskopian: " + e.message); }
      };
      inp.click();
    },
    sparaGithub() {
      const d = las();
      d.github = { token: document.getElementById("ghToken").value.trim(), gren: document.getElementById("ghGren").value.trim() || "main",
                   agare: document.getElementById("ghAgare").value.trim(), repo: document.getElementById("ghRepo").value.trim() };
      if (!d.github.agare || !d.github.repo) { delete d.github.agare; delete d.github.repo; }
      spara(d);
    },
    fyllGithub() {
      const d = las(), r = repo() || {};
      document.getElementById("ghToken").value = d.github.token || "";
      document.getElementById("ghGren").value = d.github.gren || "main";
      document.getElementById("ghAgare").value = d.github.agare || r.agare || "";
      document.getElementById("ghRepo").value = d.github.repo || r.repo || "";
    }
  };

  // ---------- Anpassningar av sidan för iPhone/iPad ----------
  document.addEventListener("DOMContentLoaded", () => {
    // Filterpanelen fälls ihop på smala skärmar
    const aside = document.querySelector("main > aside");
    if (aside) {
      const knapp = document.createElement("button");
      knapp.id = "filterKnapp"; knapp.type = "button"; knapp.textContent = "Filter och sortering ▾";
      knapp.onclick = () => { const oppen = aside.classList.toggle("oppen"); knapp.textContent = oppen ? "Dölj filter ▴" : "Filter och sortering ▾"; };
      aside.parentNode.insertBefore(knapp, aside);
    }

    // Inställningar: säkerhetskopia, molnhämtning och info om sajterna
    const dlg = document.getElementById("dlgInst");
    if (dlg) {
      const kropp = dlg.querySelector(".kropp") || dlg;
      const sektion = document.createElement("div");
      sektion.innerHTML = `
        <h3>iPhone/iPad: dina data</h3>
        <p class="hjalp">Stjärnor, anteckningar, säljpriser, bevakningar, köplogg och dina inställningar sparas bara på den här enheten.
          Ta en säkerhetskopia ibland, och använd den för att flytta dina data till en annan enhet.</p>
        <p><button type="button" onclick="scandoraMoln.exportera()">Spara säkerhetskopia</button>
           <button type="button" onclick="scandoraMoln.importera()">Läs in säkerhetskopia</button></p>
        <h3>Molnhämtning (GitHub)</h3>
        <p class="hjalp">Annonserna hämtas av GitHub två gånger per dygn. Vilka sajter som hämtas styrs av filen maskinsok/config.json i GitHub,
          inte av kryssrutorna ovan. Vill du att knappen "Hämta nya annonser" startar hämtningen direkt, skapa en GitHub-nyckel
          (fine-grained token med behörigheten <i>Actions: Read and write</i> för repot) och klistra in den här.</p>
        <div class="falt"><label>GitHub-nyckel</label><input id="ghToken" type="password" autocomplete="off" placeholder="github_pat_…"></div>
        <div class="falt"><label>GitHub-användare</label><input id="ghAgare" autocapitalize="off"></div>
        <div class="falt"><label>Repo</label><input id="ghRepo" autocapitalize="off"></div>
        <div class="falt"><label>Gren</label><input id="ghGren" autocapitalize="off"></div>`;
      kropp.appendChild(sektion);
      dlg.addEventListener("close", () => scandoraMoln.sparaGithub());
      new MutationObserver(() => { if (dlg.open) scandoraMoln.fyllGithub(); }).observe(dlg, { attributes: true, attributeFilter: ["open"] });
      const nyckelFalt = document.getElementById("iNyckel");
      if (nyckelFalt) { const f = nyckelFalt.closest(".falt") || nyckelFalt.parentElement; if (f) f.style.display = "none"; }
    }
  });

  // Offline-stöd och snabbare start
  if ("serviceWorker" in navigator) navigator.serviceWorker.register("sw.js").catch(() => {});
})();
