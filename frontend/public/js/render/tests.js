// Statistické testy z původního reportu (vypocet.py): struktura tahů, pořádkové statistiky,
// sériová závislost, kalendář. Každá karta ukazuje hodnotu očekávanou při férovém losování a p-hodnotu.
import { escapuj, formatujCele, formatujCislo, popisekCasuTahu } from "../util.js";
import { kulicka, kulicky, karta, hodnotaP, radek } from "./common.js";

/** Poznámka pod kartou. */
const poznamka = (txt) => `<p class="card-note">${escapuj(txt)}</p>`;
/** Podíl jako procenta. */
const procenta = (x) => `${formatujCislo(100 * x, 1)} %`;

/** Pozorovaný vs. očekávaný podíl jako malý SVG pruh (bez inline stylů: jen atributy SVG). */
function pruh(share, expected, max) {
  const w = (v) => Math.max(0, Math.min(100, (100 * v) / (max || 1))).toFixed(1);
  return `<svg class="dist-bar" viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden="true">
    <rect class="dist-obs" x="0" y="1" height="8" width="${w(share)}"></rect>
    <line class="dist-exp" x1="${w(expected)}" x2="${w(expected)}" y1="0" y2="10"></line></svg>`;
}

/** Tabulka pozorovaného a teoretického rozdělení s chí² testem. */
function tabulkaRozdeleni(dist, firstCol) {
  const max = Math.max(...dist.rows.map((r) => Math.max(r.share, r.share_expected)));
  const rows = dist.rows.map((r) => `<tr><td>${escapuj(r.label)}</td><td>${formatujCele(r.observed)}</td><td>${formatujCislo(r.expected, 1)}</td>
    <td>${procenta(r.share)} / ${procenta(r.share_expected)}</td><td>${pruh(r.share, r.share_expected, max)}</td></tr>`).join("");
  return `<div class="table-wrap"><table class="dist-table"><thead><tr><th>${escapuj(firstCol)}</th><th>Tahů</th><th>Očekáváno</th>
    <th>Podíl / teorie</th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
    ${radek("Chí² test shody", `${formatujCislo(dist.stat, 2)} (df ${dist.df}) · ${hodnotaP(dist.p)}`)}`;
}

/** Karty struktury tahu: sudá/lichá, nízká/vysoká, součet, rozpětí, sousední čísla, desítky. */
function kartyStruktury(pool, info) {
  const s = info.structure;
  if (!s) return [];
  const half = s.low.boundary;
  const out = [
    karta({ title: `${pool.label}: sudá a lichá čísla`, kicker: "Struktura tahu",
      body: radek("Průměrně lichých v tahu", `${formatujCislo(s.odd.mean, 2)} (teorie ${formatujCislo(s.odd.mean_expected, 2)})`)
        + tabulkaRozdeleni(s.odd, "Lichých") + poznamka("Teorie = hypergeometrické rozdělení při férovém losování bez vracení.") }),
    karta({ title: `${pool.label}: nízká (1–${half}) a vysoká čísla`, kicker: "Struktura tahu",
      body: radek("Průměrně nízkých v tahu", `${formatujCislo(s.low.mean, 2)} (teorie ${formatujCislo(s.low.mean_expected, 2)})`)
        + tabulkaRozdeleni(s.low, "Nízkých") + radek("TOP 5 nízkých", kulicky(s.low.top_low.map((x) => x.n), "blue"))
        + radek("TOP 5 vysokých", kulicky(s.low.top_high.map((x) => x.n), "purple")) }),
    karta({ title: `${pool.label}: součet tahu`, kicker: "Struktura tahu",
      body: radek("Průměrný součet", `${formatujCislo(info.sums.sum_mean, 1)} (teorie ${formatujCislo(info.sums.sum_mean_expected, 1)}, z = ${formatujCislo(info.sums.sum_z, 2)})`)
        + radek("Směrodatná odchylka", `${formatujCislo(info.sums.sum_sd, 1)} (teorie ${formatujCislo(info.sums.sum_sd_expected, 1)})`)
        + tabulkaRozdeleni(s.sum_classes, "Součet") + poznamka("Pět tříd se stejnou teoretickou pravděpodobností (přesné rozdělení součtu).") }),
    karta({ title: `${pool.label}: rozpětí (největší − nejmenší)`, kicker: "Struktura tahu",
      body: radek("Průměrné rozpětí", `${formatujCislo(s.range_classes.mean, 1)} (teorie ${formatujCislo(s.range_classes.mean_expected, 1)})`)
        + tabulkaRozdeleni(s.range_classes, "Rozpětí") }),
  ];
  const c = s.consecutive;
  const win = c.windows.map((w) => radek(`Posledních ${formatujCele(w.window)} tahů`, `${procenta(w.share)} · ${hodnotaP(w.q, "q")}`)).join("");
  out.push(karta({ title: `${pool.label}: sousední čísla (např. 23, 24)`, kicker: "Struktura tahu",
    body: radek("Tahů s aspoň 1 dvojicí", `${procenta(c.share_any)} (teorie ${procenta(c.share_any_expected)})`)
      + tabulkaRozdeleni(c, "Dvojic") + win + poznamka("Podíl v oknech je testován proti přesné kombinatorické hodnotě, q po BH korekci.") }));
  if (s.groups) {
    const rows = s.groups.rows.map((g) => `<tr><td>${escapuj(g.label)}</td><td>${formatujCislo(g.per_draw, 3)}</td><td>${formatujCislo(g.per_draw_expected, 3)}</td>
      <td>${formatujCislo(g.z, 2)}</td></tr>`).join("");
    out.push(karta({ title: `${pool.label}: desítky čísel`, kicker: "Struktura tahu",
      body: `<div class="table-wrap"><table><thead><tr><th>Skupina</th><th>Na tah</th><th>Teorie</th><th>z</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${radek("Chí² test", `${formatujCislo(s.groups.stat, 2)} (df ${s.groups.df}) · ${hodnotaP(s.groups.p)}`)}` }));
  }
  return out;
}

/** Karta pořádkových statistik a delta systému. */
function kartaPoradovychStatistik(pool, os) {
  if (!os) return "";
  const rows = os.positions.map((p) => `<tr><td>${p.position}.</td><td>${formatujCislo(p.mean, 2)}</td><td>${formatujCislo(p.mean_expected, 2)}</td>
    <td>${p.top.map((t) => `${kulicka(t.n, "mini")} <span class="stat-sub">${formatujCele(t.count)}×</span>`).join(" ")}</td><td>${hodnotaP(p.q, "q")}</td></tr>`).join("");
  const deltas = os.deltas.map((d) => formatujCislo(d.mean, 2)).join(" · ");
  return karta({ wide: true, title: `${pool.label}: pořádkové statistiky a delta systém`, kicker: `významných pozic po korekci: ${os.significant}`,
    body: `<div class="table-wrap"><table><thead><tr><th>Pozice</th><th>Průměr</th><th>Teorie</th><th>Nejčastější čísla</th><th>Test</th></tr></thead>
      <tbody>${rows}</tbody></table></div>${radek("Průměrné delty (rozdíly sousedů)", escapuj(deltas))}
      ${radek("Teoretická delta na každé pozici", formatujCislo(os.delta_expected, 2))}
      ${poznamka("Seřazený tah: i-té nejmenší číslo má přesné teoretické rozdělení; test chí² po BH korekci napříč pozicemi.")}` });
}

/** Karty nezávislosti tahů: opakování, série, trendy, mezery. */
function kartyNezavislosti(pool, sr) {
  if (!sr) return [];
  const out = [];
  if (sr.lags.length) {
    const rows = sr.lags.map((l) => `<tr><td>${l.lag}</td><td>${formatujCislo(l.mean, 3)}</td><td>${formatujCislo(l.mean_expected, 3)}</td><td>${hodnotaP(l.q, "q")}</td></tr>`).join("");
    out.push(karta({ title: `${pool.label}: opakování čísel z dřívějších tahů`, kicker: "Nezávislost tahů (lag 1–10)",
      body: `<div class="table-wrap"><table><thead><tr><th>Odstup</th><th>Společných čísel</th><th>Teorie</th><th>Test</th></tr></thead><tbody>${rows}</tbody></table></div>
        ${poznamka("Kolik čísel má tah společných s tahem o 1–10 losování dříve, proti hypergeometrickému rozdělení.")}` }));
  }
  const r = sr.runs;
  const radekSerii = (lbl, x) => (x ? radek(lbl, `${formatujCele(x.runs)} sérií (teorie ${formatujCislo(x.expected, 1)}) · ${hodnotaP(x.p)}`) : "");
  const mk = sr.sum_trend;
  out.push(karta({ title: `${pool.label}: série a trend součtů`, kicker: "Runs test · Mann-Kendall",
    body: radekSerii("Součet nad/pod mediánem", r.sum_median) + radekSerii("Sudý/lichý součet", r.sum_parity)
      + (mk ? radek("Mann-Kendall trend součtů", `τ = ${formatujCislo(mk.tau, 4)} · ${hodnotaP(mk.p)}`) : "")
      + (sr.wavelet ? sr.wavelet.levels.map((l) => radek(`Haar škála ${l.scale} tahů`, `energie ${formatujCislo(l.energy_ratio, 2)}× šumu · ${hodnotaP(l.q, "q")}`)).join("") : "")
      + poznamka("Shlukují se vysoké/nízké součty víc, než dovolí náhoda? Je v součtech trend nebo perioda? Energie 1× = bílý šum.") }));
  const nt = sr.number_trends;
  if (nt) {
    const seznam = (arr) => arr.map((x) => `${kulicka(x.n, "mini")} <span class="stat-sub">τ ${formatujCislo(x.tau, 2)}, q ${formatujCislo(x.q, 3)}</span>`).join(" ");
    out.push(karta({ title: `${pool.label}: trend výskytu jednotlivých čísel`, kicker: `${nt.windows} oken po ${formatujCele(nt.block)} tazích`,
      body: radek("Nejvíc rostoucí", seznam(nt.rising)) + radek("Nejvíc klesající", seznam(nt.falling))
        + nt.sweep.map((s) => radek(`${s.windows} oken`, `významných po korekci: ${s.significant} (před korekcí ${s.raw_significant})`)).join("")
        + poznamka("Mann-Kendall na podílu čísla v časových oknech; robustní nález by byl významný ve všech volbách oken.") }));
  }
  const g = sr.gaps;
  if (g) {
    const hz = g.hazard.map((h) => `<tr><td>${h.from}–${h.to}</td><td>${procenta(h.hazard)}</td><td>${hodnotaP(h.q, "q")}</td></tr>`).join("");
    out.push(karta({ title: `${pool.label}: rozdělení mezer a hazard`, kicker: `${formatujCele(g.count)} mezer`,
      body: radek("Průměrná mezera", `${formatujCislo(g.mean, 2)} (teorie ${formatujCislo(g.mean_expected, 2)})`)
        + radek("Shoda s geometrickým rozdělením", `${formatujCislo(g.gof.stat, 1)} (df ${g.gof.df}) · ${hodnotaP(g.gof.p)}`)
        + (g.corr ? radek("Korelace po sobě jdoucích mezer", `r = ${formatujCislo(g.corr.r, 4)} · ${hodnotaP(g.corr.p)}`) : "")
        + `<div class="table-wrap"><table><thead><tr><th>Délka mezery</th><th>Hazard</th><th>Test</th></tr></thead><tbody>${hz}</tbody></table></div>`
        + poznamka(`Hazard = podíl mezer dané délky, které právě skončily. Bez paměti je to vždy ${procenta(g.hazard_expected)}.`) }));
  }
  if (sr.structure_serial.length || sr.windows.length) {
    out.push(karta({ title: `${pool.label}: návaznost struktury a nedávné okno`, kicker: "Srovnání s historií",
      body: sr.structure_serial.map((x) => radek(`${x.label}: tah → další tah`, `${formatujCislo(x.stat, 1)} (df ${x.df}) · ${hodnotaP(x.q, "q")}`)).join("")
        + sr.windows.map((w) => radek(`Posledních ${formatujCele(w.window)} vs. historie`, `četnosti ${hodnotaP(w.p)} · součet z = ${formatujCislo(w.sum_z, 2)}`)).join("")
        + poznamka("Závisí třída součtu/lichých/nízkých na předchozím tahu? Liší se poslední okno od zbytku historie?") }));
  }
  return out;
}

/** Karta testu Markovova řetězce 1. řádu. */
function kartaMarkov(mk) {
  if (!mk) return "";
  const ep = mk.epochs.map((e) => radek(`Epocha ${e.epoch} (${formatujCele(e.draws)} tahů)`, `významných ${e.significant} z ${e.tested} (před korekcí ${e.raw_significant})`)).join("");
  return karta({ title: "Markovův řetězec 1. řádu: test pro každé číslo", kicker: `${mk.tested} testů · významných po korekci ${mk.significant}`,
    body: radek("Významných před korekcí", formatujCele(mk.raw_significant))
      + mk.strongest.map((s) => radek(`Po čísle ${String(s.from).padStart(2, "0")}`, `${formatujCislo(s.stat, 1)} · ${hodnotaP(s.q, "q")}`)).join("") + ep
      + poznamka("Je rozdělení čísel v tahu po čísle a stále rovnoměrné? Kolem 5 % „významných“ před korekcí je normální.") });
}

/** Karta nejčastějších čtveřic/pětic. */
function kartaKombinaci(title, c) {
  if (!c) return "";
  return karta({ title, kicker: `očekáváno ${formatujCislo(c.expected, 3)}× · významných: ${formatujCele(c.significant)}`,
    body: c.top.slice(0, 5).map((t) => radek(`${formatujCele(t.observed)}×`, `${kulicky(t.numbers, "purple")} ${hodnotaP(t.q, "q")}`)).join("")
      + poznamka(`Z ${formatujCele(c.tuples)} možných kombinací vždy nějaká padne mnohokrát; rozhoduje q po korekci.`) });
}

/** Karta struktury posledního tahu vs. teorie. */
function kartaPoslednihoTahu(ld) {
  if (!ld) return "";
  const s = ld.structure;
  const a = ld.analogues;
  return karta({ title: "Poslední tah vs. teorie", kicker: "Struktura posledního tahu",
    body: (s ? radek("Součet", `${formatujCele(s.sum)} (${formatujCislo(s.sum_percentile, 1)}. percentil)`) + radek("Lichých / nízkých", `${s.odd} / ${s.low}`)
      + radek("Sousedních dvojic", `${s.adjacent_pairs} (P = ${formatujCislo(s.adjacent_p, 3)})`) : "")
      + radek(`Dřívější tahy se shodou ≥ ${a.need}`, `${formatujCele(a.observed)} (očekáváno ${formatujCislo(a.expected, 1)}) · ${hodnotaP(a.p)}`)
      + poznamka("Jak „obvyklý“ byl poslední tah; percentil 50 = typický součet.") });
}

/** Karta kalendářních testů. */
function kartaKalendare(cal) {
  if (!cal) return "";
  const names = { weekday: "Den v týdnu", month: "Měsíc", year: "Kalendářní rok", holiday: "Svátek vs. běžný den" };
  const rows = Object.entries(names).filter(([k]) => cal[k]).map(([k, lbl]) => radek(lbl, `${formatujCislo(cal[k].stat, 1)} (df ${cal[k].df}) · ${hodnotaP(cal[k].p)}`)).join("");
  const years = cal.years.length ? radek("Roky s odchylkou po korekci", `${cal.years.filter((y) => y.q < 0.05).length} z ${cal.years.length}`) : "";
  return karta({ title: "Kalendář: závisí čísla na dni, měsíci, roce?", kicker: "Kontingenční chí² testy", body: rows + years
    + poznamka("Jeden souhrnný test na každé dělení (korekce na tah bez vracení).") });
}

/** Karta srovnání struktury tahů mezi dvěma časy tahů. */
function kartaStrukturyCasuTahu(ss) {
  if (!ss) return "";
  return karta({ title: `${popisekCasuTahu(ss.slots[0])} vs. ${popisekCasuTahu(ss.slots[1])}: struktura tahů`, kicker: `${formatujCele(ss.draws[0])} / ${formatujCele(ss.draws[1])} tahů`,
    body: ss.rows.map((r) => radek(r.label, `${formatujCislo(r.means[0], 2)} vs. ${formatujCislo(r.means[1], 2)} · ${hodnotaP(r.q, "q")}`)).join("")
      + poznamka("Liší se součet, počet lichých nebo nízkých čísel mezi časy tahů?") });
}

/** Karta pravděpodobností shody pro tiket. */
function kartaPravdepodobnosti(game, odds) {
  const parts = game.pools.filter((p) => odds && odds[p.name]).map((p) => {
    const o = odds[p.name];
    return `<div class="box-sub">${escapuj(p.label)} – tiket ${o.ticket} čísel</div>`
      + o.rows.map((r) => radek(`${r.matches} shod`, `1 : ${formatujCele(Math.round(r.one_in))}`)).join("");
  }).join("");
  return parts ? karta({ title: "Pravděpodobnost shody (přesná kombinatorika)", kicker: "Platí pro každý tiket", body: parts }) : "";
}

/** Všechny karty statistických testů. */
export function kartyTestu(pro, game) {
  const out = [];
  game.pools.forEach((pool, idx) => {
    const info = pro.pools[pool.name];
    if (!info) return;
    out.push(...kartyStruktury(pool, info), kartaPoradovychStatistik(pool, info.order_stats), ...kartyNezavislosti(pool, info.serial));
    if (idx === 0) {
      out.push(kartaMarkov(info.markov), kartaKombinaci("Nejčastější čtveřice", info.quads), kartaKombinaci("Nejčastější pětice", info.quints),
        kartaPoslednihoTahu(info.last_draw));
    }
  });
  if (pro.slice === "all") out.push(kartaKalendare(pro.calendar), kartaStrukturyCasuTahu(pro.slot_structure));
  out.push(kartaPravdepodobnosti(game, pro.match_odds));
  return out.filter(Boolean).join("");
}
