/* ============================================================
   KLASICKÁ LOTERIE – společný renderer stránky
   Vykresluje FREE i PRO obsah z payloadu skriptu
   loterie/vypocet_klasik.py (Eurojackpot, Extra renta,
   Mini renta, Mega Maxa).

   Vyžaduje: window.LOTERIE nastavenou stránkou + js/sdilene.js
   Očekává v HTML: #totalDrawsBadge, #sourceStatus, #cardsGrid,
   #btnRefresh, #authStatusBadge (+ auth tlačítka ze sdilene.js)
   ============================================================ */

(function () {
  "use strict";

  let _mmLastData = null;
  let _mmZnovu = null;
  let _mmRezim = "vše";
  let _mmDenWired = false;

  window.nactiDataLoterie = async function () {
    const LOTERIE = window.LOTERIE;
    const INFO = window.LOTERIE_INFO[LOTERIE] || {};
    const badge = document.getElementById("totalDrawsBadge");
    const status = document.getElementById("sourceStatus");
    const btnRefresh = document.getElementById("btnRefresh");
    if (btnRefresh) { btnRefresh.disabled = true; btnRefresh.textContent = "↻ Načítám…"; }

    const paywall = (text) => window.vykresliPaywall(
      `🔒 Kompletní analytika ${INFO.nazev || ""} je pro předplatitele`,
      text || "Rozbor tahu, Markovovi následníci, vlna & momentum, Sniper, turnaj strategií (2 sloupce), odchylky přechodů i poziční analýzu odemkne samostatné předplatné této loterie."
    );

    function tahStripka(tahy, extraNazev) {
      return `<div class="draw-strip">` + (tahy || []).map((t) => `
        <div class="draw-box">
          <div class="draw-meta"><span>${t.datum}</span><strong>${t.cas || "tah"}</strong></div>
          <div>${window.kouleRadek(t.cisla)}</div>
          ${(t.extra && t.extra.length) ? `<div style="margin-top:0.3rem;">${extraNazev ? `<small style="color:var(--text-dim);">${extraNazev}: </small>` : ""}${window.kouleRadek(t.extra, "extra")}</div>` : ""}
        </div>`).join("") + `</div>`;
    }

    // ================================================================
    //  Kontrola vlastních čísel z posledního tahu (interaktivní)
    // ================================================================
    function renderKontrola(k) {
      if (!k) return "";
      const posl = (k.posledni_tah || {});
      const poslCisla = posl.cisla || [];
      const kouleBtn = (x) => {
        const drawn = poslCisla.includes(x.cislo) ? " drawn" : "";
        return `<button type="button" class="kball${drawn}" data-c="${x.cislo}" title="${x.posledni_vyskyt ? "naposledy " + x.posledni_vyskyt + " (gap " + x.gap + ")" : "ještě nepadlo"}">${x.cislo}</button>`;
      };
      return `
        <div class="card span-full" id="kontrolaKarta">
          <h2>🎟️ Kontrola vlastních čísel <small style="color:var(--text-dim)">— z posledního tahu</small></h2>
          <div class="popis">Poslední tah (<b>${posl.datum || "?"}</b>): ${window.kouleRadek(poslCisla, "sm")}${(posl.extra || []).length ? ` ${window.kouleRadek(posl.extra, "extra sm")}` : ""}</div>
          <div class="popis" style="margin-top:0.5rem;">Klikni na svá čísla (max 7) — <span style="color:var(--green);">zelený rámeček</span> = padlo v posledním tahu:</div>
          <div class="kgrid" id="kGrid">${(k.cisla_info || []).map(kouleBtn).join("")}</div>
          <div class="popis" style="margin-top:0.6rem;">Vybráno: <b id="kPocet">0</b>/7 · <button type="button" class="btn-outline" id="kClear" style="padding:0.2rem 0.6rem;">Vyčistit</button></div>
          <div id="kVysledek"></div>
        </div>`;
    }

    function wireKontrola(k) {
      const karta = document.getElementById("kontrolaKarta");
      if (!karta || !k) return;
      const MAX = 7;
      const LS = `kontrola_${window.LOTERIE}`;
      let vybrane = new Set();
      try { vybrane = new Set(JSON.parse(localStorage.getItem(LS) || "[]").filter(Number)); } catch (e) { /* ignoruj */ }
      const infoMap = {};
      (k.cisla_info || []).forEach((x) => { infoMap[x.cislo] = x; });
      const poslCisla = ((k.posledni_tah || {}).cisla) || [];

      const balls = karta.querySelectorAll(".kball");
      const pocet = document.getElementById("kPocet");
      const vysledek = document.getElementById("kVysledek");

      function uloz() { try { localStorage.setItem(LS, JSON.stringify([...vybrane])); } catch (e) { /* ignoruj */ } }

      function prekresliVysledek() {
        const sel = [...vybrane].sort((a, b) => a - b);
        if (!sel.length) { vysledek.innerHTML = ""; return; }
        const trefy = sel.filter((c) => poslCisla.includes(c));
        const radky = sel.map((c) => {
          const x = infoMap[c] || {};
          const padl = poslCisla.includes(c);
          return `<tr>
            <td>${window.koule(c, "sm")}</td>
            <td>${padl ? '<b style="color:var(--green);">✓ padlo</b>' : '<span style="color:var(--text-dim);">✗</span>'}</td>
            <td>gap <b>${x.gap != null ? x.gap : "?"}</b> t.</td>
            <td>${x.posledni_vyskyt || "—"}</td>
            <td>${x.pocet != null ? x.pocet + "×" : ""}</td></tr>`;
        }).join("");
        vysledek.innerHTML = `
          <div class="popis" style="margin-top:0.5rem;">Trefa: <b style="color:${trefy.length ? "var(--green)" : "var(--text-dim)"};">${trefy.length} z ${sel.length}</b></div>
          <div style="overflow-x:auto;"><table><tbody>${radky}</tbody></table></div>`;
      }

      function aktualizuj() {
        balls.forEach((b) => b.classList.toggle("vybrano", vybrane.has(+b.dataset.c)));
        if (pocet) pocet.textContent = String(vybrane.size);
        prekresliVysledek();
      }

      balls.forEach((b) => b.addEventListener("click", () => {
        const c = +b.dataset.c;
        if (vybrane.has(c)) vybrane.delete(c);
        else if (vybrane.size < MAX) vybrane.add(c);
        else return;
        uloz();
        aktualizuj();
      }));
      const clear = document.getElementById("kClear");
      if (clear) clear.addEventListener("click", () => { vybrane.clear(); uloz(); aktualizuj(); });
      aktualizuj();
    }

    function wireRezimy(v) {
      const telo = document.getElementById("rezimyTelo");
      const bar = document.getElementById("rezimySort");
      if (!telo || !bar || !v) return;
      const REZIM_BARVY = {
        "ROZJETA VLNA": "var(--green)", "ZDRAVY NAVRAT": "var(--blue)",
        "ZMRZLE": "var(--red)", "UTLUM": "var(--amber)",
      };
      const REZIM_PORADI = { "ROZJETA VLNA": 0, "ZDRAVY NAVRAT": 1, "UTLUM": 2, "ZMRZLE": 3 };
      const radky = v.tabulka || [];
      let aktivni = "rezim";

      const radekHTML = (x) => `
        <tr><td>${window.koule(x.cislo)}</td>
        <td style="color:${REZIM_BARVY[x.rezim] || "var(--text-dim)"}; font-weight:600; font-size:0.78rem;">${x.rezim}</td>
        <td>${x.ema}</td><td>${x.mom > 0 ? "+" : ""}${x.mom}</td>
        <td>${x.hazard}</td><td>${x.gap}</td><td>${x.avg_gap}</td>
        <td><b>${x.skore}</b></td></tr>`;

      function serazenaData(klic) {
        const kopie = [...radky];
        if (klic === "rezim") {
          kopie.sort((a, b) => (((REZIM_PORADI[a.rezim] ?? 9) - (REZIM_PORADI[b.rezim] ?? 9)) || (b.skore - a.skore)));
        } else if (klic === "cislo") {
          kopie.sort((a, b) => a.cislo - b.cislo);
        } else {
          kopie.sort((a, b) => (((b[klic] || 0) - (a[klic] || 0)) || (a.cislo - b.cislo)));
        }
        return kopie;
      }

      function prekresli() {
        telo.innerHTML = serazenaData(aktivni).map(radekHTML).join("");
      }

      bar.querySelectorAll(".sort-btn").forEach((btn) => {
        btn.addEventListener("click", () => {
          aktivni = btn.dataset.sort;
          bar.querySelectorAll(".sort-btn").forEach((b) => b.classList.toggle("active", b === btn));
          prekresli();
        });
      });
      prekresli();
    }

    function _mmLabels() {
      if (window.LOTERIE === "extrarenta") {
        return {
          "vše": "Celá historie",
          "pondělí": "Pouze pondělní losování",
          "čtvrtek": "Pouze čtvrteční losování",
          "sobota": "Pouze sobotní losování",
        };
      }
      return {
        "vše": "Celá historie",
        "čtvrtek": "Pouze čtvrteční losování",
        "neděle": "Pouze nedělní losování",
      };
    }

    function syncMmDenBar(zobrazit, d, aktivniRezim, view) {
      const bar = document.getElementById("denBar");
      if (!bar) return;
      const rt = (d && d.retezce && typeof d.retezce === "object") ? d.retezce : null;
      if (!zobrazit || !rt) { bar.style.display = "none"; return; }
      bar.style.display = "flex";
      const labels = _mmLabels();
      bar.querySelectorAll("[data-den]").forEach((btn) => {
        const k = btn.getAttribute("data-den");
        btn.classList.toggle("active", k === aktivniRezim);
        btn.disabled = !(rt && rt[k]) && k !== "vše";
        const lbl = labels[k];
        if (lbl) btn.textContent = lbl;
      });
      const info = document.getElementById("denInfo");
      if (info) {
        info.textContent = `${labels[aktivniRezim] || "Celá historie"} • ${(view.celkem_tahu || 0).toLocaleString("cs-CZ")} tahů`;
      }
    }

    function wireMmDenBar() {
      if (_mmDenWired) return;
      const bar = document.getElementById("denBar");
      if (!bar) return;
      _mmDenWired = true;
      bar.querySelectorAll("[data-den]").forEach((btn) => {
        btn.addEventListener("click", () => {
          const k = btn.getAttribute("data-den");
          if (!k || k === _mmRezim) return;
          const rt = _mmLastData && _mmLastData.retezce;
          if (rt && !rt[k]) return;
          if (!rt && k !== "vše") return;
          _mmRezim = k;
          if (_mmZnovu) _mmZnovu();
        });
      });
    }

    function renderFREE(freeData) {
      const grid = document.getElementById("cardsGrid");
      const MM = LOTERIE === "megamaxa";
      const HAS_RETEZCE = MM || LOTERIE === "extrarenta";
      _mmLastData = freeData;
      _mmZnovu = () => renderFREE(freeData);

      const maRetezce = HAS_RETEZCE && freeData.retezce && typeof freeData.retezce === "object";
      const aktivniRezim = (maRetezce && freeData.retezce[_mmRezim]) ? _mmRezim : "vše";
      _mmRezim = aktivniRezim;
      const src = (maRetezce && freeData.retezce[aktivniRezim]) ? freeData.retezce[aktivniRezim] : freeData;
      const view = Object.assign({}, freeData, src);
      wireMmDenBar();
      syncMmDenBar(HAS_RETEZCE, freeData, aktivniRezim, view);
      if (MM && badge) {
        badge.textContent = `${(view.celkem_tahu || 0).toLocaleString("cs-CZ")} tahů`;
      }
      const rozsahTxt = aktivniRezim === "čtvrtek" ? "pouze čtvrtek" : (aktivniRezim === "neděle" ? "pouze neděle" : (aktivniRezim === "pondělí" ? "pouze pondělí" : (aktivniRezim === "sobota" ? "pouze sobota" : "celá historie")));

      const top = view.top_nejcastejsi || [];
      const bot = view.nejmene_tazene || [];
      const gapy = view.nejdelsi_gapy || [];
      grid.innerHTML = `
        ${renderKontrola(view.kontrola)}
        <div class="card span-full">
          <h2>📅 Poslední tahy</h2>
          ${tahStripka(view.historie_2)}
        </div>
        <div class="card">
          <h2>🔥 Nejčastěji tažená <small style="color:var(--text-dim)">(${rozsahTxt})</small></h2>
          ${top.map((x) => `<span class="pill">${window.koule(x.cislo, "sm")}<b>${x.pocet}×</b></span>`).join("")}
        </div>
        <div class="card">
          <h2>❄️ Nejméně tažená <small style="color:var(--text-dim)">(${rozsahTxt})</small></h2>
          ${bot.map((x) => `<span class="pill">${window.koule(x.cislo, "sm")}<b>${x.pocet}×</b></span>`).join("")}
        </div>
        <div class="card">
          <h2>⏳ Nejdelší gap <small style="color:var(--text-dim)">(nejdéle nepadlá)</small></h2>
          ${gapy.length ? gapy.map((x) => `<span class="pill">${window.koule(x.cislo, "sm")}<b>${x.mezera} t.</b></span>`).join("") : "—"}
        </div>
        <div class="card span-full">${paywall(LOTERIE === "megamaxa"
          ? "Předplatné Mega Maxy odemkne: rozbor posledního tahu, Markovovy následníce, ortogonální rozpis 9 čísel, ML logistickou regresi a FFT spektrální analýzu cyklů, křížový konsenzus 10 sledovaných sekcí, základní konsenzus, HOT/COLD výběr, nejčastější dvojice a statistiky Mega čísla, EMA trendy a momentum, sedminy, vlna & momentum a režimy všech 49 čísel."
          : "Rozbor tahu, Markovovi následníci, vlna & momentum, Sniper, turnaj strategií (2 sloupce), odchylky přechodů i poziční analýza.")}</div>`;
    }

    function renderPRO(d) {
      const grid = document.getElementById("cardsGrid");
      const LOTERIE = window.LOTERIE;
      const MM = LOTERIE === "megamaxa"; // Mega Maxa: čistší profil bez kosmetiky
      const HAS_RETEZCE = MM || LOTERIE === "extrarenta";
      _mmLastData = d;
      _mmZnovu = () => renderPRO(d);

      // Mega Maxa: volba řetězce v liště #denBar nad mřížkou (vzor Eurojackpot / Sportka)
      const maRetezce = HAS_RETEZCE && d.retezce && typeof d.retezce === "object";
      const aktivniRezim = (maRetezce && d.retezce[_mmRezim]) ? _mmRezim : "vše";
      _mmRezim = aktivniRezim;
      const src = (maRetezce && d.retezce[aktivniRezim]) ? d.retezce[aktivniRezim] : d;
      // sloučíme meta z kořene (název/pravidla) s daty vybraného řetězce
      const view = Object.assign({}, d, src);

      const s = view.statistiky || {};
      const p = view.predikce || {};
      const g = view.gapy || {};
      const extraNazev = (view.pravidla || d.pravidla || {}).extra_nazev;
      const cards = [];
      let mmRezimyData = null;
      let mmRezimyRadek = null;

      wireMmDenBar();
      syncMmDenBar(maRetezce, d, aktivniRezim, view);
      if (maRetezce && badge) {
        badge.textContent = `${(view.celkem_tahu || 0).toLocaleString("cs-CZ")} tahů`;
      }

      // ---- Rozbor posledního tahu (ER/MR) ----
      if (view.rozbor_posledniho_tahu) {
        const rz = view.rozbor_posledniho_tahu;
        const rowsR = (rz.detail || []).map((x) => `
          <tr><td>${window.koule(x.cislo)}</td>
          <td>#${x.poradi_freq} <small>(${x.celkem_padlo}×)</small></td>
          <td><b>${x.gap_pred_tahem != null ? x.gap_pred_tahem : "—"}</b></td>
          <td>${x.nejsilnejsi_prechod ? `${window.koule(x.nejsilnejsi_prechod.na, "extra sm")} <small>(${x.nejsilnejsi_prechod.pocet}×)</small>` : "—"}</td></tr>`).join("");
        cards.push(`
          <div class="card span-full">
            <h2>🔍 Rozbor posledního tahu</h2>
            <div class="popis">Datum: <b>${rz.datum || "?"}</b></div>
            <div style="margin:0.4rem 0 0.7rem;">${window.kouleRadek(rz.cisla || [])}${(rz.extra || []).length ? ` ${(view.pravidla || d.pravidla || {}).extra_nazev ? `<small style="color:var(--text-dim);">${(view.pravidla || d.pravidla || {}).extra_nazev}: </small>` : ""}${window.kouleRadek(rz.extra, "extra")}` : ""}</div>
            <div style="overflow-x:auto;">
            <table><thead><tr><th>Číslo</th><th>Pořadí frekv.</th><th>Gap před tahem</th><th>Nejsilnější přechod</th></tr></thead>
            <tbody>${rowsR}</tbody></table></div>
          </div>`);
      }

      // ---- Markovovi následníci (po posledním tahu) ----
      if (view.markov_posledni && view.markov_posledni.length) {
        cards.push(`
          <div class="card">
            <h2>➡️ Markovovi následníci (po posledním tahu)</h2>
            <div class="popis">Nejčastější pokračování čísel z posledního tahu v dalším tahu.</div>
            ${(view.markov_posledni || []).map((m) => `
              <div style="margin:0.35rem 0;">
                ${window.koule(m.z)} → ${(m.naslednici || []).map((n) => window.koule(n.cislo, "extra") + `<small style="color:var(--text-dim);">(${n.pocet}×) </small>`).join("")}
              </div>`).join("")}
          </div>`);
      }

      // ---- 1. Odchylky přechodů od rovnoměrnosti (ER/MR profil) ----
      if (view.prechody_odchylky) {
        const pd = view.prechody_odchylky;
        const radekP = (x) => `<tr>
          <td>${window.koule(x.a, "sm")} → ${window.koule(x.b, "sm")}</td>
          <td><b>${x.pocet}×</b></td><td>${x.ocekavano}×</td>
          <td><b style="color:${x.index >= 1 ? "var(--green)" : "var(--red)"};">${x.index}×</b></td>
          <td>${x.z > 0 ? "+" : ""}${x.z}</td></tr>`;
        const hlavaP = `<thead><tr><th>Přechod a→b</th><th>Pozor.</th><th>Oček.</th><th>Index</th><th>z</th></tr></thead>`;
        const prameny = (pd.atypicke_prameny || []).map((x) =>
          `<span class="pill">${window.koule(x.cislo, "sm")}<small>Σz ${x.suma_z}</small></span>`).join("");
        const cile = (pd.atypicke_cile || []).map((x) =>
          `<span class="pill">${window.koule(x.cislo, "sm")}<small>Σz ${x.suma_z}</small></span>`).join("");
        cards.push(`
          <div class="card sekce span-full">
            <h2>⚡ Odchylky přechodů od rovnoměrnosti</h2>
            <div class="popis">
              Markovovy přechody a→b mezi sousedními tahy vs očekávaná hodnota
              uniformního losování (${pd.ocekavano_par}× na pár, celkem ${pd.pocet_prechodu.toLocaleString("cs-CZ")} přechodů).
              Index &gt; 1 = častější než očekávání, z = odchylka v směrodatných odchylkách.
            </div>
            <div class="dva-sloupce">
              <div style="overflow-x:auto;">
                <div class="popis" style="font-weight:600;">🔥 Horké přechody (nejčastější nad očekáváním):</div>
                <table>${hlavaP}<tbody>${(pd.hot || []).map(radekP).join("")}</tbody></table>
              </div>
              <div style="overflow-x:auto;">
                <div class="popis" style="font-weight:600;">❄️ Studené přechody (nejvíc pod očekáváním):</div>
                <table>${hlavaP}<tbody>${(pd.cold || []).map(radekP).join("")}</tbody></table>
              </div>
            </div>
            <div class="popis" style="margin-top:0.7rem;">➡️ Nejatypičtější prameny (přesypávají víc, Σ z): ${prameny}</div>
            <div class="popis" style="margin-top:0.4rem;">⬅️ Nejatypičtější cíle (přijímají víc, Σ z): ${cile}</div>
          </div>`);
      }

      // ---- 2. Poziční analýza (ER/MR profil) ----
      if (view.pozicni_analyza) {
        const pa = view.pozicni_analyza;
        const radekPoz = (z) => (z || []).map((x) => `
          <tr><td><b>${x.pozice}.</b></td>
          <td>${(x.top || []).map((t) => `${window.koule(t.cislo, "sm")} <small>${t.pocet}× (${t.podil_pct}%)</small>`).join(" ")}</td></tr>`).join("");
        const hlavaPoz = `<thead><tr><th style="width:60px">Pozice</th><th>Nejčastější čísla</th></tr></thead>`;
        cards.push(`
          <div class="card sekce span-full">
            <h2>📊 Poziční analýza</h2>
            <div class="popis">Nejčastější čísla na jednotlivých pozicích (${pa.n} tahů). Seřazená pozice = vzestupné pořadí v tahu; pořadí tažení = místo v sledu z osudu.</div>
            <div class="dva-sloupce">
              <div style="overflow-x:auto;">
                <div class="popis" style="font-weight:600;">🔢 Seřazená pozice (vzestupně 1 → ${((pa.serazene || []).length)}):</div>
                <table>${hlavaPoz}<tbody>${radekPoz(pa.serazene)}</tbody></table>
              </div>
              <div style="overflow-x:auto;">
                ${pa.poradi_tazeni ? `
                <div class="popis" style="font-weight:600;">🎯 Pořadí tažení z osudu (1. – ${((pa.poradi_tazeni || []).length)}. míček):</div>
                <table>${hlavaPoz}<tbody>${radekPoz(pa.poradi_tazeni)}</tbody></table>` : ""}
              </div>
            </div>
          </div>`);
      }

      // ---- Ortogonální rozpis (Mega Maxa): 3 pilíře bez duplicit ----
      if (MM && view.vlna_momentum && view.vlna_momentum["vše"] && (view.vlna_momentum["vše"].tabulka || []).length) {
        const rows = view.vlna_momentum["vše"].tabulka;
        // kolikrát je číslo následníkem čísel Z posledního tahu (Markov zdroje)
        const mkv = {};
        (view.markov_posledni || []).forEach((m) => (m.naslednici || []).forEach((n) => {
          mkv[n.cislo] = (mkv[n.cislo] || 0) + n.pocet;
        }));
        const used = new Set();
        const t1 = rows.slice().sort((a, b) => b.ema - a.ema || b.skore - a.skore).slice(0, 3);
        t1.forEach((x) => used.add(x.cislo));
        const t2 = rows.filter((x) => !used.has(x.cislo))
          .sort((a, b) => ((mkv[b.cislo] || 0) - (mkv[a.cislo] || 0)) || (b.skore - a.skore))
          .slice(0, 3);
        t2.forEach((x) => used.add(x.cislo));
        const cold = rows.filter((x) => !used.has(x.cislo))
          .sort((a, b) => b.gap - a.gap || b.hazard - a.hazard)
          .slice(0, 3);
        const zdroj = view.rozbor_posledniho_tahu || {};
        const sloupec = (nazev, cisla, barva) => `
          <div style="border:1px solid rgba(56,189,248,0.25); border-radius:10px; padding:0.6rem 0.8rem; background:rgba(56,189,248,0.05);">
            <div style="font-size:0.75rem; font-weight:700; margin-bottom:0.45rem;">${nazev}</div>
            <div class="balls-row" style="justify-content:center;">${window.kouleRadek(cisla, barva)}</div>
          </div>`;
        cards.push(`
          <div class="card">
            <h2>🧭 Ortogonální rozpis (9 unikátních čísel)</h2>
            <div class="popis">Tři nezávislé pilíře po třech číslech bez duplicit: EMA vlna,
            Markovovi následníci po posledním tahu a COLD mezery — ortogonální tiket Mega Maxy.</div>
            <div class="popis" style="margin:0.4rem 0 0.6rem;">Zdrojový tah
              (${zdroj.datum || "?"}): ${window.kouleRadek(zdroj.cisla || [])}
              ${(zdroj.extra || []).length ? `<small style="color:var(--text-dim);">Mega: </small>${window.kouleRadek(zdroj.extra, "extra")}` : ""}
            </div>
            <div style="display:grid; grid-template-columns:repeat(auto-fit, minmax(105px, 1fr)); gap:0.5rem;">
              ${sloupec("T1 · EMA", t1.map((x) => x.cislo), "green")}
              ${sloupec("T2 · Markov", t2.map((x) => x.cislo), "blue")}
              ${sloupec("D1 · COLD", cold.slice(0, 3).map((x) => x.cislo), "gold")}
            </div>
          </div>`);
      }

      // ---- ML Logistická regrese (L2) & FFT cykly (Mega Maxa) ----
      if (MM && view.ml_fft) {
        const mf = view.ml_fft;
        const mlRadky = (mf.ml_top || []).map((x) => `
          <tr><td>${window.koule(x.cislo, "sm")}</td><td><b>${x.pravd_pct} %</b></td></tr>`).join("");
        const fftRadky = (mf.fft_top || []).map((x) => `
          <tr><td>${window.koule(x.cislo, "sm")}</td><td>~${x.perioda} tahů</td>
          <td>${x.sila_pct} %</td><td>${x.gap}</td></tr>`).join("");
        cards.push(`
          <div class="card span-full">
            <h2>🤖 ML Logistická regrese (L2 regularizace) &amp; FFT Spektrální analýza cyklů</h2>
            <div class="popis">${mf.popis || ""}</div>
            <div class="dva-sloupce">
              <div>
                <div class="popis" style="font-weight:600; margin-bottom:0.4rem;">ML top 6 (regrese pro příští tah):</div>
                <div style="margin-bottom:0.6rem;">${window.kouleRadek(mf.ml_sloupec)}</div>
                <div class="popis" style="margin-bottom:0.3rem;">Pravděpodobnosti (walk-forward skóre Ø ${mf.ml_score} zásahu/tah):</div>
                <table><thead><tr><th>Číslo</th><th>Pravd.</th></tr></thead><tbody>${mlRadky}</tbody></table>
              </div>
              <div>
                <div class="popis" style="font-weight:600; margin-bottom:0.4rem;">FFT cykly (nejvyšší síla):</div>
                <table><thead><tr><th>Číslo</th><th>Perioda</th><th>Síla</th><th>Gap</th></tr></thead><tbody>${fftRadky}</tbody></table>
              </div>
            </div>
          </div>`);
      }

      // ---- Křížový konsenzus 10 sekcí (Mega Maxa) ----
      if (MM && view.krizovy_konsenzus) {
        const kk = view.krizovy_konsenzus;
        const nazvySekci = (c) => (kk.sekce || [])
          .filter((s) => (s.cisla || []).includes(c))
          .map((s) => s.nazev).join(" · ");
        const radkyKK = (kk.detail || []).map((x) => `
          <tr><td>${window.koule(x.cislo)}</td>
          <td><b>${x.body}</b></td>
          <td>${x.sekci}/10</td>
          <td>${x.gap != null ? x.gap : "—"}</td>
          <td style="font-size:0.72rem; color:var(--text-dim);">${nazvySekci(x.cislo)}</td></tr>`).join("");
        cards.push(`
          <div class="card span-full">
            <h2>🎯 Křížový konsenzus 10 sledovaných sekcí — vyvážené váhy (EMA + Přechody + Gapy)</h2>
            <div class="popis">Syntéza 10 sekcí · Automatický vážený průnik 10 klíčových sekcí reportu
            se zesílenou regresní pojistkou dlouhých mezer (gapů) a sjednocenou vahou EMA trendů —
            křížový průnik pro příští tah.</div>
            <div style="margin:0.7rem 0;">${window.kouleRadek(kk.cisla)}</div>
            <div style="overflow-x:auto;">
            <table><thead><tr><th>Číslo</th><th>Body</th><th>Sekcí</th><th>Gap</th><th>Kde figuruje</th></tr></thead>
            <tbody>${radkyKK}</tbody></table></div>
          </div>`);
      }

      if (!MM && d.historie_10 && d.historie_10.length) {
        cards.push(`
          <div class="card span-full">
            <h2>Poslední tahy (10) · ${d.obdobi ? d.obdobi.od + " – " + d.obdobi.do : ""}</h2>
            ${tahStripka(view.historie_10, extraNazev)}
          </div>`);
      }

      cards.push(`
        <div class="card">
          <h2>🎯 Konzensus (doporučený výběr)</h2>
          <div class="popis">${(p.konsenzus || {}).popis || ""}</div>
          <div style="margin-bottom:0.6rem;">${window.kouleRadek((p.konsenzus || {}).cisla)}</div>
          <table><tbody>${((p.konsenzus || {}).detail || []).map((x) =>
            `<tr><td>${window.koule(x.cislo)}</td><td>${x.body} b.</td></tr>`).join("")}</tbody></table>
        </div>`);

      cards.push(`
        <div class="card">
          <h2>🔥 HOT / ❄️ COLD</h2>
          <div class="popis">${(p.hot || {}).popis || ""}</div>
          <div>${window.kouleRadek((p.hot || {}).cisla)}</div>
          <div class="popis" style="margin-top:0.7rem;">${(p.cold || {}).popis || ""}</div>
          <div>${window.kouleRadek((p.cold || {}).cisla)}</div>
          ${p.markov_tip ? `
          <div class="popis" style="margin-top:0.7rem;">${p.markov_tip.popis || ""}</div>
          <div>${window.kouleRadek(p.markov_tip.cisla, "extra")}</div>` : ""}
        </div>`);

      cards.push(`
        <div class="card">
          <h2>Nejčastější / nejméně tažená</h2>
          ${(s.nejcastejsi || []).map((x) => `<span class="pill">${window.koule(x.cislo, "sm")}<b>${x.pocet}×</b></span>`).join("")}
          <div class="popis" style="margin-top:0.6rem;">Nejméně:</div>
          ${(s.nejmene || []).map((x) => `<span class="pill">${window.koule(x.cislo, "sm")}<b>${x.pocet}×</b></span>`).join("")}
        </div>`);

      cards.push(`
        <div class="card">
          <h2>⏳ Nejdelší aktuální mezery</h2>
          <table><tbody>${(g.aktualni_top || []).map((x) =>
            `<tr><td>${window.koule(x.cislo)}</td><td><b>${x.mezera}</b> tahů bez výskytu</td><td>${x.hazard != null ? `hazard ${Math.round(x.hazard * 100)} %` : ""}</td></tr>`).join("")}</tbody></table>
          <div class="popis" style="margin-top:0.6rem;">Historické rekordy mezer:</div>
          ${(g.rekordy || []).slice(0, 6).map((x) =>
            `<span class="pill">${window.koule(x.cislo, "sm")}<small>rekord ${x.rekord} tahů</small></span>`).join("")}
        </div>`);

      cards.push(`
        <div class="card">
          <h2>🔗 Nejčastější dvojice</h2>
          <table><tbody>${(view.dvojice || []).map((x) =>
            `<tr><td>${window.kouleRadek(x.cisla, "sm")}</td><td><b>${x.pocet}×</b> společně</td></tr>`).join("")}</tbody></table>
        </div>`);

      if (view.extra_statistiky && view.extra_statistiky.nejcastejsi) {
        const e = view.extra_statistiky;
        cards.push(`
          <div class="card">
            <h2>⭐ ${(view.pravidla || d.pravidla || {}).extra_nazev || "Extra čísla"} (rozsah ${e.rozsah || "?"})</h2>
            ${(e.nejcastejsi || []).map((x) => `<span class="pill">${window.koule(x.cislo, "extra sm")}<b>${x.pocet}×</b></span>`).join("")}
            ${e.posledni && e.posledni.length ? `<div class="popis" style="margin-top:0.5rem;">Poslední: ${window.kouleRadek(e.posledni, "extra")}</div>` : ""}
          </div>`);
      }

      // ---- volitelné karty dle filozofie loterie (maxa rodina: MM) ----

      if (view.ema_trendy && view.ema_trendy.ema20_top) {
        cards.push(`
          <div class="card">
            <h2>📈 EMA trendy &amp; momentum</h2>
            <div class="popis">${(view.ema_trendy || {}).popis || ""}</div>
            <div class="popis">EMA 20 top:</div>
            <div>${window.kouleRadek((view.ema_trendy.ema20_top || []).slice(0, 8))}</div>
            <div class="popis" style="margin-top:0.6rem;">Momentum (EMA20 vs EMA50):</div>
            <div>${window.kouleRadek((view.ema_trendy.momentum_top || []).slice(0, 8), "extra")}</div>
          </div>`);
      }

      if (Array.isArray(view.sedminy) && view.sedminy.length) {
        cards.push(`
          <div class="card">
            <h2>🧱 Sedminy (bloky 7 čísel)</h2>
            <div class="popis">Rovnoměrnost napříč bloky 7×7 — studené bloky vs horké bloky.</div>
            <table><tbody>${(view.sedminy || []).map((s) =>
              `<tr><td>${s.blok}</td><td><b>${s.pocet}×</b></td><td>průměr ${s.prumer} / tah</td></tr>`).join("")}</tbody></table>
          </div>`);
      }

      if (!MM && Array.isArray(d.turnaj) && d.turnaj.length) {
        cards.push(`
          <div class="card span-full">
            <h2>🏆 Turnaj strategií (walk-forward)</h2>
            <div class="popis">Zpětný test: každá strategie typuje 6 čísel, měří se průměrná shoda s dalším tahem. Náhoda = 0,7347.</div>
            <table><thead><tr><th>#</th><th>Strategie</th><th>Průměr tref</th><th>Odchylka</th><th>3+ trefy</th><th>Bodů</th></tr></thead>
            <tbody>${(view.turnaj || []).map((t, i) => `
              <tr${i === 0 ? ' style="color:var(--accent); font-weight:700;"' : ""}>
                <td>${i + 1}.</td><td>${t.strategie}</td><td><b>${(t.prumer || 0).toFixed(4)}</b></td>
                <td>${(t.odchylka || 0) >= 0 ? "+" : ""}${(t.odchylka || 0).toFixed(4)}</td>
                <td>${t.ge3 || 0}×</td><td>${t.n || 0}</td></tr>`).join("")}</tbody></table>
          </div>`);
      }

      // ---- Vlna & Momentum (sdílený modul, dle losovací politiky) ----
      if (view.vlna_momentum && view.vlna_momentum["vše"]) {
        const v = view.vlna_momentum["vše"];
        // ER/MR profil: bez rozpisů na skupiny (sází se přímo 7 čísel)
        const profilRenta = !!(view.kontrola || view.sniper);
        const REZIM_BARVY = {
          "ROZJETA VLNA": "var(--green)",
          "ZDRAVY NAVRAT": "var(--blue)",
          "ZMRZLE": "var(--red)",
          "UTLUM": "var(--amber)",
        };
        const kouleMax = (arr, trida) => {
          const zobrazeno = (arr || []).slice(0, 8);
          const zbytek = (arr || []).length - zobrazeno.length;
          return (zobrazeno.length ? window.kouleRadek(zobrazeno, trida) : "—") +
                 (zbytek > 0 ? ` <small style="color:var(--text-dim)">+${zbytek} dalších</small>` : "");
        };
        cards.push(`
          <div class="card span-full">
            <h2>🌊 Živá Vlna &amp; Momentum</h2>
            <div class="popis">Režimy čísel — EMA 150 (vlna), momentum (20 vs 500 tahů),
            hazard % (pravděpodobnost zlomu mezery). Práhy normalizovány na četnost
            losování této loterie.</div>
            <div class="popis">🔥 Rozjetá vlna:</div>
            <div>${kouleMax(v.rozjeta_vlna)}</div>
            <div class="popis" style="margin-top:0.6rem;">🔄 Zdravý návrat:</div>
            <div>${kouleMax(v.zdravy_navrat, "extra")}</div>
            <div class="popis" style="margin-top:0.6rem;">${profilRenta ? "❄️ Zmrzlá:" : "❄️ Zmrzlá (vyřadit z D/T):"}</div>
            <div>${kouleMax(v.zmrzla)}</div>
            <div class="popis" style="margin-top:0.6rem;">⚡ Hazard top:</div>
            <div>${kouleMax(v.hazard_top, "extra")}</div>
          </div>`);

        if (!profilRenta && !MM) {
          // Sestavy (trojice/dvojice/sóla) dávají smysl jen u Kombi Plus (Maxa rodina);
          // ER/MR se sází přímo 7 čísel — bez rozkladu na skupiny.
          cards.push(`
          <div class="card">
            <h2>🎯 Sestavy dle vlny</h2>
            <div class="popis">Výběr top čísel podle skóre vlny (EMA + momentum + Markov + hazard − penalizace).</div>
            <div class="stat-row" style="margin:0.3rem 0;">Top vlna: ${window.kouleRadek(v.top_vlna)}</div>
            ${v.sestavy ? `
              <div style="margin:0.35rem 0;">Trojice 1: ${window.kouleRadek(v.sestavy.troj_1, "sm")}</div>
              <div style="margin:0.35rem 0;">Trojice 2: ${window.kouleRadek(v.sestavy.troj_2, "sm")}</div>
              <div style="margin:0.35rem 0;">Dvojice 1: ${window.kouleRadek(v.sestavy.dvoj_1, "sm")}</div>
              <div style="margin:0.35rem 0;">Dvojice 2: ${window.kouleRadek(v.sestavy.dvoj_2, "sm")}</div>
              <div style="margin:0.35rem 0;">Sóla: ${window.kouleRadek(v.sestavy.sola, "sm")}</div>` : ""}
          </div>`);
        }

        if (profilRenta) {
          // ER/MR: všechna čísla + přepínatelné řazení
          cards.push(`
          <div class="card span-full">
            <h2>🌊 Režimy čísel — všechna čísla (${(v.tabulka || []).length})</h2>
            <div class="popis">Řazení přepneš tlačítky (číselné sloupce sestupně, Číslo vzestupně).</div>
            <div class="sort-bar" id="rezimySort">
              <button type="button" class="sort-btn active" data-sort="rezim">Režim (rozjetá vlna)</button>
              <button type="button" class="sort-btn" data-sort="skore">Skóre</button>
              <button type="button" class="sort-btn" data-sort="ema">EMA %</button>
              <button type="button" class="sort-btn" data-sort="mom">Momentum</button>
              <button type="button" class="sort-btn" data-sort="hazard">Hazard %</button>
              <button type="button" class="sort-btn" data-sort="gap">Gap</button>
              <button type="button" class="sort-btn" data-sort="cislo">Číslo</button>
            </div>
            <div style="overflow-x:auto;">
            <table><thead><tr><th>Číslo</th><th>Režim</th><th>EMA %</th><th>Momentum</th>
            <th>Hazard %</th><th>Gap</th><th>Prům. gap</th><th>Skóre</th></tr></thead>
            <tbody id="rezimyTelo"></tbody></table>
            </div>
          </div>`);
        } else {
          // Mega Maxa: VŠECHNA čísla + klikatelné řazení (soulad s reportem
          // Vlna & Momentum — okna 20/50/100/500, Ø/Max gap, MKV, skóre vlny)
          const radekMM = (x) => `
            <tr><td>${window.koule(x.cislo)}</td>
            <td style="color:${REZIM_BARVY[x.rezim] || "var(--text-dim)"}; font-weight:600; font-size:0.78rem;">${x.rezim}</td>
            <td>${x.ema}</td>
            <td>${x.c20}/${x.c50}/${x.c100}/${x.c500}</td>
            <td>${x.gap}</td><td>${x.avg_gap}</td><td>${x.max_gap}</td>
            <td>${x.hazard}</td><td>${x.mom > 0 ? "+" : ""}${x.mom}</td>
            <td>${x.mkv}</td><td><b>${x.skore}</b></td></tr>`;
          const HLAVICKY_MM = [
            ["cislo", "Číslo"], ["rezim", "Režim"], ["ema", "EMA %"],
            ["okna", "Okna 20/50/100/500"], ["gap", "Gap"], ["avg_gap", "Ø gap"],
            ["max_gap", "Max gap"], ["hazard", "Hazard %"], ["mom", "Momentum"],
            ["mkv", "MKV"], ["skore", "Skóre"],
          ];
          cards.push(`
          <div class="card span-full">
            <h2>🌊 Režimy čísel — všechna čísla (${(v.tabulka || []).length})</h2>
            <div class="popis">Klikni na záhlaví sloupce = řazení (opakovaným kliknutím přepneš
            směr). Okna = četnosti výskytu v posledních 20/50/100/500 tazích;
            MKV = Markovy přechody z čísel posledního tahu; skóre = vážená vlna
            (EMA + momentum + hazard + MKV − penalizace).</div>
            <div style="overflow-x:auto;">
            <table><thead id="rezimyHlavickaMM"><tr>
              ${HLAVICKY_MM.map(([k, n]) => `<th data-sort="${k}" style="cursor:pointer; user-select:none; white-space:nowrap;">${n}</th>`).join("")}
            </tr></thead>
            <tbody id="rezimyTeloMM"></tbody></table>
            </div>
          </div>`);
          mmRezimyData = v.tabulka || [];
          mmRezimyRadek = radekMM;
        }
      }

      // ---- Sniper (ER/MR): k čísel s nejvyšším skóre vlny ----
      if (view.sniper && view.sniper.cisla && view.sniper.cisla.length) {
        const sn = view.sniper;
        const REZIM_BARVY_SN = {
          "ROZJETA VLNA": "var(--green)", "ZDRAVY NAVRAT": "var(--blue)",
          "ZMRZLE": "var(--red)", "UTLUM": "var(--amber)",
        };
        const radkySn = (sn.detail || []).map((x) => `
          <tr><td>${window.koule(x.cislo)}</td>
          <td style="color:${REZIM_BARVY_SN[x.rezim] || "var(--text-dim)"}; font-weight:600; font-size:0.75rem;">${x.rezim}</td>
          <td>${x.ema}</td><td>${x.mom > 0 ? "+" : ""}${x.mom}</td>
          <td>${x.hazard}</td><td>${x.gap}</td><td><b>${x.skore}</b></td></tr>`).join("");
        cards.push(`
          <div class="card span-full">
            <h2>🎯 Sniper ${sn.cisla.length} — přesná sestava</h2>
            <div class="popis">${sn.popis || ""}</div>
            <div style="margin:0.5rem 0 0.7rem;">${window.kouleRadek(sn.cisla)}</div>
            <div style="overflow-x:auto;">
            <table><thead><tr><th>Číslo</th><th>Režim</th><th>EMA %</th><th>Momentum</th><th>Hazard %</th><th>Gap</th><th>Skóre</th></tr></thead>
            <tbody>${radkySn}</tbody></table></div>
          </div>`);
      }

      // ---- Turnaj strategií T1–T5 (ER/MR): vítěz + max 2 sloupce ----
      if (view.turnaj_strategii && view.turnaj_strategii["vše"]) {
        const tr = view.turnaj_strategii["vše"];
        const radkyT = (tr.strategie || []).map((s) => `
          <tr>
            <td><b>${s.kod}</b></td>
            <td><b>${s.nazev}</b><br><small style="color:var(--text-dim);">${s.popis}</small></td>
            <td>${window.kouleRadek(s.cisla, "sm")}</td>
            <td>${s.prumer != null ? `<b>${s.prumer.toFixed(2)}</b> <small style="color:var(--text-dim)">(${s.checkpointy}×)</small>` : "—"}</td>
          </tr>`).join("");
        const sloupceT = (tr.sloupce || []).map((sl) => `
          <div class="sloupec-hlavni" style="background:rgba(56,189,248,0.08); border:1px solid rgba(56,189,248,0.3); border-radius:10px; padding:0.7rem 1rem; margin-bottom:0.8rem;">
            <div style="font-size:0.78rem; color:var(--text-dim); font-weight:600; margin-bottom:0.3rem;">🎫 ${sl.nazev} <small style="font-weight:400;">· ${sl.zdroj}</small></div>
            <div>${window.kouleRadek(sl.cisla)}</div>
          </div>`).join("");
        const bt = tr.backtest || {};
        cards.push(`
          <div class="card span-full">
            <h2>🏆 Turnaj strategií (T1–T5) — 2 sloupce</h2>
            <div class="popis">
              5 strategií turnaje vybírá sloupce ${((tr.strategie || [{}])[0].cisla || []).length} čísel.
              Zpětný walk-forward test (${bt.checkpointy || 0} checkpointů, náhoda Ø ≈ ${(bt.nahoda || 0).toFixed(2)} zásahu)
              určuje vítěze. Nabídka: <b>max 2 sloupce pro tah</b>. ${tr.okno || ""}
            </div>
            ${sloupceT}
            <div style="overflow-x:auto; margin-top:0.6rem;">
            <table><thead><tr><th style="width:48px">Kód</th><th style="width:34%">Strategie z turnaje</th><th>Sloupec</th><th>Ø zásahů (zpětný test)</th></tr></thead>
            <tbody>${radkyT}</tbody></table></div>
          </div>`);
      }

      if (!MM) cards.push(`
        <div class="card span-full">
          <h2>🧪 Chi² test rovnoměrnosti</h2>
          <p>Statistika: <b>${(s.chi2 || {}).statistika}</b> · p-hodnota: <b>${(s.chi2 || {}).p}</b></p>
          <p class="popis">${(s.chi2 || {}).zaver || ""}</p>
        </div>`);

      cards.unshift(renderKontrola(view.kontrola));
      grid.innerHTML = cards.join("");
      wireKontrola(view.kontrola);
      if (view.vlna_momentum && view.vlna_momentum["vše"]) {
        wireRezimy(view.vlna_momentum["vše"]);
      }

      // Mega Maxa: klikatelné řazení tabulky Režimy čísel (všechna čísla)
      if (MM && mmRezimyData && mmRezimyRadek) {
        const hlavicka = document.getElementById("rezimyHlavickaMM");
        const telo = document.getElementById("rezimyTeloMM");
        if (hlavicka && telo) {
          const PORADI_REZIMU = { "ROZJETA VLNA": 0, "ZDRAVY NAVRAT": 1, "NEUTRALNI": 2, "UTLUM": 3, "ZMRZLE": 4 };
          let aktivniKlic = "skore";
          let sestupne = true;

          const prekresli = () => {
            const kopie = [...mmRezimyData];
            kopie.sort((a, b) => {
              if (aktivniKlic === "rezim") {
                const ra = PORADI_REZIMU[a.rezim] ?? 9;
                const rb = PORADI_REZIMU[b.rezim] ?? 9;
                return sestupne ? (ra - rb || b.skore - a.skore) : (rb - ra || b.skore - a.skore);
              }
              return sestupne
                ? ((b[aktivniKlic] || 0) - (a[aktivniKlic] || 0) || a.cislo - b.cislo)
                : ((a[aktivniKlic] || 0) - (b[aktivniKlic] || 0) || a.cislo - b.cislo);
            });
            telo.innerHTML = kopie.map(mmRezimyRadek).join("");
            hlavicka.querySelectorAll("th").forEach((th) => {
              const baze = th.textContent.replace(/ [↓↑]$/, "").trim();
              th.textContent = th.dataset.sort === aktivniKlic ? `${baze} ${sestupne ? "↓" : "↑"}` : baze;
            });
          };

          hlavicka.querySelectorAll("th").forEach((th) =>
            th.addEventListener("click", () => {
              const novy = th.dataset.sort;
              if (novy === aktivniKlic) sestupne = !sestupne;
              else { aktivniKlic = novy; sestupne = true; }
              prekresli();
            }));
          prekresli();
        }
      }
    }

    try {
      await window.checkUserSubscription();

      if (!window.isSubscribed) {
        const freeData = await window.fetchPublicFreeStats(LOTERIE);
        if (freeData) {
          badge.textContent = `${(freeData.celkem_tahu || 0).toLocaleString("cs-CZ")} tahů`;
          status.textContent = `Aktualizováno ${freeData.cas_vypoctu || ""} · FREE verze`;
          renderFREE(freeData);
          wireKontrola(freeData.kontrola);
        } else {
          badge.textContent = "FREE verze";
          status.textContent = "Základní přehled (pro plný přístup se přihlaste).";
          renderFREE({ historie_2: [], top_nejcastejsi: [], nejmene_tazene: [] });
        }
        return;
      }

      let cloud = await window.fetchCloudPrediction();
      if (cloud && cloud.data && !cloud.data.predikce) cloud = cloud.data; // rozbalení řádku tabulky
      if (cloud && cloud.predikce) {
        if (!(cloud.retezce && cloud.retezce[_mmRezim])) _mmRezim = "vše";
        badge.textContent = `${(cloud.celkem_tahu || 0).toLocaleString("cs-CZ")} tahů`;
        status.textContent = `Aktualizováno ${cloud.cas_vypoctu || ""} · PRO (${INFO.nazev || ""})`;
        renderPRO(cloud);
      } else {
        badge.textContent = `PRO (${INFO.nazev || ""})`;
        status.textContent = "PRO data této loterie ještě nebyla vypočtena — spusť workflow.";
        renderFREE({ historie_2: [], top_nejcastejsi: [], nejmene_tazene: [] });
      }
    } catch (err) {
      badge.textContent = "Chyba";
      status.textContent = "Chyba při načítání dat.";
    } finally {
      if (btnRefresh) { btnRefresh.disabled = false; btnRefresh.textContent = "↻ Obnovit"; }
    }
  };

  document.addEventListener("DOMContentLoaded", function () {
    const btn = document.getElementById("btnRefresh");
    if (btn) btn.addEventListener("click", window.nactiDataLoterie);
    window.nactiDataLoterie();
  });
})();
