// Subscriber cards built from /api/games/{slug}/pro.
import { esc, fmtInt, fmtNum, slotLabel } from "../util.js";
import { ball, balls, card, lastDrawsCard, pValue, row, uniformityHtml } from "./common.js";
import { cardsPart1 } from "./original.js";
import { cardsPart2 } from "./original2.js";
import { testCards } from "./tests.js";

function transitionsCard(tr) {
  if (!tr || !tr.sources.length) return "";
  const rows = tr.sources.map((s) => `
    <tr><td>${ball(s.from)}</td>
      <td>${s.top.slice(0, 3).map((c) => `${ball(c.to, "blue")} <span class="stat-sub">${fmtInt(c.observed)}× / ${fmtNum(c.expected, 1)}</span>`).join(" ")}</td>
      <td>${pValue(s.top[0]?.q, "q")}</td></tr>`).join("");
  return card({
    title: "Přechody z posledního tahu",
    kicker: `${fmtInt(tr.tests)} testů · významných po korekci: ${fmtInt(tr.significant)}`,
    body: `<p class="card-note">Jak často po čísle z posledního tahu padlo v dalším tahu jiné číslo (pozorováno / očekáváno).
      Hodnota q je po Benjamini-Hochbergově korekci; q ≥ 0,05 znamená běžný náhodný výkyv.</p>
      <div class="table-wrap"><table><thead><tr><th>Z čísla</th><th>Nejčastější následníci</th><th>Nejsilnější</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

function combosCard(title, combos) {
  if (!combos) return "";
  const rows = combos.top.map((c) => `
    <tr><td>${balls(c.numbers)}</td><td>${fmtInt(c.observed)}×</td><td>${fmtNum(c.ratio, 2)}×</td><td>${pValue(c.q, "q")}</td></tr>`).join("");
  return card({
    title,
    kicker: `očekáváno ${fmtNum(combos.expected, 2)}× · ${fmtInt(combos.tuples)} kombinací · významných: ${fmtInt(combos.significant)}`,
    body: `<p class="card-note">Nejčastější kombinace mají poměr nad 1 vždy – vybíráme maximum z tisíců možností.
      Proto rozhoduje q po korekci, ne samotný poměr.</p>
      <div class="table-wrap"><table><thead><tr><th>Čísla</th><th>Pozorováno</th><th>Poměr</th><th>q</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

function positionsCard(positions) {
  if (!positions) return "";
  const rows = positions.map((p) => `
    <tr><td>${p.position}.</td><td>${p.top.map((t) => `${ball(t.n)} <span class="stat-sub">${fmtInt(t.count)}×</span>`).join(" ")}</td>
      <td>${fmtNum(p.expected, 1)}</td><td>${pValue(p.p)}</td></tr>`).join("");
  return card({
    title: "Pořadí tažení: nejčastější čísla na pozici",
    body: `<div class="table-wrap"><table><thead><tr><th>Pozice</th><th>Nejčastější</th><th>Očekáváno</th><th>Test</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

function backtestCard(bt) {
  if (!bt) return "";
  const rows = bt.rules.map((r) => `
    <tr><td>${esc(r.label)}</td><td>${fmtInt(r.steps)}</td><td>${fmtNum(r.mean_hits, 3)}</td>
      <td>${fmtNum(r.ci95[0], 3)} – ${fmtNum(r.ci95[1], 3)}</td><td>${pValue(r.p)}</td></tr>`).join("");
  return card({
    wide: true,
    title: "Zpětný test jednoduchých pravidel proti náhodě",
    kicker: `výběr ${bt.pick} čísel · očekávaně ${fmtNum(bt.expected_hits, 3)} trefených na tah`,
    body: `<p class="card-note">Každé pravidlo vybíralo čísla jen z tahů před testovaným tahem. Pokud interval spolehlivosti
      obsahuje očekávanou hodnotu, pravidlo není lepší než náhodný výběr.</p>
      <div class="table-wrap"><table><thead><tr><th>Pravidlo</th><th>Testů</th><th>Průměr trefených</th><th>95% interval</th><th>Rozdíl od náhody</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

function slotsCard(cmp) {
  if (!cmp) return "";
  const rows = Object.entries(cmp.slots).map(([name, s]) =>
    row(`${slotLabel(name)} (${fmtInt(s.draws)} tahů)`, balls(s.top))).join("");
  return card({
    title: "Liší se časy tahů?",
    kicker: "Test homogenity četností",
    body: `${rows}${row("Chí² test", `${fmtNum(cmp.stat, 1)} (df ${fmtInt(cmp.df)}) · ${pValue(cmp.p)}`)}`,
  });
}

function extraPoolCard(pool, info) {
  const ranked = info.numbers.slice().sort((a, b) => b.count - a.count || a.n - b.n);
  return card({
    title: `${pool.label}: nejčastější a nejméně tažená`,
    kicker: `${fmtInt(info.draws)} tahů · ${pool.drawn} z ${pool.size}`,
    body: `${row("TOP 5 nejčastějších:", balls(ranked.slice(0, 5).map((x) => x.n), "gold"))}
      ${row("5 nejméně tažených:", balls(ranked.slice(-5).reverse().map((x) => x.n), "muted"))}
      ${uniformityHtml(info.uniformity)}`,
  });
}

/** ctx: { regime, lastDate, target } – labels of the selected regime for the original cards. */
export function renderPro(pro, stats, game, ctx) {
  const main = game.pools[0];
  const info = pro.pools[main.name];
  const m = info && info.model;
  const parts = [];
  if (m) parts.push(cardsPart1(ctx, m), cardsPart2(ctx, pro, m, info, game));
  else parts.push(lastDrawsCard(game, stats.last_draws));
  game.pools.slice(1).forEach((pool) => {
    if (pro.pools[pool.name]) parts.push(extraPoolCard(pool, pro.pools[pool.name]));
  });
  const extra = [];
  game.pools.forEach((pool, idx) => {
    const pi = pro.pools[pool.name];
    if (!pi) return;
    if (pool.ordered) extra.push(positionsCard(pi.positions));
    if (idx === 0) {
      extra.push(transitionsCard(pi.transitions), combosCard("Nejčastější dvojice (Poisson + BH)", pi.pairs),
        combosCard("Nejčastější trojice (Poisson + BH)", pi.triples), backtestCard(pi.backtest));
    }
  });
  if (pro.slice === "all") extra.push(slotsCard(pro.slot_comparison));
  extra.push(testCards(pro, game));
  parts.push(`<details class="extra-section">
    <summary>Statistické testy z původního reportu (rovnoměrnost, struktura tahů, nezávislost, kalendář)</summary>
    <div class="cards-grid">${extra.join("")}</div></details>`);
  return parts.join("");
}
