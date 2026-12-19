// Vstupní bod stránky Správa dat: ověří přihlášení, vykreslí záložky her a propojí moduly nahrávání, formuláře a tabulky.
import { ChybaApi, nacti } from "./api.js";
import { inicializujFormularTahu, nastavHruFormulare } from "./admin-form.js";
import { inicializujTabulkuTahu, nactiTahy } from "./admin-table.js";
import { inicializujNahravani, nastavHruNahravani } from "./admin-upload.js";
import { $, escapuj, formatujCele, zobraz } from "./util.js";

const state = { games: [], game: null };

/** Skryje správu dat a zobrazí důvod odepření přístupu. */
function odepriPristup(html) {
  const box = $("denied");
  box.innerHTML = html;
  zobraz(box, true);
  zobraz($("adminApp"), false);
  $("drawsBadge").textContent = "Bez přístupu";
  $("adminStatus").textContent = "Správa dat je dostupná jen správcům.";
}

/** Zobrazí počet tahů zvolené hry v databázi. */
function nastavPocet(total) {
  $("drawsBadge").textContent = `${formatujCele(total)} tahů`;
  $("regimeMeta").textContent = `Hra: ${state.game.name} · ${state.game.operator} · ${formatujCele(total)} tahů v databázi`;
}

/** Vykreslí záložky her. */
function vykresliZalozky() {
  $("gameTabs").innerHTML = state.games.map((g) => `
    <button type="button" class="regime-btn${g.slug === state.game.slug ? " active" : ""}" data-game="${escapuj(g.slug)}">
      ${escapuj(g.name)}</button>`).join("");
  $("gameTabs").querySelectorAll("[data-game]").forEach((btn) => {
    btn.addEventListener("click", () => vyberHru(btn.dataset.game));
  });
}

/** Přepne hru ve všech kartách správy dat. */
async function vyberHru(slug) {
  state.game = state.games.find((g) => g.slug === slug) || state.games[0];
  localStorage.setItem("adminHra", state.game.slug);
  $("gameTitle").textContent = `Správa dat – ${state.game.name}`;
  vykresliZalozky();
  nastavHruNahravani(state.game);
  nastavHruFormulare(state.game);
  await nactiTahy(state.game, 0);
}

/** Ověří přihlášení správce a spustí stránku. */
async function hlavni() {
  let me;
  try {
    me = await nacti("/api/auth/me");
  } catch (err) {
    if (err instanceof ChybaApi && err.status === 401) {
      odepriPristup(`Nejste přihlášeni. <a href="/">Přihlaste se na hlavní stránce</a> účtem správce a vraťte se sem.`);
    } else {
      odepriPristup(`Nepodařilo se ověřit přihlášení: ${escapuj(err.message)}`);
    }
    return;
  }
  $("adminUser").textContent = me.email;
  if (!me.admin) {
    const why = me.verified ? "Tento účet nemá oprávnění správce." : "Nejprve potvrďte e-mail účtu správce.";
    odepriPristup(`${escapuj(why)} <a href="/">Zpět na přehled</a>`);
    return;
  }
  $("adminUser").classList.remove("pill-anon");
  $("adminStatus").textContent = "Nahrané tahy se ihned uloží a statistiky hry se přepočítají.";
  zobraz($("adminApp"), true);

  try {
    state.games = await nacti("/api/games");
  } catch (err) {
    odepriPristup(`Nepodařilo se načíst seznam her: ${escapuj(err.message)}`);
    return;
  }
  const poZmene = (total) => {
    nastavPocet(total);
    nactiTahy(state.game, 0);
  };
  inicializujNahravani(poZmene);
  inicializujFormularTahu(poZmene);
  inicializujTabulkuTahu(nastavPocet);
  const wanted = new URLSearchParams(location.search).get("hra") || localStorage.getItem("adminHra");
  await vyberHru(wanted);
}

hlavni();
