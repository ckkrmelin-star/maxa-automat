// Login, registration, password reset, e-mail verification and the account dialog.
import { ApiError, del, get, post } from "./api.js";
import { $, esc, fmtDateTime, show } from "./util.js";

const PLAN_LABELS = { weekly: "Týdenní přístup", monthly: "Měsíční předplatné", quarterly: "Čtvrtletní předplatné" };

let me = null;
let mode = "login"; // "login" | "register" | "forgot"
let onChange = () => {};

export function currentUser() {
  return me;
}

export async function refreshMe() {
  try {
    me = await get("/api/auth/me");
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401) console.warn(err);
    me = null;
  }
  renderBadge();
  return me;
}

function renderBadge() {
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
  show($("btnLogin"), !me);
  show($("btnAccount"), Boolean(me));
  renderAdminLink();
}

// "Správa dat" link for administrators, inserted next to the account button.
function renderAdminLink() {
  let link = document.getElementById("btnAdmin");
  if (!link && me && me.admin) {
    link = document.createElement("a");
    link.id = "btnAdmin";
    link.className = "btn-outline";
    link.href = "/admin.html";
    link.textContent = "Správa dat";
    $("btnAccount").insertAdjacentElement("afterend", link);
  }
  if (link) show(link, Boolean(me && me.admin));
}

function setMode(next) {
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
  show($("authPass"), mode !== "forgot");
  $("authMsg").textContent = "";
}

export function openLogin(message = "") {
  setMode("login");
  $("authMsg").textContent = message;
  $("authDialog").showModal();
}

async function submitAuth(event) {
  event.preventDefault();
  const email = $("authEmail").value.trim();
  const password = $("authPass").value;
  const msg = $("authMsg");
  msg.textContent = "Pracuji…";
  try {
    if (mode === "forgot") {
      await post("/api/auth/password-reset/request", { email });
      msg.textContent = "Pokud účet existuje, poslali jsme na e-mail odkaz pro nastavení hesla.";
      return;
    }
    const path = mode === "register" ? "/api/auth/register" : "/api/auth/login";
    me = await post(path, { email, password });
    $("authPass").value = "";
    $("authDialog").close();
    renderBadge();
    onChange(me);
    if (mode === "register") flash("Účet je vytvořený. Na e-mail jsme poslali odkaz pro jeho potvrzení.");
  } catch (err) {
    msg.textContent = err.message;
  }
}

function renderAccount() {
  const sub = me.plan
    ? `${esc(PLAN_LABELS[me.plan] || me.plan)} – ${me.pro ? "aktivní" : esc(me.status || "neaktivní")}` +
      (me.valid_until ? `, platí do ${fmtDateTime(me.valid_until)}` : "")
    : "Bez předplatného";
  $("accountInfo").innerHTML = `
    <div class="stat-row"><span class="stat-label">E-mail</span><span class="stat-val">${esc(me.email)}</span></div>
    <div class="stat-row"><span class="stat-label">Ověření</span><span class="stat-val">${me.verified ? "ověřený" : "neověřený"}</span></div>
    <div class="stat-row"><span class="stat-label">Předplatné</span><span class="stat-val">${sub}</span></div>
    ${me.verified ? "" : `<p class="warn-msg">Bez ověření e-mailu nelze objednat předplatné.</p>`}`;
  show($("btnResend"), !me.verified);
  show($("btnPortal"), Boolean(me.can_manage_billing));
  $("accountMsg").textContent = "";
}

async function accountAction(fn) {
  const msg = $("accountMsg");
  msg.textContent = "Pracuji…";
  try {
    await fn(msg);
  } catch (err) {
    msg.textContent = err.message;
  }
}

function flash(text) {
  const box = $("notice");
  box.textContent = text;
  show(box, true);
}

async function handleHashTokens() {
  const params = new URLSearchParams(location.hash.slice(1));
  const verify = params.get("verify");
  const reset = params.get("reset");
  const checkout = params.get("checkout");
  if (verify || reset || checkout) history.replaceState(null, "", location.pathname + location.search);
  if (verify) {
    try {
      await post("/api/auth/verify", { token: verify });
      flash("E-mail je ověřený. Děkujeme.");
    } catch (err) {
      flash(err.message);
    }
  }
  if (checkout === "success") flash("Platba proběhla. Přístup se aktivuje během několika sekund – případně obnovte stránku.");
  if (checkout === "cancel") flash("Platba byla zrušena, nic jsme neúčtovali.");
  if (reset) {
    $("resetForm").addEventListener("submit", async (event) => {
      event.preventDefault();
      try {
        me = await post("/api/auth/password-reset/confirm", { token: reset, password: $("resetPass").value });
        $("resetDialog").close();
        renderBadge();
        onChange(me);
        flash("Heslo je změněné a jste přihlášeni.");
      } catch (err) {
        $("resetMsg").textContent = err.message;
      }
    });
    $("resetDialog").showModal();
  }
}

export async function initAuth(changeHandler) {
  onChange = changeHandler;
  $("btnLogin").addEventListener("click", () => openLogin());
  $("authForm").addEventListener("submit", submitAuth);
  $("authCancel").addEventListener("click", () => $("authDialog").close());
  $("authSwitch").addEventListener("click", () => setMode(mode === "register" ? "login" : "register"));
  $("authForgot").addEventListener("click", (e) => {
    e.preventDefault();
    setMode("forgot");
  });

  $("btnAccount").addEventListener("click", () => {
    renderAccount();
    $("accountDialog").showModal();
  });
  $("accountClose").addEventListener("click", () => $("accountDialog").close());
  $("btnResend").addEventListener("click", () => accountAction(async (msg) => {
    await post("/api/auth/verify/resend");
    msg.textContent = "Ověřovací e-mail je na cestě.";
  }));
  $("btnPortal").addEventListener("click", () => accountAction(async () => {
    const { url } = await post("/api/billing/portal");
    location.assign(url);
  }));
  $("btnLogout").addEventListener("click", () => accountAction(async () => {
    await post("/api/auth/logout");
    me = null;
    $("accountDialog").close();
    renderBadge();
    onChange(me);
  }));
  $("btnDelete").addEventListener("click", () => accountAction(async (msg) => {
    if (!confirm("Opravdu trvale smazat účet?")) {
      msg.textContent = "";
      return;
    }
    await del("/api/auth/me", { password: $("deletePass").value });
    me = null;
    $("accountDialog").close();
    renderBadge();
    onChange(me);
    flash("Účet byl smazán.");
  }));

  await handleHashTokens();
  return refreshMe();
}
