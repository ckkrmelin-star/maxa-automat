// Karty původní aplikace #16, #17, #18, #20, #21, #22, #26, #27 a řaditelná matice #19 (renderery podle klíče karty).
import { escapuj, formatujCele, formatujCislo, formatujP, popisekCasuTahu } from "../util.js";
import { kulicky, hodnotaP, radek } from "./common.js";
import { radekAuditu, kartaOriginalu } from "./original.js";

/** Číslo doplněné na dvě číslice. */
const dvojmistne = (n) => String(n).padStart(2, "0");
/** Kuličky skupiny, nebo pomlčka. */
const skupina = (arr, cls = "") => (arr && arr.length ? kulicky(arr, cls) : `<span class="stat-val">—</span>`);
/** Značka „výrazné“ pro q < 0,05. */
const priznak = (q, cls) => (q < 0.05 ? `<span class="${cls}">výrazné</span>` : `<span class="muted">–</span>`);

/** Karta #16: rozbor posledního tahu. */
function karta16(t, kontext) {
  const ctx = kontext.rezim;
  const same = t.rows.some((r) => r.same);
  const sigAll = t.rows.filter((r) => r.all.q < 0.05).length;
  const sigSame = t.rows.filter((r) => r.same && r.same.q < 0.05).length;
  const k = t.rows.length;
  const head = `<th>Číslo</th><th>Pořadí frekvence</th><th>Celkem padlo</th><th>Gap před tahem</th><th>Nejsilnější přechod</th>
    <th>Pozorováno</th><th>Očekáváno</th><th>p</th><th>p (BH)</th><th>Stav</th>${same ? "<th>Přechod (stejný čas)</th><th>Pozorováno</th><th>p (BH)</th><th>Stav</th>" : ""}`;
  const rows = t.rows.map((r) => `<tr><td><strong>${dvojmistne(r.n)}</strong></td><td>${r.rank}/${t.size}</td><td>${formatujCele(r.count)}×</td>
    <td>${r.gap_before ?? "–"}</td><td><strong>${dvojmistne(r.all.to)}</strong></td><td>${formatujCele(r.all.observed)}</td><td>${formatujCislo(r.all.expected, 1)}</td>
    <td>${formatujP(r.all.p)}</td><td>${formatujP(r.all.q)}</td><td>${priznak(r.all.q, "sig-green")}</td>
    ${r.same ? `<td><strong>${dvojmistne(r.same.to)}</strong></td><td>${formatujCele(r.same.observed)}</td><td>${formatujP(r.same.q)}</td><td>${priznak(r.same.q, "sig-blue")}</td>` : ""}</tr>`).join("");
  const body = `<div class="card-meta-line"><span>Rozbor posledního tahu (${escapuj(ctx.lastDate)}): <strong>${escapuj(t.numbers.map(dvojmistne).join(", "))}</strong></span>
      <span>Významné (BH &lt; 0,05): <strong class="sig-green">${sigAll} z ${k}</strong> (přímé)${same ? ` · <strong class="sig-blue">${sigSame} z ${k}</strong> (stejný čas dne)` : ""}</span></div>
    <div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>
    <p class="card-note">p je jednostranný Poissonův test nejsilnějšího následníka; po korekci (BH) je „výrazné“ jen q &lt; 0,05.
      Nejsilnější z ${t.size} možností vychází nad očekáváním vždy.</p>`;
  return kartaOriginalu(ctx, { id: 16, tag: "Hloubkový rozbor", wide: true, title: "Rozbor posledního tahu (Pořadí, Gap & Přechody)", body });
}

/** Karta #17: ortogonální rozpis Kombi Plus. */
function karta17(d, k) {
  const blocks = Object.entries(d.bloky || {}).map(([name, o], i) => `
    <div class="orto-block">
      <div class="box-head">${String.fromCharCode(65 + i)}) ${escapuj(name === "all" ? "Všechny tahy" : `Příští tah: ${popisekCasuTahu(name)}`)}
        <span class="muted">(zdroj: ${escapuj(o.source.map(dvojmistne).join(" · "))})</span></div>
      ${radek("T1 (EMA 150):", skupina(o.t1, "green"))}${radek("T2 (Markov):", skupina(o.t2, "blue"))}
      ${radek("D1 (COLD mezery):", skupina(o.d1, "gold"))}${radek("S1 (COLD):", skupina(o.s1, "purple"))}
    </div>`).join("");
  return kartaOriginalu(k.rezim, { id: 17, tag: "Ortogonální rozpis", rule: true,
    title: "Ortogonální rozpis Kombi Plus (9 unikátních čísel)", body: blocks + radekAuditu(d.audit) });
}

/** Karta #18: bod zlomu a chí² test rovnoměrnosti. */
function karta18(d, k) {
  const u = d.uniformity;
  const point = d.convergence_point;
  return kartaOriginalu(k.rezim, { id: 18, tag: "Testy", title: "Bod zlomu & Chi² test rovnoměrnosti",
    body: radek("Chi² test rovnoměrnosti:", `${formatujCislo(u.stat, 2)} (df ${u.df}) · ${hodnotaP(u.p)}`)
      + radek("Bod zlomu:", point == null ? "—" : `${formatujCele(point)} tahů`)
      + radek("Očekávaný průměr:", `${formatujCislo(u.expected, 1)}× na číslo`)
      + `<p class="card-note">Bod zlomu = nejmenší počet posledních tahů, od kterého pravidlo „vazby“ (trojice + dvojice + sólo)
        dává stejný výběr jako celá historie.</p>` });
}

/** Karta #20: poziční maxima. */
function karta20(d, k) {
  const pk = d.pozicni_top;
  if (!pk.length) return "";
  const first = pk.map((p) => p.top[0]).filter(Boolean);
  const second = pk.map((p) => p.top[1]).filter(Boolean);
  const last = pk[pk.length - 1].top[0];
  return kartaOriginalu(k.rezim, { id: 20, tag: "Pokročilé", title: `Pokročilé: Poziční maxima (1.–${pk.length}. pozice)`,
    body: radek(`1. volba (pozice 1–${pk.length}):`, skupina(first.map((x) => x.cislo), "gold"))
      + radek(`2. volba (pozice 1–${pk.length}):`, skupina(second.map((x) => x.cislo), "blue"))
      + radek(`Pozice 1 / Pozice ${pk.length}:`, `č. ${first[0].cislo} (${formatujCislo(first[0].podil_pct, 1)} %) / č. ${last.cislo} (${formatujCislo(last.podil_pct, 1)} %)`)
      + `<p class="card-note">Seřazený tah, posledních ${formatujCele(d.okno)} tahů${d.serazeno ? " (čísla seřazena podle velikosti)" : ""}.</p>` });
}

/** Karta #21: následné přechody po posledním tahu. */
function karta21(a, k) {
  const links = a.sousedni_prechody.map((v, i) => `<div class="mini-line"><span class="muted">${i + 1}. vazba:</span>
    <span><b>${dvojmistne(v.zdroj)} → ${dvojmistne(v.cil)}</b> <span class="accent">(Z = ${formatujCislo(v.z, 2)}, ${formatujCele(v.pozorovano)}×)</span></span></div>`).join("");
  return kartaOriginalu(k.rezim, { id: 21, tag: "Pokročilé", rule: true, title: "Pokročilé: Následné přechody po posledním tahu",
    body: radek(`TOP ${a.doporucene_prechody.length} následníků (Z-skóre):`, skupina(a.doporucene_prechody.map((x) => x.cislo), "green"))
      + `<div class="box-sub">${a.sousedni_prechody.length} nejsilnějších přechodů po posledním tahu:</div>${links}` });
}

/** Karta #22: Kombi trojice a dvojice. */
function karta22(a, k) {
  const popisekSkupiny = (x) => (x ? `${formatujCislo(x.pomer, 2)}× · ${formatujCele(x.pozorovano)}×` : "—");
  const t = a.kombi_trojice;
  const d = a.kombi_dvojice;
  return kartaOriginalu(k.rezim, { id: 22, tag: "Pokročilé", title: "Pokročilé: Kombi & Kombi Plus trojice / dvojice",
    body: radek(`1. trojice (${popisekSkupiny(t[0])}):`, skupina(t[0]?.cisla, "purple")) + radek(`2. trojice (${popisekSkupiny(t[1])}):`, skupina(t[1]?.cisla, "blue"))
      + radek(`1. dvojice (${popisekSkupiny(d[0])}):`, skupina(d[0]?.cisla, "gold")) + radek(`2. dvojice (${popisekSkupiny(d[1])}):`, skupina(d[1]?.cisla, "green"))
      + `<p class="card-note">Poměr = pozorováno / očekáváno (${formatujCislo(t[0]?.ocekavano, 1)}× u trojice). Nejčastější z tisíců kombinací má poměr nad 1 vždy.</p>` });
}

/** Karta #26: turnaj strategií T1–T5. */
function karta26(m, k) {
  const spoj = (arr) => escapuj(arr.map(dvojmistne).join(" · "));
  const keys = { T3: "cold", T5: "ksink" };
  const rows = m.tournament.map((r) => {
    const au = keys[r.kod] && m.audit[r.kod] ? m.audit[r.kod].row : null;
    return `<tr><td class="accent"><strong>${escapuj(r.kod)}</strong></td>
      <td><div><strong>${escapuj(r.nazev)}</strong></div><div class="stat-sub">${escapuj(r.popis)}</div>
        ${au ? `<div class="stat-sub">zpětně ${formatujCislo(au.avg, 2)} zásahu/tah vs. náhoda ${formatujCislo(au.random_avg, 2)}</div>` : ""}</td>
      <td class="sig-green"><strong>${spoj(r.osmicka)}</strong></td>
      <td><div><b class="amber">T:</b> ${spoj(r.T)}</div><div><b class="accent">D:</b> ${spoj(r.D1)} | <b class="accent">D:</b> ${spoj(r.D2)}</div>
        <div><b class="muted">S:</b> ${spoj(r.S)}</div></td></tr>`;
  }).join("");
  return kartaOriginalu(k.rezim, { id: 26, tag: "Turnaj T1–T5", wide: true, rule: true,
    title: `Turnaj strategií (T1–T5) — výběr ${m.pick} čísel a rozklad Kombi Plus`,
    body: `<div class="table-wrap"><table><thead><tr><th>Kód</th><th>Strategie z turnaje</th><th>Vybraná čísla (${m.pick})</th><th>Rozklad Kombi Plus</th></tr></thead>
      <tbody>${rows}</tbody></table></div>` });
}

/** Karta #27: audit úspěšnosti modelů. */
function karta27(m, k) {
  const au = m.audit;
  const best = au.rows.slice().sort((a, b) => b.avg - a.avg || b.hit1_pct - a.hit1_pct)[0];
  const rows = au.rows.map((r) => `<tr class="${r.key === best.key ? "row-best" : ""}">
      <td><strong>${escapuj(r.label)}</strong>${r.key === best.key ? ` <span class="tag-best">NEJVYŠŠÍ PRŮMĚR</span>` : ""}</td>
      <td><b>${r.last_hits.length} / ${r.size}</b><div class="stat-sub accent">${r.last_hits.length ? escapuj(r.last_hits.map(dvojmistne).join(", ")) : "0 zásahů"}</div></td>
      <td class="sig-green"><b>${formatujCislo(r.hit1_pct, 1)} %</b> <span class="stat-sub">(náhoda ${formatujCislo(r.random_hit1_pct, 1)} %)</span></td>
      <td class="accent"><b>${formatujCislo(r.hit2_pct, 1)} %</b> <span class="stat-sub">(náhoda ${formatujCislo(r.random_hit2_pct, 1)} %)</span></td>
      <td><b>${formatujCislo(r.avg, 2)}</b> / tah (max <b>${r.max}</b>) <span class="stat-sub">náhoda ${formatujCislo(r.random_avg, 2)}</span></td>
      <td>${hodnotaP(r.p)}</td></tr>`).join("");
  const r8 = au.rows.find((r) => r.key === "rep") || au.rows[0];
  return kartaOriginalu(k.rezim, { id: 27, tag: "Zpětný audit", wide: true, rule: true,
    title: `Audit úspěšnosti modelů (Poslední tah & ${formatujCele(au.steps)} tahů)`,
    body: `<p class="card-note">Zpětný audit na <strong>${formatujCele(au.steps)} následných tazích</strong> (každé pravidlo vidí jen předchozích
        ${formatujCele(au.window)} tahů). Náhodné číslo padne s pravděpodobností ${formatujCislo(m.random_hit_pct, 2)} %; u náhodného výběru
        ${r8.size} čísel padne aspoň 1 číslo v ${formatujCislo(r8.random_hit1_pct, 1)} % tahů a 2+ čísla v ${formatujCislo(r8.random_hit2_pct, 1)} % tahů.</p>
      <div class="table-wrap"><table><thead><tr><th>Metrika / Model</th><th>Poslední tah</th><th>Aspoň 1 zásah</th><th>2+ zásahy v tahu</th>
        <th>Průměr (Rekord)</th><th>Rozdíl od náhody</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="best-box"><div><div class="box-sub">Nejvyšší průměr v okně ${formatujCele(au.steps)} tahů (${formatujCislo(best.avg, 2)} zásahu/tah ·
        ${formatujCislo(best.hit1_pct, 1)} % tahů se zásahem, ${hodnotaP(best.p)} vs. náhoda)</div>
        <div><strong>${escapuj(best.label)}</strong> — současný výběr pravidla:</div></div>${skupina(best.current, "green")}</div>` });
}

const MATICE = [
  { popisek: "# Vlna", hodnota: (x) => x.rankVlna }, { popisek: "# Report", hodnota: (x) => x.rankRep }, { popisek: "Číslo", hodnota: (x) => x.c },
  { popisek: "EMA 150 (%)", hodnota: (x) => x.ema }, { popisek: "Okna (20/50/100/500)", hodnota: null }, { popisek: "Akt. Gap", hodnota: (x) => x.gap },
  { popisek: "Avg Gap (poměr)", hodnota: (x) => x.gapRatio }, { popisek: "Hazard %", hodnota: (x) => x.hazard },
  { popisek: "Momentum (500)", hodnota: (x) => x.mom }, { popisek: "Hlasy (z 8)", hodnota: (x) => x.hlasy },
  { popisek: "Režim vlny", hodnota: (x) => x.rezim }, { popisek: "Skóre Vlna", hodnota: (x) => x.skore }, { popisek: "Skóre Report", hodnota: (x) => x.repScore },
];

/** Řádky srovnávací matice. */
function teloMatice(rows) {
  return rows.map((x) => `<tr><td><strong>${x.rankVlna}</strong></td><td><strong>${x.rankRep}</strong></td>
    <td><strong>${dvojmistne(x.c)}</strong>${Math.abs(x.rankVlna - x.rankRep) <= 5 ? `<span class="tag-shoda">SHODA</span>` : ""}</td>
    <td>${formatujCislo(x.ema, 2)}</td><td>${x.c20} / ${x.c50} / ${x.c100} / <strong>${x.c500}</strong></td><td><strong>${x.gap}</strong></td>
    <td>${formatujCislo(x.avgGap, 2)} (${formatujCislo(x.gapRatio, 2)}×)</td><td>${formatujCislo(x.hazard, 2)} %</td>
    <td class="${x.mom > 0 ? "mom-up" : "mom-down"}"><strong>${x.mom >= 0 ? "+" : ""}${formatujCislo(x.mom, 2)} %</strong></td>
    <td><strong>${x.hlasy} / 8</strong></td><td class="rz-${escapuj(x.cls)}">${escapuj(x.rezim)}</td>
    <td><strong>${formatujCislo(x.skore, 2)}</strong></td><td>${formatujCislo(x.repScore, 2)}</td></tr>`).join("");
}

/** Karta #19: kompletní srovnávací matice. */
function karta19(m, k) {
  const size = m.size;
  const rows = m.rows;
  const popisky = { 3: `EMA ${m.ema} (%)`, 4: `Okna (${m.okna.join("/")})`, 8: `Momentum (${m.okna[3]})` };
  const head = MATICE.map((c, i) => {
    const text = escapuj(popisky[i] || c.popisek);
    return c.hodnota ? `<th data-col="${i}"><button type="button">${text}</button></th>` : `<th>${text}</th>`;
  }).join("");
  return kartaOriginalu(k.rezim, { id: 19, tag: `Matice ${size}`, wide: true, title: `Kompletní srovnávací tabulka 1–${size} (Vlna vs. Report)`,
    body: `<p class="card-note">Kliknutím na záhlaví sloupce tabulku seřadíte. SHODA = pořadí podle Vlny a Reportu se liší nejvýše o 5.</p>
      <div class="table-wrap"><table class="matrix-table"><thead><tr>${head}</tr></thead><tbody>${teloMatice(rows)}</tbody></table></div>` });
}

/** Řazení matice (karta 19) kliknutím na záhlaví sloupce; `m` = data karty. */
function navazMatici(root, m) {
  const table = root.querySelector("table.matrix-table");
  if (!table || !m) return;
  let col = 0;
  let asc = true;
  table.querySelectorAll("th[data-col]").forEach((th) => th.addEventListener("click", () => {
    const i = Number(th.dataset.col);
    asc = i === col ? !asc : true;
    col = i;
    const hodnota = MATICE[i].hodnota;
    const rows = m.rows.slice().sort((a, b) => {
      const va = hodnota(a);
      const vb = hodnota(b);
      return (typeof va === "string" ? va.localeCompare(vb, "cs") : va - vb) * (asc ? 1 : -1);
    });
    table.querySelector("tbody").innerHTML = teloMatice(rows);
  }));
}

/** Renderery karet #16–#27 a #19 podle klíče karty. */
export const RENDERERY_CAST2 = {
  rozbor_posledniho_tahu: karta16,
  ortogonalni_rozpis: karta17,
  bod_zlomu: karta18,
  pozicni_maxima: karta20,
  nasledne_prechody: karta21,
  kombi_trojice: karta22,
  turnaj: karta26,
  zpetny_audit: karta27,
  srovnavaci_tabulka: karta19,
};

/** Interaktivní části karet (po vložení HTML do stránky). */
export const NAVAZANI_CAST2 = { srovnavaci_tabulka: navazMatici };
