/* ============================================================
   SDÍLENÝ JAVASCRIPT – Historie Loterie
   Auth + předplatné (dle loterie) + pomocné funkce.

   Stránka musí PŘED načtením tohoto souboru nastavit:
     <script>window.LOTERIE = "sportka";</script>
   Volitelně může definovat callbacky:
     window.poPrihlaseni = () => nactiData();
     window.poOdhlaseni = () => resetujStav();
   ============================================================ */

(function () {
  "use strict";

  // ---------- Konfigurace ----------
  const SUPABASE_URL = "https://btctvysgipfkhouovwxr.supabase.co";
  const SUPABASE_KEY = "sb_publishable_VCe6FsREvBRHTvRXfGV3bA_Z8yK3kI4";
  const TOKEN_KLIC = "maxa_sb_token"; // zachovává přihlášení napříč stránkami i se starým webem

  // Ceny jsou jen pro zobrazení v paywallu – skutečné ceny
  // se nastavují ve Stripe / edge funkci create-stripe-checkout.
  // Vždy 3 varianty: týden / měsíc / čtvrtletí.
  const LOTERIE_INFO = {
    maxa:       { nazev: "Maxa 2× denně", stranka: "/maxa",
                  ceny: { tyden: 89,  mesic: 319, ctvrtleti: 789 },
                  popis: "19 500+ tahů, odpoledne i večer, 27 analytických karet" },
    megamaxa:   { nazev: "Mega Maxa", stranka: "/megamaxa",
                  ceny: { tyden: 69,  mesic: 249, ctvrtleti: 629 },
                  popis: "Rodina Maxy: 6 čísel z 49 + Mega číslo" },
    sportka:    { nazev: "Sportka", stranka: "/sportka",
                  ceny: { tyden: 79,  mesic: 289, ctvrtleti: 729 },
                  popis: "2 tahy týdně, 7 700+ tahů historie" },
    eurojackpot:{ nazev: "Eurojackpot", stranka: "/eurojackpot",
                  ceny: { tyden: 59,  mesic: 219, ctvrtleti: 569 },
                  popis: "1 000+ tahů, hlavní + Euro čísla" },
    "20mega":   { nazev: "20 Mega", stranka: "/20mega",
                  ceny: { tyden: 79,  mesic: 289, ctvrtleti: 729 },
                  popis: "20 čísel z 80, denní losování" },
    extrarenta: { nazev: "Extra renta", stranka: "/extrarenta",
                  ceny: { tyden: 69,  mesic: 249, ctvrtleti: 629 },
                  popis: "7 čísel + doplňkové, výhry opakovaně" },
    minirenta:  { nazev: "Mini renta", stranka: "/minirenta",
                  ceny: { tyden: 59,  mesic: 219, ctvrtleti: 569 },
                  popis: "7 čísel, denní losování" },
  };

  const LOTERIE = window.LOTERIE || "maxa";
  const INFO = LOTERIE_INFO[LOTERIE] || LOTERIE_INFO.maxa;

  // ---------- Stav (viditelný pro kód stránky) ----------
  window.currentUser = null;
  window.userAccessToken = null;
  window.isSubscribed = false;
  window.publicFreeData = null;
  window.LOTERIE_INFO = LOTERIE_INFO;
  window.LOTERIE = LOTERIE;

  window.getAuthHeaders = function (token) {
    return {
      "apikey": SUPABASE_KEY,
      "Authorization": "Bearer " + (token || SUPABASE_KEY),
      "Content-Type": "application/json",
      "Accept": "application/json"
    };
  };

  const supa = SUPABASE_URL; // zkratka

  // ---------- Magic link (návrat z e-mailu) ----------
  function handleMagicLinkCallback() {
    if (window.location.hash && window.location.hash.includes("access_token=")) {
      const params = new URLSearchParams(window.location.hash.substring(1));
      const token = params.get("access_token");
      if (token) {
        localStorage.setItem(TOKEN_KLIC, token);
        history.replaceState(null, "", window.location.pathname + window.location.search);
      }
    }
    window.userAccessToken = localStorage.getItem(TOKEN_KLIC) || null;
  }

  // ---------- Dotazy s filtrováním dle loterie ----------
  // Dokud v Supabase neběží migrace (sloupec lottery_id), padne filtrovaný
  // dotaz s chybou 42703 – v takovém případě se použije nezfiltrovaný zápis.

  // Cílová loterie rozhoduje o fallbacku: sloupec lottery_id zatím neexistuje
  // (migrace nespuštěna) → záložní ne filtrovaný dotaz smí použít jen maxa
  // (všechny dosavadní řádky v tabulkách jsou z Maxy).
  async function restGet(urlFiltrovany, urlFallback, cilovaLoterie) {
    let res = await fetch(urlFiltrovany, { headers: window.getAuthHeaders(window.userAccessToken) });
    if (!res.ok && urlFallback && cilovaLoterie === "maxa") {
      res = await fetch(urlFallback, { headers: window.getAuthHeaders(window.userAccessToken) });
    }
    if (!res.ok) return null;
    const rows = await res.json();
    return Array.isArray(rows) && rows.length > 0 ? rows : null;
  }

  window.fetchPublicFreeStats = async function (loterieId) {
    const cil = loterieId || LOTERIE;
    const rows = await restGet(
      `${supa}/rest/v1/public_stats?select=data&order=id.desc&limit=1&lottery_id=eq.${cil}`,
      `${supa}/rest/v1/public_stats?select=data&order=id.desc&limit=1`,
      cil
    );
    return rows ? rows[0].data : null;
  };

  window.fetchCloudPrediction = async function () {
    if (!window.userAccessToken) return null;
    const rows = await restGet(
      `${supa}/rest/v1/predikce?select=*&order=id.desc&limit=1&lottery_id=eq.${LOTERIE}`,
      `${supa}/rest/v1/predikce?select=*&order=id.desc&limit=1`,
      LOTERIE
    );
    if (rows) {
      const radek = rows[0];
      return radek.data || radek;
    }
    return null;
  };

  // ---------- Kontrola uživatele a předplatného (dle loterie) ----------
  window.checkUserSubscription = async function () {
    handleMagicLinkCallback();
    window.currentUser = null;
    window.isSubscribed = false;

    const badge = document.getElementById("authStatusBadge");
    const btnLogin = document.getElementById("btnAuthModal");
    const btnLogout = document.getElementById("btnLogout");
    const btnManageSub = document.getElementById("btnManageSub");
    if (!badge) return window.isSubscribed; // stránka bez auth UI

    if (window.userAccessToken) {
      try {
        const userRes = await fetch(`${supa}/auth/v1/user`, { headers: window.getAuthHeaders(window.userAccessToken) });
        if (userRes.ok) {
          window.currentUser = await userRes.json();
        } else {
          localStorage.removeItem(TOKEN_KLIC);
          window.userAccessToken = null;
        }
      } catch (_) { /* offline → zůstane FREE */ }
    }

    if (window.currentUser && window.currentUser.id) {
      if (btnLogin) btnLogin.style.display = "none";
      if (btnLogout) btnLogout.style.display = "inline-flex";
      try {
        const rows = await restGet(
          `${supa}/rest/v1/subscriptions?select=status,valid_until&user_id=eq.${window.currentUser.id}&lottery_id=eq.${LOTERIE}&limit=1`,
          `${supa}/rest/v1/subscriptions?select=status,valid_until&user_id=eq.${window.currentUser.id}&limit=1`,
          LOTERIE
        );
        const sub = rows ? rows[0] : null;
        if (sub && sub.status === "active" && (!sub.valid_until || new Date(sub.valid_until) > new Date())) {
          window.isSubscribed = true;
          badge.textContent = `PRO (${INFO.nazev}) · ${window.currentUser.email}`;
          badge.style.color = "var(--green)";
          if (btnManageSub) btnManageSub.style.display = "inline-flex";
        } else {
          badge.textContent = `FREE · ${window.currentUser.email}`;
          badge.style.color = "var(--amber)";
          if (btnManageSub) btnManageSub.style.display = "none";
        }
      } catch (_) {
        badge.textContent = `FREE · ${window.currentUser.email}`;
        badge.style.color = "var(--amber)";
        if (btnManageSub) btnManageSub.style.display = "none";
      }
    } else {
      if (btnLogin) btnLogin.style.display = "inline-flex";
      if (btnLogout) btnLogout.style.display = "none";
      if (btnManageSub) btnManageSub.style.display = "none";
      badge.textContent = "FREE verze";
      badge.style.color = "var(--accent)";
    }
    return window.isSubscribed;
  };

  // ---------- Stripe checkout (s parametrem loterie) ----------
  window.startStripeSubscription = async function (plan) {
    plan = plan || "monthly";
    if (!window.currentUser || !window.userAccessToken) {
      const modal = document.getElementById("authModal");
      if (modal) modal.classList.add("open");
      const msg = document.getElementById("authModalMsg");
      if (msg) msg.textContent = "Nejprve se prosím přihlaste e-mailem, ke kterému se předplatné přiřadí.";
      return;
    }
    try {
      const res = await fetch(`${supa}/functions/v1/create-stripe-checkout?plan=${encodeURIComponent(plan)}&lottery=${encodeURIComponent(LOTERIE)}`, {
        method: "POST",
        headers: window.getAuthHeaders(window.userAccessToken),
        body: JSON.stringify({ plan, lottery: LOTERIE })
      });
      const data = await res.json();
      if (res.ok && data.url) {
        window.location.href = data.url;
      } else {
        alert("Chyba platební brány: " + (data.error || "zkuste to prosím znovu"));
      }
    } catch (_) {
      alert("Chyba spojení s platební bránou.");
    }
  };

  // ---------- Správa předplatného (Stripe portal) ----------
  async function otevriPortal() {
    if (!window.userAccessToken) return;
    const btn = document.getElementById("btnManageSub");
    if (btn) { btn.disabled = true; btn.textContent = "Otevírám portál..."; }
    try {
      const res = await fetch(`${supa}/functions/v1/create-stripe-portal`, {
        method: "POST",
        headers: window.getAuthHeaders(window.userAccessToken)
      });
      const data = await res.json();
      if (res.ok && data.url) {
        window.location.href = data.url;
      } else {
        alert(data.error || "Portál se nepodařilo otevřít.");
      }
    } catch (_) {
      alert("Chyba spojení se serverem.");
    } finally {
      if (btn) { btn.disabled = false; btn.textContent = "Spravovat předplatné"; }
    }
  }

  // ---------- Vložení auth modalu (stránky, které nemají vlastní) ----------
  function injectAuthModal() {
    if (document.getElementById("authModal")) return;
    const modal = document.createElement("div");
    modal.className = "modal-backdrop";
    modal.id = "authModal";
    modal.innerHTML = `
      <div class="modal-card">
        <h3>Účet předplatitele</h3>
        <p>Přihlaste se nebo si vytvořte účet e-mailem a heslem (okamžitý přístup bez čekání na e-mail).</p>
        <input type="email" id="authEmailInput" class="modal-input" placeholder="vas@email.cz" />
        <div style="position:relative; margin-bottom:0.75rem;">
          <input type="password" id="authPassInput" class="modal-input" placeholder="Heslo (min. 6 znaků)" style="margin-bottom:0; padding-right:4.6rem;" />
          <button type="button" id="btnTogglePass" style="position:absolute; right:0.45rem; top:50%; transform:translateY(-50%); background:transparent; border:none; color:var(--text-dim); font-size:0.76rem; padding:0.25rem 0.45rem; cursor:pointer;">Zobrazit</button>
        </div>
        <div style="display:flex; gap:0.5rem; justify-content:flex-end; flex-wrap:wrap;">
          <button type="button" class="btn-outline" id="btnCloseAuth">Zavřít</button>
          <button type="button" class="btn-outline" id="btnRegisterPass">Nová registrace</button>
          <button type="button" class="btn-primary" id="btnLoginPass">Přihlásit se</button>
        </div>
        <div style="margin-top:0.65rem; text-align:right;">
          <a href="#" id="btnSendMagicLink" style="font-size:0.78rem; color:var(--text-dim);">Zapomenuté heslo? Poslat jednorázový odkaz na e-mail</a>
        </div>
        <div id="authModalMsg" style="margin-top:0.75rem; font-size:0.82rem; color:var(--accent);"></div>
      </div>`;
    document.body.appendChild(modal);
  }

  // ---------- Přihlášení / registrace / magic link ----------
  function zavriModal() {
    const modal = document.getElementById("authModal");
    if (modal) modal.classList.remove("open");
  }

  async function prihlaseniHeslem() {
    const email = document.getElementById("authEmailInput").value.trim();
    const password = document.getElementById("authPassInput").value;
    const msgEl = document.getElementById("authModalMsg");
    if (!email || !password) { msgEl.textContent = "Zadejte prosím e-mail i heslo."; return; }
    msgEl.textContent = "Přihlašuji...";
    try {
      const res = await fetch(`${supa}/auth/v1/token?grant_type=password`, {
        method: "POST",
        headers: window.getAuthHeaders(),
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (res.ok && data.access_token) {
        localStorage.setItem(TOKEN_KLIC, data.access_token);
        window.userAccessToken = data.access_token;
        zavriModal();
        msgEl.textContent = "";
        if (typeof window.poPrihlaseni === "function") window.poPrihlaseni();
      } else {
        msgEl.textContent = "Nesprávný e-mail nebo heslo (pokud tu jste poprvé, klikněte na Nová registrace).";
      }
    } catch (_) {
      msgEl.textContent = "Chyba spojení se serverem.";
    }
  }

  async function registrace() {
    const email = document.getElementById("authEmailInput").value.trim();
    const password = document.getElementById("authPassInput").value;
    const msgEl = document.getElementById("authModalMsg");
    if (!email || password.length < 6) { msgEl.textContent = "Zadejte platný e-mail a heslo (alespoň 6 znaků)."; return; }
    msgEl.textContent = "Vytvářím účet...";
    try {
      const res = await fetch(`${supa}/auth/v1/signup`, {
        method: "POST",
        headers: window.getAuthHeaders(),
        body: JSON.stringify({ email, password })
      });
      const data = await res.json();
      if (res.ok && data.access_token) {
        localStorage.setItem(TOKEN_KLIC, data.access_token);
        window.userAccessToken = data.access_token;
        zavriModal();
        msgEl.textContent = "";
        if (typeof window.poPrihlaseni === "function") window.poPrihlaseni();
      } else if (res.ok) {
        msgEl.textContent = "Účet vytvořen. Nyní klikněte na Přihlásit se.";
      } else {
        msgEl.textContent = data.msg || data.error_description || "Registrace se nezdařila (účet už možná existuje).";
      }
    } catch (_) {
      msgEl.textContent = "Chyba spojení se serverem.";
    }
  }

  async function posliMagicLink(e) {
    if (e) e.preventDefault();
    const email = document.getElementById("authEmailInput").value.trim();
    const msgEl = document.getElementById("authModalMsg");
    if (!email) { msgEl.textContent = "Zadejte prosím svůj e-mail."; return; }
    msgEl.textContent = "Odesílám jednorázový odkaz...";
    try {
      const res = await fetch(`${supa}/auth/v1/otp`, {
        method: "POST",
        headers: window.getAuthHeaders(),
        body: JSON.stringify({ email, create_user: true })
      });
      msgEl.textContent = res.ok
        ? "Odkaz byl odeslán na váš e-mail."
        : "Limit e-mailů vyčerpán (zkuste to později nebo použijte heslo).";
    } catch (_) {
      msgEl.textContent = "Chyba spojení se serverem.";
    }
  }

  function odhlaseni() {
    localStorage.removeItem(TOKEN_KLIC);
    window.userAccessToken = null;
    window.currentUser = null;
    window.isSubscribed = false;
    if (typeof window.poOdhlaseni === "function") window.poOdhlaseni();
  }

  // ---------- Inicializace (volá se automaticky po DOMContentLoaded) ----------
  function inicializujAuth() {
    handleMagicLinkCallback();
    injectAuthModal();
    pwaVlozTlacitko();

    const el = (id) => document.getElementById(id);
    if (el("btnAuthModal")) el("btnAuthModal").addEventListener("click", () => {
      const modal = el("authModal");
      if (modal) modal.classList.add("open");
    });
    if (el("btnCloseAuth")) el("btnCloseAuth").addEventListener("click", () => zavriModal());
    if (el("btnTogglePass")) el("btnTogglePass").addEventListener("click", () => {
      const passInput = el("authPassInput");
      const toggleBtn = el("btnTogglePass");
      const isHidden = passInput.type === "password";
      passInput.type = isHidden ? "text" : "password";
      toggleBtn.textContent = isHidden ? "Skrýt" : "Zobrazit";
    });
    if (el("btnLoginPass")) el("btnLoginPass").addEventListener("click", prihlaseniHeslem);
    if (el("btnRegisterPass")) el("btnRegisterPass").addEventListener("click", registrace);
    if (el("btnSendMagicLink")) el("btnSendMagicLink").addEventListener("click", posliMagicLink);
    if (el("btnManageSub")) el("btnManageSub").addEventListener("click", otevriPortal);
    if (el("btnLogout")) el("btnLogout").addEventListener("click", odhlaseni);

    // Zavření modalu kliknutím na pozadí
    const modal = el("authModal");
    if (modal) modal.addEventListener("click", (ev) => {
      if (ev.target === modal) zavriModal();
    });
  }

  window.addEventListener("DOMContentLoaded", inicializujAuth);

  // ---------- Pomocné funkce pro stránky ----------
  window.koule = function (cislo, trida) {
    return `<span class="ball ${trida || ""}">${cislo}</span>`;
  };

  // ---------- Sdílený paywall (3 plány: týden / měsíc / čtvrletí) ----------
  // Vrací HTML s cenovými kartami dle rozvržení původní Maxy.
  window.vykresliPaywall = function (titulek, text) {
    const ceny = INFO.ceny || { tyden: 89, mesic: 319, ctvrtleti: 789 };
    return `
      <div class="paywall-box">
        <h2>${titulek || "🔒 Kompletní predikce a pokročilé modely jsou pro předplatitele"}</h2>
        <p>${text || "Odemkněte kompletní analytiku této loterie."}</p>
        <div class="pricing-grid">
          <div class="plan-card">
            <div>
              <div class="plan-name">Týdenní zkušební</div>
              <div class="plan-price">${ceny.tyden} Kč <small>/ 7 dní</small></div>
              <div class="plan-note">Vyzkoušení všech modelů</div>
            </div>
            <button type="button" class="btn-outline" onclick="window.startStripeSubscription('weekly')">Vybrat týdenní</button>
          </div>
          <div class="plan-card featured">
            <div>
              <div class="plan-name">Měsíční předplatné</div>
              <div class="plan-price">${ceny.mesic} Kč <small>/ měsíc</small></div>
              <div class="plan-note">Nejoblíbenější · Kdykoli zrušitelné</div>
            </div>
            <button type="button" class="btn-primary" onclick="window.startStripeSubscription('monthly')">Vybrat měsíční</button>
          </div>
          <div class="plan-card">
            <div>
              <div class="plan-name">Čtvrtletní předplatné</div>
              <div class="plan-price">${ceny.ctvrtleti} Kč <small>/ 3 měsíce</small></div>
              <div class="plan-note">Zvýhodněná cena (${Math.round(ceny.ctvrtleti / 3)} Kč / měs.)</div>
            </div>
            <button type="button" class="btn-outline" onclick="window.startStripeSubscription('quarterly')">Vybrat 3 měsíce</button>
          </div>
        </div>
        ${!window.currentUser ? `<div><button type="button" class="btn-outline" onclick="document.getElementById('authModal').classList.add('open')">Již mám předplatné (Přihlásit se)</button></div>` : ""}
      </div>`;
  };

  window.kouleRadek = function (cisla, trida) {
    return (cisla || []).map((c) => window.koule(c, trida)).join("");
  };

  window.fetchFreshJson = async function (url) {
    if (!url) return null;
    const tryFetch = async (targetUrl) => {
      const sep = targetUrl.includes("?") ? "&" : "?";
      const bustUrl = `${targetUrl}${sep}_cb=${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
      const res = await fetch(bustUrl, { method: "GET", cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return await res.json();
    };
    try {
      return await tryFetch(url);
    } catch (err) {
      if (url.includes("/main/")) return await tryFetch(url.replace("/main/", "/master/"));
      throw err;
    }
  };

  window.buildNormalizedDraw = function (rawDate, rawTime, rawNums) {
    if (!rawDate || !rawNums) return null;
    let nums = [];
    if (Array.isArray(rawNums)) {
      nums = rawNums.map(Number).filter((n) => !isNaN(n) && n > 0);
    } else if (typeof rawNums === "string") {
      nums = rawNums.split(/[\s,;|\-]+/).map(Number).filter((n) => !isNaN(n) && n > 0);
    }
    if (nums.length < 5) return null;
    return {
      date: rawDate,
      time: rawTime || "tah",
      nums: nums.slice(0, 8).sort((a, b) => a - b),
    };
  };

  // ---------- PWA instalace (Android/Chrome prompt, iOS návod) ----------
  let pwaPrompt = null;

  function pwaNainstalovana() {
    return window.matchMedia("(display-mode: standalone)").matches ||
           window.navigator.standalone === true;
  }

  function pwaJeIOS() {
    return /iphone|ipad|ipod/i.test(navigator.userAgent);
  }

  function pwaTlacitko() { return document.getElementById("btnInstallApp"); }

  function pwaAktualizuj() {
    const btn = pwaTlacitko();
    if (!btn) return;
    // zobrazit jen když: nejde nainstalovaná PWA A (prohlížeč umí prompt NEBO je iOS)
    const zobrazit = !pwaNainstalovana() && (pwaPrompt || pwaJeIOS());
    btn.style.display = zobrazit ? "inline-flex" : "none";
  }

  window.addEventListener("beforeinstallprompt", (e) => {
    e.preventDefault();
    pwaPrompt = e;
    pwaAktualizuj();
  });

  window.addEventListener("appinstalled", () => {
    pwaPrompt = null;
    pwaAktualizuj();
  });

  function pwaVlozInstrukceModal() {
    if (document.getElementById("pwaModal")) return;
    const modal = document.createElement("div");
    modal.className = "modal-backdrop";
    modal.id = "pwaModal";
    modal.innerHTML = `
      <div class="modal-card">
        <h3>📱 Instalace aplikace</h3>
        <p style="margin-bottom:0.6rem;">Aplikaci si přidáš na plochu přímo z prohlížeče:</p>
        <ol style="margin:0 0 0.8rem 1.1rem; line-height:1.8;">
          <li>Klepníš na <b>tlačítko Sdílet</b> (čtvereček se šipkou nahoru)</li>
          <li>Vybereš <b>„Přidat na plochu“</b></li>
          <li>Potvrdíš — a aplikace je na ploše 🎉</li>
        </ol>
        <div style="display:flex; justify-content:flex-end;">
          <button type="button" class="btn-outline" id="btnClosePwa">Zavřít</button>
        </div>
      </div>`;
    document.body.appendChild(modal);
    modal.addEventListener("click", (ev) => {
      if (ev.target === modal) modal.classList.remove("open");
    });
    modal.querySelector("#btnClosePwa").addEventListener("click", () =>
      modal.classList.remove("open"));
  }

  function pwaInstaluj() {
    if (pwaPrompt) {
      pwaPrompt.prompt();
      pwaPrompt.userChoice.finally(() => { pwaPrompt = null; pwaAktualizuj(); });
    } else {
      const modal = document.getElementById("pwaModal");
      if (modal) modal.classList.add("open");
    }
  }

  function pwaVlozTlacitko() {
    const header = document.querySelector(".auth-bar") || document.querySelector(".header-actions");
    if (!header || pwaTlacitko()) return;
    const btn = document.createElement("button");
    btn.type = "button";
    btn.id = "btnInstallApp";
    btn.className = "btn-outline";
    btn.style.display = "none";
    btn.textContent = "📱 Aplikace";
    btn.addEventListener("click", pwaInstaluj);
    header.appendChild(btn);
    pwaVlozInstrukceModal();
    pwaAktualizuj();
  }
})();
