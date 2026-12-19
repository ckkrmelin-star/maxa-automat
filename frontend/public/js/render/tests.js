// Statistical tests from the original report (vypocet.py): structure of draws, order statistics,
// serial dependence, calendar. Every card shows the value expected under a fair draw and a p-value.
import { esc, fmtInt, fmtNum, slotLabel } from "../util.js";
import { ball, balls, card, pValue, row } from "./common.js";

const note = (txt) => `<p class="card-note">${esc(txt)}</p>`;
const pct = (x) => `${fmtNum(100 * x, 1)} %`;

/** Observed vs expected share as a tiny SVG bar (no inline styles: only SVG attributes). */
function bar(share, expected, max) {
  const w = (v) => Math.max(0, Math.min(100, (100 * v) / (max || 1))).toFixed(1);
  return `<svg class="dist-bar" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
    <rect class="dist-obs" x="0" y="1" height="8" width="${w(share)}"></rect>
    <line class="dist-exp" x1="${w(expected)}" x2="${w(expected)}" y1="0" y2="10"></line></svg>`;
}

function distTable(dist, firstCol) {
  const max = Math.max(...dist.rows.map((r) => Math.max(r.share, r.share_expected)));
  const rows = dist.rows.map((r) => `<tr><td>${esc(r.label)}</td><td>${fmtInt(r.observed)}</td><td>${fmtNum(r.expected, 1)}</td>
    <td>${pct(r.share)} / ${pct(r.share_expected)}</td><td>${bar(r.share, r.share_expected, max)}</td></tr>`).join("");
  return `<div class="table-wrap"><table class="dist-table"><thead><tr><th>${esc(firstCol)}</th><th>Tahů</th><th>Očekáváno</th>
    <th>Podíl / teorie</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
    ${row("Chí² test shody", `${fmtNum(dist.stat, 2)} (df ${dist.df}) · ${pValue(dist.p)}`)}`;
}

function structureCards(pool, info) {
  const s = info.structure;
  if (!s) return [];
  const half = s.low.boundary;
  const out = [
    card({ title: `${pool.label}: sudá a lichá čísla`, kicker: "Struktura tahu",
      body: row("Průměrně lichých v tahu", `${fmtNum(s.odd.mean, 2)} (teorie ${fmtNum(s.odd.mean_expected, 2)})`)
        + distTable(s.odd, "Lichých") + note("Teorie = hypergeometrické rozdělení při férovém losování bez vracení.") }),
    card({ title: `${pool.label}: nízká (1–${half}) a vysoká čísla`, kicker: "Struktura tahu",
      body: row("Průměrně nízkých v tahu", `${fmtNum(s.low.mean, 2)} (teorie ${fmtNum(s.low.mean_expected, 2)})`)
        + distTable(s.low, "Nízkých") + row("TOP 5 nízkých", balls(s.low.top_low.map((x) => x.n), "blue"))
        + row("TOP 5 vysokých", balls(s.low.top_high.map((x) => x.n), "purple")) }),
    card({ title: `${pool.label}: součet tahu`, kicker: "Struktura tahu",
      body: row("Průměrný součet", `${fmtNum(info.sums.sum_mean, 1)} (teorie ${fmtNum(info.sums.sum_mean_expected, 1)}, z = ${fmtNum(info.sums.sum_z, 2)})`)
        + row("Směrodatná odchylka", `${fmtNum(info.sums.sum_sd, 1)} (teorie ${fmtNum(info.sums.sum_sd_expected, 1)})`)
        + distTable(s.sum_classes, "Součet") + note("Pět tříd se stejnou teoretickou pravděpodobností (přesné rozdělení součtu).") }),
    card({ title: `${pool.label}: rozpětí (největší − nejmenší)`, kicker: "Struktura tahu",
      body: row("Průměrné rozpětí", `${fmtNum(s.range_classes.mean, 1)} (teorie ${fmtNum(s.range_classes.mean_expected, 1)})`)
        + distTable(s.range_classes, "Rozpětí") }),
  ];
  const c = s.consecutive;
  const win = c.windows.map((w) => row(`Posledních ${fmtInt(w.window)} tahů`, `${pct(w.share)} · ${pValue(w.q, "q")}`)).join("");
  out.push(card({ title: `${pool.label}: sousední čísla (např. 23, 24)`, kicker: "Struktura tahu",
    body: row("Tahů s aspoň 1 dvojicí", `${pct(c.share_any)} (teorie ${pct(c.share_any_expected)})`)
      + distTable(c, "Dvojic") + win + note("Podíl v oknech je testován proti přesné kombinatorické hodnotě, q po BH korekci.") }));
  if (s.groups) {
    const rows = s.groups.rows.map((g) => `<tr><td>${esc(g.label)}</td><td>${fmtNum(g.per_draw, 3)}</td><td>${fmtNum(g.per_draw_expected, 3)}</td>
      <td>${fmtNum(g.z, 2)}</td></tr>`).join("");
    out.push(card({ title: `${pool.label}: desítky čísel`, kicker: "Struktura tahu",
      body: `<div class="table-wrap"><table><thead><tr><th>Skupina</th><th>Na tah</th><th>Teorie</th><th>z</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${row("Chí² test", `${fmtNum(s.groups.stat, 2)} (df ${s.groups.df}) · ${pValue(s.groups.p)}`)}` }));
  }
  return out;
}

function orderCard(pool, os) {
  if (!os) return "";
  const rows = os.positions.map((p) => `<tr><td>${p.position}.</td><td>${fmtNum(p.mean, 2)}</td><td>${fmtNum(p.mean_expected, 2)}</td>
    <td>${p.top.map((t) => `${ball(t.n, "mini")} <span class="stat-sub">${fmtInt(t.count)}×</span>`).join(" ")}</td><td>${pValue(p.q, "q")}</td></tr>`).join("");
  const deltas = os.deltas.map((d) => fmtNum(d.mean, 2)).join(" · ");
  return card({ wide: true, title: `${pool.label}: pořádkové statistiky a delta systém`, kicker: `významných pozic po korekci: ${os.significant}`,
    body: `<div class="table-wrap"><table><thead><tr><th>Pozice</th><th>Průměr</th><th>Teorie</th><th>Nejčastější čísla</th><th>Test</th></tr></thead>
      <tbody>${rows}</tbody></table></div>${row("Průměrné delty (rozdíly sousedů)", esc(deltas))}
      ${row("Teoretická delta na každé pozici", fmtNum(os.delta_expected, 2))}
      ${note("Seřazený tah: i-té nejmenší číslo má přesné teoretické rozdělení; test chí² po BH korekci napříč pozicemi.")}` });
}

function serialCards(pool, sr) {
  if (!sr) return [];
  const out = [];
  if (sr.lags.length) {
    const rows = sr.lags.map((l) => `<tr><td>${l.lag}</td><td>${fmtNum(l.mean, 3)}</td><td>${fmtNum(l.mean_expected, 3)}</td><td>${pValue(l.q, "q")}</td></tr>`).join("");
    out.push(card({ title: `${pool.label}: opakování čísel z dřívějších tahů`, kicker: "Nezávislost tahů (lag 1–10)",
      body: `<div class="table-wrap"><table><thead><tr><th>Odstup</th><th>Společných čísel</th><th>Teorie</th><th>Test</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${note("Kolik čísel má tah společných s tahem o 1–10 losování dříve, proti hypergeometrickému rozdělení.")}` }));
  }
  const r = sr.runs;
  const runRow = (lbl, x) => (x ? row(lbl, `${fmtInt(x.runs)} sérií (teorie ${fmtNum(x.expected, 1)}) · ${pValue(x.p)}`) : "");
  const mk = sr.sum_trend;
  out.push(card({ title: `${pool.label}: série a trend součtů`, kicker: "Runs test · Mann-Kendall",
    body: runRow("Součet nad/pod mediánem", r.sum_median) + runRow("Sudý/lichý součet", r.sum_parity)
      + (mk ? row("Mann-Kendall trend součtů", `τ = ${fmtNum(mk.tau, 4)} · ${pValue(mk.p)}`) : "")
      + (sr.wavelet ? sr.wavelet.levels.map((l) => row(`Haar škála ${l.scale} tahů`, `energie ${fmtNum(l.energy_ratio, 2)}× šumu · ${pValue(l.q, "q")}`)).join("") : "")
      + note("Shlukují se vysoké/nízké součty víc, než dovolí náhoda? Je v součtech trend nebo perioda? Energie 1× = bílý šum.") }));
  const nt = sr.number_trends;
  if (nt) {
    const list = (arr) => arr.map((x) => `${ball(x.n, "mini")} <span class="stat-sub">τ ${fmtNum(x.tau, 2)}, q ${fmtNum(x.q, 3)}</span>`).join(" ");
    out.push(card({ title: `${pool.label}: trend výskytu jednotlivých čísel`, kicker: `${nt.windows} oken po ${fmtInt(nt.block)} tazích`,
      body: row("Nejvíc rostoucí", list(nt.rising)) + row("Nejvíc klesající", list(nt.falling))
        + nt.sweep.map((s) => row(`${s.windows} oken`, `významných po korekci: ${s.significant} (před korekcí ${s.raw_significant})`)).join("")
        + note("Mann-Kendall na podílu čísla v časových oknech; robustní nález by byl významný ve všech volbách oken.") }));
  }
  const g = sr.gaps;
  if (g) {
    const hz = g.hazard.map((h) => `<tr><td>${h.from}–${h.to}</td><td>${pct(h.hazard)}</td><td>${pValue(h.q, "q")}</td></tr>`).join("");
    out.push(card({ title: `${pool.label}: rozdělení mezer a hazard`, kicker: `${fmtInt(g.count)} mezer`,
      body: row("Průměrná mezera", `${fmtNum(g.mean, 2)} (teorie ${fmtNum(g.mean_expected, 2)})`)
        + row("Shoda s geometrickým rozdělením", `${fmtNum(g.gof.stat, 1)} (df ${g.gof.df}) · ${pValue(g.gof.p)}`)
        + (g.corr ? row("Korelace po sobě jdoucích mezer", `r = ${fmtNum(g.corr.r, 4)} · ${pValue(g.corr.p)}`) : "")
        + `<div class="table-wrap"><table><thead><tr><th>Délka mezery</th><th>Hazard</th><th>Test</th></tr></thead><tbody>${hz}</tbody></table></div>`
        + note(`Hazard = podíl mezer dané délky, které právě skončily. Bez paměti je to vždy ${pct(g.hazard_expected)}.`) }));
  }
  if (sr.structure_serial.length || sr.windows.length) {
    out.push(card({ title: `${pool.label}: návaznost struktury a nedávné okno`, kicker: "Srovnání s historií",
      body: sr.structure_serial.map((x) => row(`${x.label}: tah → další tah`, `${fmtNum(x.stat, 1)} (df ${x.df}) · ${pValue(x.q, "q")}`)).join("")
        + sr.windows.map((w) => row(`Posledních ${fmtInt(w.window)} vs. historie`, `četnosti ${pValue(w.p)} · součet z = ${fmtNum(w.sum_z, 2)}`)).join("")
        + note("Závisí třída součtu/lichých/nízkých na předchozím tahu? Liší se poslední okno od zbytku historie?") }));
  }
  return out;
}

function markovCard(mk) {
  if (!mk) return "";
  const ep = mk.epochs.map((e) => row(`Epocha ${e.epoch} (${fmtInt(e.draws)} tahů)`, `významných ${e.significant} z ${e.tested} (před korekcí ${e.raw_significant})`)).join("");
  return card({ title: "Markovův řetězec 1. řádu: test pro každé číslo", kicker: `${mk.tested} testů · významných po korekci ${mk.significant}`,
    body: row("Významných před korekcí", fmtInt(mk.raw_significant))
      + mk.strongest.map((s) => row(`Po čísle ${String(s.from).padStart(2, "0")}`, `${fmtNum(s.stat, 1)} · ${pValue(s.q, "q")}`)).join("") + ep
      + note("Je rozdělení čísel v tahu po čísle a stále rovnoměrné? Kolem 5 % „významných“ před korekcí je normální.") });
}

function combosCard(title, c) {
  if (!c) return "";
  return card({ title, kicker: `očekáváno ${fmtNum(c.expected, 3)}× · významných: ${fmtInt(c.significant)}`,
    body: c.top.slice(0, 5).map((t) => row(`${fmtInt(t.observed)}×`, `${balls(t.numbers, "purple")} ${pValue(t.q, "q")}`)).join("")
      + note(`Z ${fmtInt(c.tuples)} možných kombinací vždy nějaká padne mnohokrát; rozhoduje q po korekci.`) });
}

function lastDrawCard(ld) {
  if (!ld) return "";
  const s = ld.structure;
  const a = ld.analogues;
  return card({ title: "Poslední tah vs. teorie", kicker: "Struktura posledního tahu",
    body: (s ? row("Součet", `${fmtInt(s.sum)} (${fmtNum(s.sum_percentile, 1)}. percentil)`) + row("Lichých / nízkých", `${s.odd} / ${s.low}`)
      + row("Sousedních dvojic", `${s.adjacent_pairs} (P = ${fmtNum(s.adjacent_p, 3)})`) : "")
      + row(`Dřívější tahy se shodou ≥ ${a.need}`, `${fmtInt(a.observed)} (očekáváno ${fmtNum(a.expected, 1)}) · ${pValue(a.p)}`)
      + note("Jak „obvyklý“ byl poslední tah; percentil 50 = typický součet.") });
}

function calendarCard(cal) {
  if (!cal) return "";
  const names = { weekday: "Den v týdnu", month: "Měsíc", year: "Kalendářní rok", holiday: "Svátek vs. běžný den" };
  const rows = Object.entries(names).filter(([k]) => cal[k]).map(([k, lbl]) => row(lbl, `${fmtNum(cal[k].stat, 1)} (df ${cal[k].df}) · ${pValue(cal[k].p)}`)).join("");
  const years = cal.years.length ? row("Roky s odchylkou po korekci", `${cal.years.filter((y) => y.q < 0.05).length} z ${cal.years.length}`) : "";
  return card({ title: "Kalendář: závisí čísla na dni, měsíci, roce?", kicker: "Kontingenční chí² testy", body: rows + years
    + note("Jeden souhrnný test na každé dělení (korekce na tah bez vracení).") });
}

function slotStructureCard(ss) {
  if (!ss) return "";
  return card({ title: `${slotLabel(ss.slots[0])} vs. ${slotLabel(ss.slots[1])}: struktura tahů`, kicker: `${fmtInt(ss.draws[0])} / ${fmtInt(ss.draws[1])} tahů`,
    body: ss.rows.map((r) => row(r.label, `${fmtNum(r.means[0], 2)} vs. ${fmtNum(r.means[1], 2)} · ${pValue(r.q, "q")}`)).join("")
      + note("Liší se součet, počet lichých nebo nízkých čísel mezi časy tahů?") });
}

function oddsCard(game, odds) {
  const parts = game.pools.filter((p) => odds && odds[p.name]).map((p) => {
    const o = odds[p.name];
    return `<div class="box-sub">${esc(p.label)} – tiket ${o.ticket} čísel</div>`
      + o.rows.map((r) => row(`${r.matches} shod`, `1 : ${fmtInt(Math.round(r.one_in))}`)).join("");
  }).join("");
  return parts ? card({ title: "Pravděpodobnost shody (přesná kombinatorika)", kicker: "Platí pro každý tiket", body: parts }) : "";
}

export function testCards(pro, game) {
  const out = [];
  game.pools.forEach((pool, idx) => {
    const info = pro.pools[pool.name];
    if (!info) return;
    out.push(...structureCards(pool, info), orderCard(pool, info.order_stats), ...serialCards(pool, info.serial));
    if (idx === 0) {
      out.push(markovCard(info.markov), combosCard("Nejčastější čtveřice", info.quads), combosCard("Nejčastější pětice", info.quints),
        lastDrawCard(info.last_draw));
    }
  });
  if (pro.slice === "all") out.push(calendarCard(pro.calendar), slotStructureCard(pro.slot_structure));
  out.push(oddsCard(game, pro.match_odds));
  return out.filter(Boolean).join("");
}
