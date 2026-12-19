// Cards available without a subscription: the three FREE cards of the original app.
import { esc, fmtInt, fmtP, slotLabel } from "../util.js";
import { ball, balls, card, row } from "./common.js";

const FOOTER_FREE = `<span>Veřejný přehled bez předplatného</span><span>Zdarma</span>`;
const DAYS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"];

function topCard(game, info, sliceName) {
  const pool = game.pools[0];
  const top = info.most[0];
  return card({
    kicker: sliceName === "all" ? "FREE statistika · Celý řetězec" : `FREE statistika · ${slotLabel(sliceName)}`,
    title: "Nejčastější čísla (celý řetězec)",
    body: `
      ${row("TOP 5 nejčastějších:", balls(info.most.map((x) => x.n), "green"))}
      ${row("5 nejméně tažených:", balls(info.least.map((x) => x.n), "muted"))}
      ${row("Rekordman řetězce:", top ? `č. ${esc(top.n)} (${fmtInt(top.count)}×)` : "—")}
      <p class="card-note">${fmtInt(info.draws)} tahů · ${pool.drawn} z ${pool.size}. Při férovém losování se četnosti
        liší jen náhodně – pořadí se v čase mění.</p>`,
    footer: FOOTER_FREE,
  });
}

function transitionList(chain, cls) {
  return (chain.top || []).map((t) => `
    <div class="mini-line">
      <span class="mini-pair">${ball(t.from, `mini ${cls}`)}<span class="muted">→</span>${ball(t.to, `mini ${cls}`)}</span>
      <b>${fmtInt(t.count)}×</b>
    </div>`).join("");
}

function markovCard(stats) {
  const chains = Object.entries(stats.free_markov || {});
  if (!chains.length) return "";
  const split = chains.length > 1;
  const colors = ["blue", "green", "purple"];
  const cols = chains.map(([name, chain], i) => `
    <div>
      <div class="mini-head mini-head-${i % 3}">${esc(split ? `${slotLabel(name)} TOP 5` : "TOP 5 přechodů")}</div>
      ${transitionList(chain, colors[i % 3])}
    </div>`).join("");
  const counts = chains.map(([name, c]) => `${split ? slotLabel(name) : "Všechny tahy"} (${fmtInt(c.draws)} tahů)`).join(" vs. ");
  const tops = chains.map(([, c]) => c.top[0]).filter(Boolean)
    .map((t) => `${String(t.from).padStart(2, "0")}→${String(t.to).padStart(2, "0")}`);
  const verdict = split ? ` Nejčastější přechod se ${new Set(tops).size > 1 ? "liší" : "shoduje"} (${tops.join(" vs. ")}).` : "";
  return card({
    kicker: split ? "FREE analýza · Oddělené řetězce" : "FREE analýza · Řetězec tahů",
    title: split ? `Markovův řetězec: ${chains.map(([n]) => slotLabel(n)).join(" vs. ")}` : "Markovův řetězec: nejčastější přechody",
    body: `<p class="card-note">${esc(split ? "Oddělená historie: " : "")}${esc(counts)}.${esc(verdict)}
      Číslo vlevo padlo v tahu, číslo vpravo v následujícím tahu téhož řetězce.</p>
      <div class="mini-cols">${cols}</div>`,
    footer: `<span>Zpětný rozbor ${split ? "samostatných řetězců" : "řetězce tahů"}</span><span>Zdarma</span>`,
  });
}

function weekdayCard(stats) {
  const wd = stats.weekday;
  if (!wd) return "";
  const rows = DAYS.map((d) => wd.categories.find((c) => c.name === d)).filter(Boolean).map((c) => `
    <div class="day-line">
      <span class="day-name">${esc(c.name.charAt(0).toUpperCase() + c.name.slice(1))}</span>
      <div class="day-chips">${c.top.map((t) => `<span class="day-chip">${ball(t.n, "mini muted")}<span>${fmtInt(t.count)}</span></span>`).join("")}</div>
    </div>`).join("");
  return card({
    kicker: `FREE přehled · Dny v týdnu (p = ${fmtP(wd.p)})`,
    title: "Top 4 nejčastější čísla podle dne",
    body: `${rows}<p class="card-note">p ≥ 0,05: čísla na dni v týdnu nezávisí – žebříčky jsou náhodné kolísání.</p>`,
    footer: `<span>Popisná statistika (bez vazby na den)</span><span>Zdarma</span>`,
  });
}

export function renderFree(stats, game, sliceName) {
  const slice = stats.slices[sliceName] || stats.slices.all;
  const info = slice.pools[game.pools[0].name];
  if (!info) return emptyHtml("Pro tuto hru zatím nejsou data.");
  return [topCard(game, info, sliceName), markovCard(stats), weekdayCard(stats)].join("");
}

export function emptyHtml(message) {
  return `<div class="empty-msg">${esc(message)}</div>`;
}
