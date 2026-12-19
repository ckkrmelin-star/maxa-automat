// Application entry: game/slice selection, loading data and rendering free or subscriber views.
import { ApiError, get } from "./api.js";
import { currentUser, initAuth } from "./auth.js";
import { bindPricing, pricingHtml } from "./billing.js";
import { emptyHtml, renderFree } from "./render/free.js";
import { bindMatrix } from "./render/original2.js";
import { renderPro } from "./render/pro.js";
import { poolDrawHtml } from "./render/common.js";
import { $, esc, fmtDateTime, fmtInt, show, slotLabel } from "./util.js";

const state = { games: [], game: null, slice: "all", stats: null, loadSeq: 0 };

// Regime buttons as in the original app (MAXA draw times); other games use plain slot labels.
const SLOT_TIMES = { odpoledne: "14:10", vecer: "18:10" };

function regimeLabel(name, long = false) {
  if (name === "all") return long ? "Všechny tahy (kombinovaně)" : "Všechny tahy";
  const time = state.game && state.game.slug === "maxa" ? SLOT_TIMES[name] : null;
  return `${long ? "Pouze " : ""}${slotLabel(name)}${time ? ` (${time})` : ""}`;
}

/** Labels the original cards need: regime name, date of its last draw and the next draw time. */
function regimeContext() {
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
    regime: regimeLabel(state.slice, true),
    lastDate: last ? `${fmtDateTime(last.drawn_at)}${last.slot ? ` ${slotLabel(last.slot)}` : ""}` : "–",
    target: target ? regimeLabel(target) : "",
  };
}

function gameFromUrl() {
  const slug = new URLSearchParams(location.search).get("hra") || localStorage.getItem("hra");
  return state.games.find((g) => g.slug === slug) || state.games[0];
}

function renderTabs() {
  $("gameTabs").innerHTML = state.games.map((g) => `
    <button type="button" class="regime-btn${g.slug === state.game.slug ? " active" : ""}" data-game="${esc(g.slug)}">
      ${esc(g.name)}</button>`).join("");
  $("gameTabs").querySelectorAll("[data-game]").forEach((btn) => {
    btn.addEventListener("click", () => selectGame(btn.dataset.game));
  });
}

function renderSlices() {
  const names = state.stats ? Object.keys(state.stats.slices) : [];
  const bar = $("sliceBar");
  show(bar, names.length > 1);
  bar.innerHTML = names.map((n) => `
    <button type="button" class="regime-btn${n === state.slice ? " active" : ""}" data-slice="${esc(n)}">${esc(regimeLabel(n, true))}</button>`).join("");
  bar.querySelectorAll("[data-slice]").forEach((btn) => {
    btn.addEventListener("click", () => {
      state.slice = btn.dataset.slice;
      render();
    });
  });
}

function renderHeader() {
  const s = state.stats;
  $("gameTitle").textContent = `${state.game.name} – Analytický přehled`;
  $("totalDrawsBadge").textContent = s ? `${fmtInt(s.draws_count)} tahů` : "Bez dat";
  $("sourceStatus").textContent = s
    ? `Data ${fmtDateTime(s.first_draw_at)} – ${fmtDateTime(s.last_draw_at)} · přepočteno ${fmtDateTime(s.computed_at)}`
    : "Statistiky pro tuto hru zatím nejsou k dispozici.";
  const meta = s ? (s.slices[state.slice] || s.slices.all) : null;
  $("regimeMeta").innerHTML = meta
    ? `Režim: <strong>${esc(regimeLabel(state.slice, true))}</strong> (${fmtInt(meta.draws)} tahů) · Zdrojový tah: <strong>${esc(regimeContext().lastDate)}</strong>`
    : "Režim: –";
  const latest = s ? s.last_draws.slice(0, 2) : [];
  $("latestDraws").innerHTML = latest.map((d, i) => `
    <div class="draw-box">
      <div class="draw-meta">
        <span class="draw-date-fixed">${fmtDateTime(d.drawn_at)}</span>
        <span class="draw-tag">${i === 0 ? "Poslední tah" : "Předchozí tah"}${d.slot ? ` · ${esc(slotLabel(d.slot))}` : ""}</span>
      </div>
      ${poolDrawHtml(state.game, d.numbers)}
    </div>`).join("");
}

async function render() {
  const seq = ++state.loadSeq;
  const content = $("cardsGrid");
  renderSlices();
  renderHeader();
  if (!state.stats) {
    content.innerHTML = emptyHtml("Pro tuto hru zatím nejsou spočítané statistiky. Zkuste to prosím později.");
    return;
  }
  const me = currentUser();
  if (me && me.pro) {
    content.innerHTML = emptyHtml("Načítám podrobné statistiky…");
    try {
      const pro = await get(`/api/games/${encodeURIComponent(state.game.slug)}/pro?slice=${encodeURIComponent(state.slice)}`);
      if (seq !== state.loadSeq) return; // a newer selection won the race
      content.innerHTML = renderPro(pro, state.stats, state.game, regimeContext());
      const main = pro.pools[state.game.pools[0].name];
      bindMatrix(content, main && main.model);
      return;
    } catch (err) {
      if (seq !== state.loadSeq) return;
      if (!(err instanceof ApiError) || ![401, 402].includes(err.status)) {
        content.innerHTML = emptyHtml(err.message);
        return;
      }
    }
  }
  content.innerHTML = renderFree(state.stats, state.game, state.slice) + pricingHtml(me);
  bindPricing(content, me);
}

async function selectGame(slug, slice = "all") {
  state.game = state.games.find((g) => g.slug === slug) || state.games[0];
  state.slice = slice;
  localStorage.setItem("hra", state.game.slug);
  const url = new URL(location.href);
  url.searchParams.set("hra", state.game.slug);
  history.replaceState(null, "", url);
  renderTabs();
  $("cardsGrid").innerHTML = emptyHtml("Načítám…");
  try {
    state.stats = await get(`/api/games/${encodeURIComponent(state.game.slug)}/stats`);
  } catch (err) {
    state.stats = null;
    if (!(err instanceof ApiError) || err.status !== 404) {
      $("cardsGrid").innerHTML = emptyHtml(err.message);
      return;
    }
  }
  await render();
}

async function boot() {
  await initAuth(() => render());
  $("btnRefresh").addEventListener("click", async () => {
    const btn = $("btnRefresh");
    btn.disabled = true;
    btn.textContent = "↻ Načítám...";
    try {
      await selectGame(state.game.slug, state.slice);
    } finally {
      btn.disabled = false;
      btn.textContent = "↻ Obnovit";
    }
  });
  try {
    state.games = await get("/api/games");
  } catch (err) {
    $("sourceStatus").textContent = err.message;
    return;
  }
  await selectGame(gameFromUrl().slug);
}

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}
boot();
