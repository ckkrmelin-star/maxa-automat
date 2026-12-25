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

  window.nactiDataLoterie = async function () {
    const LOTERIE = window.LOTERIE;
    const INFO = window.LOTERIE_INFO[LOTERIE] || {};
    const badge = document.getElementById("totalDrawsBadge");
    const status = document.getElementById("sourceStatus");

    const paywall = (text) => `
      <div class="paywall-box">
        <h2>🔒 Tato sekce je součástí PRO</h2>
        <p>${text || "Kompletní analytiku odemkne samostatné předplatné této loterie."}</p>
        <div class="cena">${INFO.cena || "—"} Kč <small style="color:var(--text-dim);">/ měsíc</small></div>
        <div style="margin-top:1rem;">
          <button class="btn-primary" type="button" onclick="window.startStripeSubscription('monthly')">
            Předplatné ${INFO.nazev || ""} PRO
          </button>
        </div>
        ${!window.currentUser ? `<div style="margin-top:0.8rem;"><button type="button" class="btn-outline" onclick="document.getElementById('authModal').classList.add('open')">Již mám předplatné (Přihlásit se)</button></div>` : ""}
      </div>`;

    function tahStripka(tahy, extraNazev) {
      return `<div class="draw-strip">` + (tahy || []).map((t) => `
        <div class="draw-box">
          <div class="draw-meta"><span>${t.datum}</span><strong>${t.cas || "tah"}</strong></div>
          <div>${window.kouleRadek(t.cisla)}</div>
          ${(t.extra && t.extra.length) ? `<div style="margin-top:0.3rem;">${extraNazev ? `<small style="color:var(--text-dim);">${extraNazev}: </small>` : ""}${window.kouleRadek(t.extra, "extra")}</div>` : ""}
        </div>`).join("") + `</div>`;
    }

    function renderFREE(freeData) {
      const grid = document.getElementById("cardsGrid");
      const top = freeData.top_nejcastejsi || [];
      const bot = freeData.nejmene_tazene || [];
      grid.innerHTML = `
        <div class="card span-full">
          <h2>Poslední tahy</h2>
          ${tahStripka(freeData.historie_2)}
        </div>
        <div class="card">
          <h2>Nejčastější čísla (TOP 5)</h2>
          ${top.map((x) => `<span class="pill">${window.koule(x.cislo, "sm")}<b>${x.pocet}×</b></span>`).join("")}
        </div>
        <div class="card">
          <h2>Nejméně tažená (5)</h2>
          ${bot.map((x) => `<span class="pill">${window.koule(x.cislo, "sm")}<b>${x.pocet}×</b></span>`).join("")}
        </div>
        <div class="card span-full">${paywall("Predikce, gapy, dvojice, Markovovy přechody a výsledky statistických testů.")}</div>`;
    }

    function renderPRO(d) {
      const grid = document.getElementById("cardsGrid");
      const s = d.statistiky || {};
      const p = d.predikce || {};
      const g = d.gapy || {};
      const extraNazev = (d.pravidla || {}).extra_nazev;
      const cards = [];

      cards.push(`
        <div class="card span-full">
          <h2>Poslední tahy (10) · ${d.obdobi ? d.obdobi.od + " – " + d.obdobi.do : ""}</h2>
          ${tahStripka(d.historie_10, extraNazev)}
        </div>`);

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
          <div class="popis" style="margin-top:0.7rem;">${(p.markov_tip || {}).popis || ""}</div>
          <div>${window.kouleRadek((p.markov_tip || {}).cisla, "extra")}</div>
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
          <table><tbody>${(d.dvojice || []).map((x) =>
            `<tr><td>${window.kouleRadek(x.cisla, "sm")}</td><td><b>${x.pocet}×</b> společně</td></tr>`).join("")}</tbody></table>
        </div>`);

      cards.push(`
        <div class="card">
          <h2>➡️ Markovovi následníci (po posledním tahu)</h2>
          <div class="popis">Nejčastější pokračování čísel z posledního tahu v dalším tahu.</div>
          ${(d.markov_posledni || []).map((m) => `
            <div style="margin:0.35rem 0;">
              ${window.koule(m.z)} → ${(m.naslednici || []).map((n) => window.koule(n.cislo, "extra") + `<small style="color:var(--text-dim);">(${n.pocet}×) </small>`).join("")}
            </div>`).join("")}
        </div>`);

      if (d.extra_statistiky && d.extra_statistiky.nejcastejsi) {
        const e = d.extra_statistiky;
        cards.push(`
          <div class="card">
            <h2>⭐ ${(d.pravidla || {}).extra_nazev || "Extra čísla"} (rozsah ${e.rozsah || "?"})</h2>
            ${(e.nejcastejsi || []).map((x) => `<span class="pill">${window.koule(x.cislo, "extra sm")}<b>${x.pocet}×</b></span>`).join("")}
            ${e.posledni && e.posledni.length ? `<div class="popis" style="margin-top:0.5rem;">Poslední: ${window.kouleRadek(e.posledni, "extra")}</div>` : ""}
          </div>`);
      }

      // ---- volitelné karty dle filozofie loterie (maxa rodina: MM) ----

      if (d.ema_trendy && d.ema_trendy.ema20_top) {
        cards.push(`
          <div class="card">
            <h2>📈 EMA trendy &amp; momentum</h2>
            <div class="popis">${(d.ema_trendy || {}).popis || ""}</div>
            <div class="popis">EMA 20 top:</div>
            <div>${window.kouleRadek((d.ema_trendy.ema20_top || []).slice(0, 8))}</div>
            <div class="popis" style="margin-top:0.6rem;">Momentum (EMA20 vs EMA50):</div>
            <div>${window.kouleRadek((d.ema_trendy.momentum_top || []).slice(0, 8), "extra")}</div>
          </div>`);
      }

      if (Array.isArray(d.sedminy) && d.sedminy.length) {
        cards.push(`
          <div class="card">
            <h2>🧱 Sedminy (bloky 7 čísel)</h2>
            <div class="popis">Rovnoměrnost napříč bloky 7×7 — studené bloky vs horké bloky.</div>
            <table><tbody>${(d.sedminy || []).map((s) =>
              `<tr><td>${s.blok}</td><td><b>${s.pocet}×</b></td><td>průměr ${s.prumer} / tah</td></tr>`).join("")}</tbody></table>
          </div>`);
      }

      if (Array.isArray(d.turnaj) && d.turnaj.length) {
        cards.push(`
          <div class="card span-full">
            <h2>🏆 Turnaj strategií (walk-forward)</h2>
            <div class="popis">Zpětný test: každá strategie typuje 6 čísel, měří se průměrná shoda s dalším tahem. Náhoda = 0,7347.</div>
            <table><thead><tr><th>#</th><th>Strategie</th><th>Průměr tref</th><th>Odchylka</th><th>3+ trefy</th><th>Bodů</th></tr></thead>
            <tbody>${(d.turnaj || []).map((t, i) => `
              <tr${i === 0 ? ' style="color:var(--accent); font-weight:700;"' : ""}>
                <td>${i + 1}.</td><td>${t.strategie}</td><td><b>${(t.prumer || 0).toFixed(4)}</b></td>
                <td>${(t.odchylka || 0) >= 0 ? "+" : ""}${(t.odchylka || 0).toFixed(4)}</td>
                <td>${t.ge3 || 0}×</td><td>${t.n || 0}</td></tr>`).join("")}</tbody></table>
          </div>`);
      }

      cards.push(`
        <div class="card span-full">
          <h2>🧪 Chi² test rovnoměrnosti</h2>
          <p>Statistika: <b>${(s.chi2 || {}).statistika}</b> · p-hodnota: <b>${(s.chi2 || {}).p}</b></p>
          <p class="popis">${(s.chi2 || {}).zaver || ""}</p>
        </div>`);

      grid.innerHTML = cards.join("");
    }

    try {
      await window.checkUserSubscription();

      if (!window.isSubscribed) {
        const freeData = await window.fetchPublicFreeStats(LOTERIE);
        if (freeData) {
          badge.textContent = `${(freeData.celkem_tahu || 0).toLocaleString("cs-CZ")} tahů`;
          status.textContent = `Aktualizováno ${freeData.cas_vypoctu || ""} · FREE verze`;
          renderFREE(freeData);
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
    }
  };

  document.addEventListener("DOMContentLoaded", function () {
    const btn = document.getElementById("btnRefresh");
    if (btn) btn.addEventListener("click", window.nactiDataLoterie);
    window.nactiDataLoterie();
  });
})();
