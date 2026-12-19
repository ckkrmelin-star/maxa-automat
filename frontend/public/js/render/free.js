// Karty dostupné bez předplatného: tři FREE karty původní aplikace.
import { escapuj, formatujCele, formatujP, popisekCasuTahu } from "../util.js";
import { kulicka, kulicky, karta, radek } from "./common.js";

const FOOTER_FREE = `<span>Veřejný přehled bez předplatného</span><span>Zdarma</span>`;
const DAYS = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"];

/** Karta nejčastějších a nejméně tažených čísel. */
function kartaNejcastejsich(game, info, sliceName) {
  const pool = game.pools[0];
  const top = info.most[0];
  return karta({
    kicker: sliceName === "all" ? "FREE statistika · Celý řetězec" : `FREE statistika · ${popisekCasuTahu(sliceName)}`,
    title: "Nejčastější čísla (celý řetězec)",
    body: `
      ${radek("TOP 5 nejčastějších:", kulicky(info.most.map((x) => x.n), "green"))}
      ${radek("5 nejméně tažených:", kulicky(info.least.map((x) => x.n), "muted"))}
      ${radek("Rekordman řetězce:", top ? `č. ${escapuj(top.n)} (${formatujCele(top.count)}×)` : "—")}
      <p class="card-note">${formatujCele(info.draws)} tahů · ${pool.drawn} z ${pool.size}. Při férovém losování se četnosti
        liší jen náhodně – pořadí se v čase mění.</p>`,
    footer: FOOTER_FREE,
  });
}

/** Seznam nejčastějších přechodů „číslo → číslo“. */
function seznamPrechodu(chain, cls) {
  return (chain.top || []).map((t) => `
    <div class="mini-line">
      <span class="mini-pair">${kulicka(t.from, `mini ${cls}`)}<span class="muted">→</span>${kulicka(t.to, `mini ${cls}`)}</span>
      <b>${formatujCele(t.count)}×</b>
    </div>`).join("");
}

/** Karta Markovova řetězce: nejčastější přechody mezi tahy. */
function kartaMarkov(stats) {
  const chains = Object.entries(stats.free_markov || {});
  if (!chains.length) return "";
  const split = chains.length > 1;
  const colors = ["blue", "green", "purple"];
  const cols = chains.map(([name, chain], i) => `
    <div>
      <div class="mini-head mini-head-${i % 3}">${escapuj(split ? `${popisekCasuTahu(name)} TOP 5` : "TOP 5 přechodů")}</div>
      ${seznamPrechodu(chain, colors[i % 3])}
    </div>`).join("");
  const counts = chains.map(([name, c]) => `${split ? popisekCasuTahu(name) : "Všechny tahy"} (${formatujCele(c.draws)} tahů)`).join(" vs. ");
  const tops = chains.map(([, c]) => c.top[0]).filter(Boolean)
    .map((t) => `${String(t.from).padStart(2, "0")}→${String(t.to).padStart(2, "0")}`);
  const verdict = split ? ` Nejčastější přechod se ${new Set(tops).size > 1 ? "liší" : "shoduje"} (${tops.join(" vs. ")}).` : "";
  return karta({
    kicker: split ? "FREE analýza · Oddělené řetězce" : "FREE analýza · Řetězec tahů",
    title: split ? `Markovův řetězec: ${chains.map(([n]) => popisekCasuTahu(n)).join(" vs. ")}` : "Markovův řetězec: nejčastější přechody",
    body: `<p class="card-note">${escapuj(split ? "Oddělená historie: " : "")}${escapuj(counts)}.${escapuj(verdict)}
      Číslo vlevo padlo v tahu, číslo vpravo v následujícím tahu téhož řetězce.</p>
      <div class="mini-cols">${cols}</div>`,
    footer: `<span>Zpětný rozbor ${split ? "samostatných řetězců" : "řetězce tahů"}</span><span>Zdarma</span>`,
  });
}

/** Karta nejčastějších čísel podle dne v týdnu. */
function kartaDnuVTydnu(stats) {
  const wd = stats.weekday;
  if (!wd) return "";
  const rows = DAYS.map((d) => wd.categories.find((c) => c.name === d)).filter(Boolean).map((c) => `
    <div class="day-line">
      <span class="day-name">${escapuj(c.name.charAt(0).toUpperCase() + c.name.slice(1))}</span>
      <div class="day-chips">${c.top.map((t) => `<span class="day-chip">${kulicka(t.n, "mini muted")}<span>${formatujCele(t.count)}</span></span>`).join("")}</div>
    </div>`).join("");
  return karta({
    kicker: `FREE přehled · Dny v týdnu (p = ${formatujP(wd.p)})`,
    title: "Top 4 nejčastější čísla podle dne",
    body: `${rows}<p class="card-note">p ≥ 0,05: čísla na dni v týdnu nezávisí – žebříčky jsou náhodné kolísání.</p>`,
    footer: `<span>Popisná statistika (bez vazby na den)</span><span>Zdarma</span>`,
  });
}

/** Veřejný pohled: tři karty dostupné zdarma. */
export function vykresliVerejnyPohled(stats, game, sliceName) {
  const slice = stats.slices[sliceName] || stats.slices.all;
  const info = slice.pools[game.pools[0].name];
  if (!info) return htmlPrazdne("Pro tuto hru zatím nejsou data.");
  return [kartaNejcastejsich(game, info, sliceName), kartaMarkov(stats), kartaDnuVTydnu(stats)].join("");
}

/** Zpráva místo karet (načítání, chyba, žádná data). */
export function htmlPrazdne(message) {
  return `<div class="empty-msg">${escapuj(message)}</div>`;
}
