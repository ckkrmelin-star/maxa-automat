// Admin page entry: checks the session, renders game tabs and wires the upload, form and table modules.
import { ApiError, get } from "./api.js";
import { initDrawForm, setFormGame } from "./admin-form.js";
import { initDrawTable, loadDraws } from "./admin-table.js";
import { initUpload, setUploadGame } from "./admin-upload.js";
import { $, esc, fmtInt, show } from "./util.js";

const state = { games: [], game: null };

function deny(html) {
  const box = $("denied");
  box.innerHTML = html;
  show(box, true);
  show($("adminApp"), false);
  $("drawsBadge").textContent = "Bez přístupu";
  $("adminStatus").textContent = "Správa dat je dostupná jen správcům.";
}

function setCount(total) {
  $("drawsBadge").textContent = `${fmtInt(total)} tahů`;
  $("regimeMeta").textContent = `Hra: ${state.game.name} · ${state.game.operator} · ${fmtInt(total)} tahů v databázi`;
}

function renderTabs() {
  $("gameTabs").innerHTML = state.games.map((g) => `
    <button type="button" class="regime-btn${g.slug === state.game.slug ? " active" : ""}" data-game="${esc(g.slug)}">
      ${esc(g.name)}</button>`).join("");
  $("gameTabs").querySelectorAll("[data-game]").forEach((btn) => {
    btn.addEventListener("click", () => selectGame(btn.dataset.game));
  });
}

async function selectGame(slug) {
  state.game = state.games.find((g) => g.slug === slug) || state.games[0];
  localStorage.setItem("adminHra", state.game.slug);
  $("gameTitle").textContent = `Správa dat – ${state.game.name}`;
  renderTabs();
  setUploadGame(state.game);
  setFormGame(state.game);
  await loadDraws(state.game, 0);
}

async function main() {
  let me;
  try {
    me = await get("/api/auth/me");
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      deny(`Nejste přihlášeni. <a href="/">Přihlaste se na hlavní stránce</a> účtem správce a vraťte se sem.`);
    } else {
      deny(`Nepodařilo se ověřit přihlášení: ${esc(err.message)}`);
    }
    return;
  }
  $("adminUser").textContent = me.email;
  if (!me.admin) {
    const why = me.verified ? "Tento účet nemá oprávnění správce." : "Nejprve potvrďte e-mail účtu správce.";
    deny(`${esc(why)} <a href="/">Zpět na přehled</a>`);
    return;
  }
  $("adminUser").classList.remove("pill-anon");
  $("adminStatus").textContent = "Nahrané tahy se ihned uloží a statistiky hry se přepočítají.";
  show($("adminApp"), true);

  try {
    state.games = await get("/api/games");
  } catch (err) {
    deny(`Nepodařilo se načíst seznam her: ${esc(err.message)}`);
    return;
  }
  const changed = (total) => {
    setCount(total);
    loadDraws(state.game, 0);
  };
  initUpload(changed);
  initDrawForm(changed);
  initDrawTable(setCount);
  const wanted = new URLSearchParams(location.search).get("hra") || localStorage.getItem("adminHra");
  await selectGame(wanted);
}

main();
