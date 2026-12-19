// Přihlášení, registrace, obnova hesla, ověření e-mailu a dialog účtu.
import { ChybaApi, smaz, nacti, odesli } from "./api.js";
import { $, escapuj, formatujDatumCas, zobraz } from "./util.js";

const PLAN_LABELS = { weekly: "Týdenní přístup", monthly: "Měsíční předplatné", quarterly: "Čtvrtletní předplatné" };

let me = null;
let mode = "login"; // "login" (přihlášení) | "register" (registrace) | "forgot" (zapomenuté heslo)
let onChange = () => {};

/** Aktuálně přihlášený uživatel (nebo null). */
export function aktualniUzivatel() {
  return me;
}

/** Znovu načte přihlášeného uživatele z API. */
export async function obnovUzivatele() {
  try {
    me = await nacti("/api/auth/me");
  } catch (err) {
    if (!(err instanceof ChybaApi) || err.status !== 401) console.warn(err);
    me = null;
  }
  vykresliStitek();
  return me;
}

/** Vykreslí štítek FREE/PRO a tlačítka přihlášení a účtu. */
function vykresliStitek() {
  const badge = $("authStatusBadge");
  badge.classList.remove("pill-free", "pill-anon");
  if (!me) {
    badge.textContent = "FREE verze";
    badge.classList.add("pill-anon");
  } else if (me.pro) {
    badge.textContent = `PRO · ${me.email}`;
  } else {
    badge.textContent = `FREE · ${me.email}`;
    badge.classList.add("pill-free");
  }
  zobraz($("btnLogin"), !me);
  zobraz($("btnAccount"), Boolean(me));
  vykresliOdkazSpravy();
  vykresliOdkazGeneratoru();
}

// Odkaz „Rozpis čísel“ pro uživatele s přístupem aspoň k jedné loterii.
function vykresliOdkazGeneratoru() {
  let link = document.getElementById("btnGenerator");
  const viditelny = Boolean(me && me.pristup && me.pristup.length);
  if (!link && viditelny) {
    link = document.createElement("a");
    link.id = "btnGenerator";
    link.className = "btn-outline";
    link.href = "/generator.html";
    link.textContent = "Rozpis čísel";
    $("btnAccount").insertAdjacentElement("afterend", link);
  }
  if (link) zobraz(link, viditelny);
}

// Odkaz „Správa dat“ pro správce, vložený vedle tlačítka účtu.
function vykresliOdkazSpravy() {
  let link = document.getElementById("btnAdmin");
  if (!link && me && me.admin) {
    link = document.createElement("a");
    link.id = "btnAdmin";
    link.className = "btn-outline";
    link.href = "/admin.html";
    link.textContent = "Správa dat";
    $("btnAccount").insertAdjacentElement("afterend", link);
  }
  if (link) zobraz(link, Boolean(me && me.admin));
}

/** Přepne dialog mezi přihlášením, registrací a zapomenutým heslem. */
function nastavRezimFormulare(next) {
  mode = next;
  const titles = { login: "Účet předplatitele", register: "Nová registrace", forgot: "Zapomenuté heslo" };
  const intros = {
    login: "Přihlaste se e-mailem a heslem.",
    register: "Vytvořte si účet. Heslo musí mít alespoň 10 znaků; na e-mail přijde odkaz pro jeho ověření.",
    forgot: "Pošleme vám odkaz pro nastavení nového hesla.",
  };
  const submit = { login: "Přihlásit se", register: "Vytvořit účet", forgot: "Poslat odkaz" };
  $("authTitle").textContent = titles[mode];
  $("authIntro").textContent = intros[mode];
  $("authSubmit").textContent = submit[mode];
  $("authSwitch").textContent = mode === "register" ? "Mám účet" : "Nová registrace";
  $("authPass").autocomplete = mode === "register" ? "new-password" : "current-password";
  zobraz($("authPass"), mode !== "forgot");
  $("authMsg").textContent = "";
}

/** Otevře dialog přihlášení, volitelně se zprávou. */
export function otevriPrihlaseni(message = "") {
  nastavRezimFormulare("login");
  $("authMsg").textContent = message;
  $("authDialog").showModal();
}

/** Odešle formulář přihlášení, registrace nebo žádosti o nové heslo. */
async function odesliPrihlaseni(event) {
  event.preventDefault();
  const email = $("authEmail").value.trim();
  const password = $("authPass").value;
  const msg = $("authMsg");
  msg.textContent = "Pracuji…";
  try {
    if (mode === "forgot") {
      await odesli("/api/auth/password-reset/request", { email });
      msg.textContent = "Pokud účet existuje, poslali jsme na e-mail odkaz pro nastavení hesla.";
      return;
    }
    const path = mode === "register" ? "/api/auth/register" : "/api/auth/login";
    me = await odesli(path, { email, password });
    $("authPass").value = "";
    $("authDialog").close();
    vykresliStitek();
    onChange(me);
    if (mode === "register") oznam("Účet je vytvořený. Na e-mail jsme poslali odkaz pro jeho potvrzení.");
  } catch (err) {
    msg.textContent = err.message;
  }
}

/** Řádek jednoho předplatného: tarif, stav a platnost. */
function htmlPredplatneho(p) {
  const stav = p.active ? "aktivní" : escapuj(p.status || "neaktivní");
  const platnost = p.valid_until ? `, ${p.active ? "platí" : "platilo"} do ${formatujDatumCas(p.valid_until)}` : "";
  return `<div class="stat-row"><span class="stat-label">${escapuj(p.name || p.product)}</span>
    <span class="stat-val">${escapuj(PLAN_LABELS[p.plan] || p.plan)} – ${stav}${platnost}</span></div>`;
}

/** Vykreslí údaje v dialogu účtu (e-mail, ověření, předplatná po produktech). */
function vykresliUcet() {
  const predplatna = me.predplatna || [];
  const subs = predplatna.length
    ? predplatna.map(htmlPredplatneho).join("")
    : `<div class="stat-row"><span class="stat-label">Předplatné</span><span class="stat-val">Bez předplatného</span></div>`;
  $("accountInfo").innerHTML = `
    <div class="stat-row"><span class="stat-label">E-mail</span><span class="stat-val">${escapuj(me.email)}</span></div>
    <div class="stat-row"><span class="stat-label">Ověření</span><span class="stat-val">${me.verified ? "ověřený" : "neověřený"}</span></div>
    ${subs}
    ${me.verified ? "" : `<p class="warn-msg">Bez ověření e-mailu nelze objednat předplatné.</p>`}`;
  zobraz($("btnResend"), !me.verified);
  zobraz($("btnPortal"), Boolean(me.can_manage_billing));
  $("accountMsg").textContent = "";
}

/** Provede akci v dialogu účtu a chybu vypíše do zprávy. */
async function akceUctu(fn) {
  const msg = $("accountMsg");
  msg.textContent = "Pracuji…";
  try {
    await fn(msg);
  } catch (err) {
    msg.textContent = err.message;
  }
}

/** Zobrazí oznámení v horní části stránky. */
function oznam(text) {
  const box = $("notice");
  box.textContent = text;
  zobraz(box, true);
}

/** Zpracuje tokeny z části # adresy (ověření e-mailu, obnova hesla, výsledek platby). */
async function zpracujTokenyZAdresy() {
  const params = new URLSearchParams(location.hash.slice(1));
  const verify = params.get("verify");
  const reset = params.get("reset");
  const checkout = params.get("checkout");
  if (verify || reset || checkout) history.replaceState(null, "", location.pathname + location.search);
  if (verify) {
    try {
      await odesli("/api/auth/verify", { token: verify });
      oznam("E-mail je ověřený. Děkujeme.");
    } catch (err) {
      oznam(err.message);
    }
  }
  if (checkout === "success") oznam("Platba proběhla. Přístup se aktivuje během několika sekund – případně obnovte stránku.");
  if (checkout === "cancel") oznam("Platba byla zrušena, nic jsme neúčtovali.");
  if (reset) {
    $("resetForm").addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        me = await odesli("/api/auth/password-reset/confirm", { token: reset, password: $("resetPass").value });
        $("resetDialog").close();
        vykresliStitek();
        onChange(me);
        oznam("Heslo je změněné a jste přihlášeni.");
      } catch (err) {
        $("resetMsg").textContent = err.message;
      }
    });
    $("resetDialog").showModal();
  }
}

/** Napojí ovládání přihlášení a účtu; vrátí přihlášeného uživatele. */
export async function inicializujPrihlaseni(changeHandler) {
  onChange = changeHandler;
  $("btnLogin").addEventListener("click", () => otevriPrihlaseni());
  $("authForm").addEventListener("submit", odesliPrihlaseni);
  $("authCancel").addEventListener("click", () => $("authDialog").close());
  $("authSwitch").addEventListener("click", () => nastavRezimFormulare(mode === "register" ? "login" : "register"));
  $("authForgot").addEventListener("click", (e) => {
    e.preventDefault();
    nastavRezimFormulare("forgot");
  });

  $("btnAccount").addEventListener("click", () => {
    vykresliUcet();
    $("accountDialog").showModal();
  });
  $("accountClose").addEventListener("click", () => $("accountDialog").close());
  $("btnResend").addEventListener("click", () => akceUctu(async (msg) => {
    await odesli("/api/auth/verify/resend");
    msg.textContent = "Ověřovací e-mail je na cestě.";
  }));
  $("btnPortal").addEventListener("click", () => akceUctu(async () => {
    const { url } = await odesli("/api/billing/portal");
    location.assign(url);
  }));
  $("btnLogout").addEventListener("click", () => akceUctu(async () => {
    await odesli("/api/auth/logout");
    me = null;
    $("accountDialog").close();
    vykresliStitek();
    onChange(me);
  }));
  $("btnDelete").addEventListener("click", () => akceUctu(async (msg) => {
    if (!confirm("Opravdu trvale smazat účet?")) {
      msg.textContent = "";
      return;
    }
    await smaz("/api/auth/me", { password: $("deletePass").value });
    me = null;
    $("accountDialog").close();
    vykresliStitek();
    onChange(me);
    oznam("Účet byl smazán.");
  }));

  await zpracujTokenyZAdresy();
  return obnovUzivatele();
}
