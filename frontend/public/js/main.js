// Vstupní bod aplikace: výběr hry a výřezu dat (režimu), načtení statistik a vykreslení veřejného pohledu nebo pohledu pro předplatitele.
import { ChybaApi, nacti } from "./api.js";
import { aktualniUzivatel, inicializujPrihlaseni } from "./auth.js";
import { htmlCeniku, nactiCenik, navazCenik } from "./billing.js";
import { htmlPrazdne } from "./render/free.js";
import { navazKarty, vykresliKarty } from "./render/karty.js";
import { htmlTahuOsudi } from "./render/common.js";
import { $, escapuj, formatujDatumCas, formatujCele, zobraz, popisekCasuTahu } from "./util.js";

const state = { games: [], game: null, slice: "all", stats: null, loadSeq: 0 };

// Tlačítka režimů jako v původní aplikaci (časy tahů MAXA); ostatní hry používají prosté popisky časů.
const SLOT_TIMES = { odpoledne: "14:10", vecer: "18:10" };

/** Popisek režimu (výřezu dat); u MAXA doplní čas tahu. */
function popisekRezimu(name, long = false) {
  if (name === "all") return long ? "Všechny tahy (kombinovaně)" : "Všechny tahy";
  const time = state.game && state.game.slug === "maxa" ? SLOT_TIMES[name] : null;
  return `${long ? "Pouze " : ""}${popisekCasuTahu(name)}${time ? ` (${time})` : ""}`;
}

/** Popisky, které potřebují původní karty: název režimu, datum jeho posledního tahu a čas příštího tahu. */
function kontextRezimu() {
  const s = state.stats;
  const draws = s.last_draws || [];
  const last = (state.slice === "all" ? draws[0] : draws.find((d) => d.slot === state.slice)) || draws[0];
  const slots = state.game.slots || [];
  let target = state.slice !== "all" ? state.slice : null;
  if (!target && last && last.slot && slots.length) {
    const i = slots.indexOf(last.slot);
    target = slots[(i + 1) % slots.length];
  }
  return {
    regime: popisekRezimu(state.slice, true),
    lastDate: last ? `${formatujDatumCas(last.drawn_at)}${last.slot ? ` ${popisekCasuTahu(last.slot)}` : ""}` : "–",
    target: target ? popisekRezimu(target) : "",
  };
}

/** Hra podle parametru ?hra=, posledního výběru nebo první v seznamu. */
function hraZAdresy() {
  const slug = new URLSearchParams(location.search).get("hra") || localStorage.getItem("hra");
  return state.games.find((g) => g.slug === slug) || state.games[0];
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

/** Vykreslí tlačítka výřezů dat (režimů) zvolené hry. */
function vykresliVyrezy() {
  const names = state.stats ? Object.keys(state.stats.slices) : [];
  const bar = $("sliceBar");
  zobraz(bar, names.length > 1);
  bar.innerHTML = names.map((n) => `
    <button type="button" class="regime-btn${n === state.slice ? " active" : ""}" data-slice="${escapuj(n)}">${escapuj(popisekRezimu(n, true))}</button>`).join("");
  bar.querySelectorAll("[data-slice]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.slice = btn.dataset.slice;
      vykresli();
    });
  });
}

/** Vykreslí hlavičku: název hry, počet tahů, zdroj dat a poslední tahy. */
function vykresliHlavicku() {
  const s = state.stats;
  $("gameTitle").textContent = `${state.game.name} – Analytický přehled`;
  $("totalDrawsBadge").textContent = s ? `${formatujCele(s.draws_count)} tahů` : "Bez dat";
  $("sourceStatus").textContent = s
    ? `Data ${formatujDatumCas(s.first_draw_at)} – ${formatujDatumCas(s.last_draw_at)} · přepočteno ${formatujDatumCas(s.computed_at)}`
    : "Statistiky pro tuto hru zatím nejsou k dispozici.";
  const meta = s ? (s.slices[state.slice] || s.slices.all) : null;
  $("regimeMeta").innerHTML = meta
    ? `Režim: <strong>${escapuj(popisekRezimu(state.slice, true))}</strong> (${formatujCele(meta.draws)} tahů) · Zdrojový tah: <strong>${escapuj(kontextRezimu().lastDate)}</strong>`
    : "Režim: –";
  const latest = s ? s.last_draws.slice(0, 2) : [];
  $("latestDraws").innerHTML = latest.map((d, i) => `
    <div class="draw-box">
      <div class="draw-meta">
        <span class="draw-date-fixed">${formatujDatumCas(d.drawn_at)}</span>
        <span class="draw-tag">${i === 0 ? "Poslední tah" : "Předchozí tah"}${d.slot ? ` · ${escapuj(popisekCasuTahu(d.slot))}` : ""}</span>
      </div>
      ${htmlTahuOsudi(state.game, d.numbers)}
    </div>`).join("");
}

/** Kontext pro renderery karet: hra, výřez a popisky režimu. */
function kontextKaret(posledniTahy = null) {
  return { game: state.game, slice: state.slice, rezim: kontextRezimu(), posledniTahy };
}

/** Vykreslí karty: s přístupem ke hře všechny zapnuté karty, jinak veřejné karty s ceníkem. */
async function vykresli() {
  const seq = ++state.loadSeq;
  const content = $("cardsGrid");
  vykresliVyrezy();
  vykresliHlavicku();
  if (!state.stats) {
    content.innerHTML = htmlPrazdne("Pro tuto hru zatím nejsou spočítané statistiky. Zkuste to prosím později.");
    return;
  }
  const me = aktualniUzivatel();
  if (me && me.pristup?.includes(state.game.slug)) {
    content.innerHTML = htmlPrazdne("Načítám podrobné statistiky…");
    try {
      const pro = await nacti(`/api/games/${encodeURIComponent(state.game.slug)}/pro?slice=${encodeURIComponent(state.slice)}`);
      if (seq !== state.loadSeq) return; // mezitím vyhrál novější výběr
      content.innerHTML = `<p class="gen-link-bar"><a href="/generator.html?hra=${encodeURIComponent(state.game.slug)}">Rozpis čísel podle zvolené metody →</a></p>${vykresliKarty(pro.karty, kontextKaret(state.stats.last_draws))}`;
      navazKarty(content, pro.karty);
      return;
    } catch (err) {
      if (seq !== state.loadSeq) return;
      if (!(err instanceof ChybaApi) || ![401, 402].includes(err.status)) {
        content.innerHTML = htmlPrazdne(err.message);
        return;
      }
    }
  }
  const slice = state.stats.slices[state.slice] || state.stats.slices.all;
  const karty = slice ? slice.karty || [] : [];
  const cenik = await nactiCenik(state.game);
  if (seq !== state.loadSeq) return;
  content.innerHTML = vykresliKarty(karty, kontextKaret()) + htmlCeniku(me, state.game, cenik);
  navazKarty(content, karty);
  navazCenik(content, me, state.game);
}

/** Přepne hru, uloží výběr do adresy i localStorage a načte její statistiky. */
async function vyberHru(slug, slice = "all") {
  state.game = state.games.find((g) => g.slug === slug) || state.games[0];
  state.slice = slice;
  localStorage.setItem("hra", state.game.slug);
  const url = new URL(location.href);
  url.searchParams.set("hra", state.game.slug);
  history.replaceState(null, "", url);
  vykresliZalozky();
  $("cardsGrid").innerHTML = htmlPrazdne("Načítám…");
  try {
    state.stats = await nacti(`/api/games/${encodeURIComponent(state.game.slug)}/stats`);
  } catch (err) {
    state.stats = null;
    if (!(err instanceof ChybaApi) || err.status !== 404) {
      $("cardsGrid").innerHTML = htmlPrazdne(err.message);
      return;
    }
  }
  await vykresli();
}

/** Spustí aplikaci: přihlášení, tlačítko obnovy a seznam her. */
async function spust() {
  await inicializujPrihlaseni(() => vykresli());
  $("btnRefresh").addEventListener("click", async () => {
    const btn = $("btnRefresh");
    btn.disabled = true;
    btn.textContent = "↻ Načítám...";
    try {
      await vyberHru(state.game.slug, state.slice);
    } finally {
      btn.disabled = false;
      btn.textContent = "↻ Obnovit";
    }
  });
  try {
    state.games = await nacti("/api/games");
  } catch (err) {
    $("sourceStatus").textContent = err.message;
    return;
  }
  await vyberHru(hraZAdresy().slug);
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
spust();
