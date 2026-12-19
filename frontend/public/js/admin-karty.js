// Stránka Karty: pro zvolenou loterii zapnutí, viditelnost zdarma, pořadí a parametry karet; uložení přepočítá statistiky.
import { ChybaApi, nacti, volejApi } from "./api.js";
import { $, escapuj, formatujCislo, zobraz } from "./util.js";

const state = { games: [], game: null, karty: [] };

/** Skryje stránku a zobrazí důvod odepření přístupu. */
function odepriPristup(html) {
  const box = $("denied");
  box.innerHTML = html;
  zobraz(box, true);
  zobraz($("adminApp"), false);
  $("cardsBadge").textContent = "Bez přístupu";
  $("adminStatus").textContent = "Karty mohou upravovat jen správci.";
}

/** Vstupní pole jednoho parametru podle schématu. */
function htmlParametru(k, p) {
  const id = `p-${k.klic}-${p.nazev}`;
  const value = k.params[p.nazev];
  const data = `id="${escapuj(id)}" data-karta="${escapuj(k.klic)}" data-param="${escapuj(p.nazev)}" data-typ="${escapuj(p.typ)}"`;
  let input;
  if (p.typ === "bool") {
    input = `<input type="checkbox" ${data} ${value ? "checked" : ""} />`;
  } else if (p.typ === "vyber") {
    input = `<select class="modal-input" ${data}>${p.moznosti.map((m) => `<option${m === value ? " selected" : ""}>${escapuj(m)}</option>`).join("")}</select>`;
  } else {
    const step = p.typ === "int" ? "1" : "any";
    input = `<input type="number" class="modal-input admin-num" step="${step}" ${p.min != null ? `min="${p.min}"` : ""} ${p.max != null ? `max="${p.max}"` : ""}
      ${data} value="${escapuj(value)}" />`;
  }
  const rozsah = p.min != null ? ` (${p.min}–${p.max})` : "";
  return `<label class="admin-param" for="${escapuj(id)}"><span class="small">${escapuj(p.popisek)}${escapuj(rozsah)},
    výchozí ${escapuj(String(p.vychozi))}</span>${input}</label>`;
}

/** Řádek tabulky jedné karty. */
function htmlRadku(k, i) {
  const params = k.schema.length
    ? `<details class="admin-params"><summary>Parametry (${k.schema.length})</summary>${k.schema.map((p) => htmlParametru(k, p)).join("")}</details>`
    : `<span class="small">—</span>`;
  return `<tr class="${k.applicable ? "" : "admin-off"}" data-klic="${escapuj(k.klic)}">
    <td class="admin-order"><button type="button" class="btn-outline admin-del" data-posun="-1" data-i="${i}" aria-label="Posunout nahoru">↑</button>
      <button type="button" class="btn-outline admin-del" data-posun="1" data-i="${i}" aria-label="Posunout dolů">↓</button></td>
    <td class="admin-wrap"><strong>${escapuj(k.nazev)}</strong><div class="small">${escapuj(k.klic)}${k.sekce === "testy" ? " · blok testů" : ""}${k.applicable ? "" : " · pro tuto loterii se nepočítá"}</div></td>
    <td><input type="checkbox" data-enabled="${escapuj(k.klic)}" ${k.enabled ? "checked" : ""} aria-label="Zapnuto" /></td>
    <td><input type="checkbox" data-public="${escapuj(k.klic)}" ${k.public ? "checked" : ""} aria-label="Zdarma" /></td>
    <td class="admin-wrap">${params}</td></tr>`;
}

/** Vykreslí tabulku karet. */
function vykresliTabulku() {
  $("cardsBody").innerHTML = state.karty.map(htmlRadku).join("");
  $("cardsBadge").textContent = `${state.karty.filter((k) => k.enabled && k.applicable).length} zapnutých karet`;
  $("cardsBody").querySelectorAll("[data-posun]").forEach((btn) => btn.addEventListener("click", () => {
    prevezmiFormular();
    const i = Number(btn.dataset.i);
    const j = i + Number(btn.dataset.posun);
    if (j < 0 || j >= state.karty.length) return;
    [state.karty[i], state.karty[j]] = [state.karty[j], state.karty[i]];
    vykresliTabulku();
  }));
}

/** Převezme hodnoty z formuláře do stavu (pozice podle pořadí v tabulce). */
function prevezmiFormular() {
  const body = $("cardsBody");
  state.karty.forEach((k, i) => {
    const sel = (attr) => body.querySelector(`[${attr}="${CSS.escape(k.klic)}"]`);
    if (sel("data-enabled")) k.enabled = sel("data-enabled").checked;
    if (sel("data-public")) k.public = sel("data-public").checked;
    k.position = i * 10;
  });
  body.querySelectorAll("[data-param]").forEach((el) => {
    const k = state.karty.find((x) => x.klic === el.dataset.karta);
    const { param, typ } = el.dataset;
    if (typ === "bool") k.params[param] = el.checked;
    else if (typ === "vyber") k.params[param] = el.value;
    else {
      const v = Number(el.value);
      if (el.value.trim() === "" || Number.isNaN(v)) throw new Error(`${k.nazev}: parametr ${param} musí být číslo.`);
      k.params[param] = v;
    }
  });
}

/** Načte konfiguraci karet zvolené hry. */
async function nactiKarty() {
  const data = await nacti(`/api/admin/games/${encodeURIComponent(state.game.slug)}/cards`);
  state.karty = data.karty;
  vykresliTabulku();
}

/** Uloží konfiguraci (všechny karty) a ukáže dobu přepočtu. */
async function ulozKarty() {
  const msg = $("cardsMsg");
  try {
    prevezmiFormular();
  } catch (err) {
    msg.textContent = err.message;
    return;
  }
  const polozky = state.karty.map((k) => ({ card_key: k.klic, enabled: k.enabled, public: k.public, position: k.position, params: k.params }));
  msg.textContent = "Ukládám a přepočítávám…";
  $("btnSave").disabled = true;
  try {
    const res = await volejApi("PUT", `/api/admin/games/${encodeURIComponent(state.game.slug)}/cards`, polozky);
    state.karty = res.karty;
    vykresliTabulku();
    const p = res.prepocet;
    msg.textContent = p.recomputed
      ? `Uloženo. Přepočet ${p.draws_count} tahů trval ${formatujCislo(p.seconds, 1)} s.`
      : "Uloženo. Hra zatím nemá tahy, statistiky se nepřepočítaly.";
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    $("btnSave").disabled = false;
  }
}

/** Vrátí formulář na výchozí hodnoty registru (uloží se až tlačítkem Uložit). */
function obnovVychozi() {
  state.karty.forEach((k) => {
    k.enabled = k.default.enabled;
    k.public = k.default.public;
    k.position = k.default.position;
    k.params = Object.fromEntries(k.schema.map((p) => [p.nazev, p.vychozi]));
  });
  state.karty.sort((a, b) => a.position - b.position);
  vykresliTabulku();
  $("cardsMsg").textContent = "Výchozí nastavení je ve formuláři — uložte ho tlačítkem Uložit a přepočítat.";
}

/** Vykreslí tlačítka her a přepne na zvolenou hru. */
async function vyberHru(slug) {
  state.game = state.games.find((g) => g.slug === slug) || state.games[0];
  $("gameTitle").textContent = `Karty – ${state.game.name}`;
  $("gameTabs").innerHTML = state.games.map((g) => `
    <button type="button" class="regime-btn${g.slug === state.game.slug ? " active" : ""}" data-game="${escapuj(g.slug)}">${escapuj(g.name)}</button>`).join("");
  $("gameTabs").querySelectorAll("[data-game]").forEach((btn) => btn.addEventListener("click", () => vyberHru(btn.dataset.game)));
  $("cardsMsg").textContent = "";
  try {
    await nactiKarty();
  } catch (err) {
    $("cardsMsg").textContent = err.message;
  }
}

/** Ověří přihlášení správce a spustí stránku. */
async function hlavni() {
  let me;
  try {
    me = await nacti("/api/auth/me");
  } catch (err) {
    const why = err instanceof ChybaApi && err.status === 401
      ? `Nejste přihlášeni. <a href="/">Přihlaste se na hlavní stránce</a> účtem správce a vraťte se sem.`
      : `Nepodařilo se ověřit přihlášení: ${escapuj(err.message)}`;
    odepriPristup(why);
    return;
  }
  $("adminUser").textContent = me.email;
  if (!me.admin) {
    odepriPristup(`Tento účet nemá oprávnění správce (nebo nemá ověřený e-mail). <a href="/">Zpět na přehled</a>`);
    return;
  }
  $("adminUser").classList.remove("pill-anon");
  $("adminStatus").textContent = "Nastavení platí pro zvolenou loterii.";
  zobraz($("adminApp"), true);
  $("btnSave").addEventListener("click", ulozKarty);
  $("btnReset").addEventListener("click", obnovVychozi);
  state.games = await nacti("/api/games");
  await vyberHru(new URLSearchParams(location.search).get("hra") || state.games[0].slug);
}

hlavni();
