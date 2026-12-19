// Original app cards #16, #17, #18, #20, #21, #22, #26, #27 and the sortable matrix #19.
import { esc, fmtInt, fmtNum, fmtP, slotLabel } from "../util.js";
import { ball, balls, pValue, row } from "./common.js";
import { auditLine, ocard } from "./original.js";

const pad = (n) => String(n).padStart(2, "0");
const grp = (arr, cls = "") => (arr && arr.length ? balls(arr, cls) : `<span class="stat-val">—</span>`);
const flag = (q, cls) => (q < 0.05 ? `<span class="${cls}">výrazné</span>` : `<span class="muted">–</span>`);

function card16(ctx, m) {
  const t = m.last_table;
  const same = t.rows.some((r) => r.same);
  const sigAll = t.rows.filter((r) => r.all.q < 0.05).length;
  const sigSame = t.rows.filter((r) => r.same && r.same.q < 0.05).length;
  const k = t.rows.length;
  const head = `<th>Číslo</th><th>Pořadí frekvence</th><th>Celkem padlo</th><th>Gap před tahem</th><th>Nejsilnější přechod</th>
    <th>Pozorováno</th><th>Očekáváno</th><th>p</th><th>p (BH)</th><th>Stav</th>${same ? "<th>Přechod (stejný čas)</th><th>Pozorováno</th><th>p (BH)</th><th>Stav</th>" : ""}`;
  const rows = t.rows.map((r) => `<tr><td><strong>${pad(r.n)}</strong></td><td>${r.rank}/${t.size}</td><td>${fmtInt(r.count)}×</td>
    <td>${r.gap_before ?? "–"}</td><td><strong>${pad(r.all.to)}</strong></td><td>${fmtInt(r.all.observed)}</td><td>${fmtNum(r.all.expected, 1)}</td>
    <td>${fmtP(r.all.p)}</td><td>${fmtP(r.all.q)}</td><td>${flag(r.all.q, "sig-green")}</td>
    ${r.same ? `<td><strong>${pad(r.same.to)}</strong></td><td>${fmtInt(r.same.observed)}</td><td>${fmtP(r.same.q)}</td><td>${flag(r.same.q, "sig-blue")}</td>` : ""}</tr>`).join("");
  const body = `<div class="card-meta-line"><span>Rozbor posledního tahu (${esc(ctx.lastDate)}): <strong>${esc(t.numbers.map(pad).join(", "))}</strong></span>
      <span>Významné (BH &lt; 0,05): <strong class="sig-green">${sigAll} z ${k}</strong> (přímé)${same ? ` · <strong class="sig-blue">${sigSame} z ${k}</strong> (stejný čas dne)` : ""}</span></div>
    <div class="table-wrap"><table><thead><tr>${head}</tr></thead><tbody>${rows}</tbody></table></div>
    <p class="card-note">p je jednostranný Poissonův test nejsilnějšího následníka; po korekci (BH) je „výrazné“ jen q &lt; 0,05.
      Nejsilnější z ${t.size} možností vychází nad očekáváním vždy.</p>`;
  return ocard(ctx, { id: 16, tag: "Hloubkový rozbor", wide: true, title: "Rozbor posledního tahu (Pořadí, Gap & Přechody)", body });
}

function card17(ctx, pro, m) {
  const blocks = Object.entries(pro.orthogonal || {}).map(([name, o], i) => `
    <div class="orto-block">
      <div class="box-head">${String.fromCharCode(65 + i)}) ${esc(name === "all" ? "Všechny tahy" : `Příští tah: ${slotLabel(name)}`)}
        <span class="muted">(zdroj: ${esc(o.source.map(pad).join(" · "))})</span></div>
      ${row("T1 (EMA 150):", grp(o.t1, "green"))}${row("T2 (Markov):", grp(o.t2, "blue"))}
      ${row("D1 (COLD mezery):", grp(o.d1, "gold"))}${row("S1 (COLD):", grp(o.s1, "purple"))}
    </div>`).join("");
  return ocard(ctx, { id: 17, tag: "Ortogonální rozpis", rule: true,
    title: "Ortogonální rozpis Kombi Plus (9 unikátních čísel)", body: blocks + auditLine(m, "orto9") });
}

function card18(ctx, info, m) {
  const u = info.uniformity;
  const point = m.final ? m.final.convergence_point : null;
  return ocard(ctx, { id: 18, tag: "Testy", title: "Bod zlomu & Chi² test rovnoměrnosti",
    body: row("Chi² test rovnoměrnosti:", `${fmtNum(u.stat, 2)} (df ${u.df}) · ${pValue(u.p)}`)
      + row("Bod zlomu:", point == null ? "—" : `${fmtInt(point)} tahů`)
      + row("Očekávaný průměr:", `${fmtNum(u.expected, 1)}× na číslo`)
      + `<p class="card-note">Bod zlomu = nejmenší počet posledních tahů, od kterého pravidlo „vazby“ (trojice + dvojice + sólo)
        dává stejný výběr jako celá historie.</p>` });
}

function card20(ctx, m, game) {
  const pk = m.advanced.pozicni_top;
  const first = pk.map((p) => p.top[0]).filter(Boolean);
  const second = pk.map((p) => p.top[1]).filter(Boolean);
  const last = pk[pk.length - 1].top[0];
  return ocard(ctx, { id: 20, tag: "Pokročilé", title: `Pokročilé: Poziční maxima (1.–${pk.length}. pozice)`,
    body: row(`1. volba (pozice 1–${pk.length}):`, grp(first.map((x) => x.cislo), "gold"))
      + row(`2. volba (pozice 1–${pk.length}):`, grp(second.map((x) => x.cislo), "blue"))
      + row(`Pozice 1 / Pozice ${pk.length}:`, `č. ${first[0].cislo} (${fmtNum(first[0].podil_pct, 1)} %) / č. ${last.cislo} (${fmtNum(last.podil_pct, 1)} %)`)
      + `<p class="card-note">Seřazený tah, posledních ${fmtInt(m.advanced.okno)} tahů${game.pools[0].ordered ? " (čísla seřazena podle velikosti)" : ""}.</p>` });
}

function card21(ctx, m) {
  const a = m.advanced;
  const links = a.sousedni_prechody.map((v, i) => `<div class="mini-line"><span class="muted">${i + 1}. vazba:</span>
    <span><b>${pad(v.zdroj)} → ${pad(v.cil)}</b> <span class="accent">(Z = ${fmtNum(v.z, 2)}, ${fmtInt(v.pozorovano)}×)</span></span></div>`).join("");
  return ocard(ctx, { id: 21, tag: "Pokročilé", rule: true, title: "Pokročilé: Následné přechody po posledním tahu",
    body: row("TOP 8 následníků (Z-skóre):", grp(a.doporucene_prechody.map((x) => x.cislo), "green"))
      + `<div class="box-sub">${a.sousedni_prechody.length} nejsilnějších přechodů po posledním tahu:</div>${links}` });
}

function card22(ctx, m) {
  const a = m.advanced;
  const lab = (x) => (x ? `${fmtNum(x.pomer, 2)}× · ${fmtInt(x.pozorovano)}×` : "—");
  const t = a.kombi_trojice;
  const d = a.kombi_dvojice;
  return ocard(ctx, { id: 22, tag: "Pokročilé", title: "Pokročilé: Kombi & Kombi Plus trojice / dvojice",
    body: row(`1. trojice (${lab(t[0])}):`, grp(t[0]?.cisla, "purple")) + row(`2. trojice (${lab(t[1])}):`, grp(t[1]?.cisla, "blue"))
      + row(`1. dvojice (${lab(d[0])}):`, grp(d[0]?.cisla, "gold")) + row(`2. dvojice (${lab(d[1])}):`, grp(d[1]?.cisla, "green"))
      + `<p class="card-note">Poměr = pozorováno / očekáváno (${fmtNum(t[0]?.ocekavano, 1)}× u trojice). Nejčastější z tisíců kombinací má poměr nad 1 vždy.</p>` });
}

function card26(ctx, m) {
  const f = (arr) => esc(arr.map(pad).join(" · "));
  const keys = { T3: "cold", T5: "ksink" };
  const rows = m.tournament.map((r) => {
    const au = keys[r.kod] && m.audit ? m.audit.rows.find((x) => x.key === keys[r.kod]) : null;
    return `<tr><td class="accent"><strong>${esc(r.kod)}</strong></td>
      <td><div><strong>${esc(r.nazev)}</strong></div><div class="stat-sub">${esc(r.popis)}</div>
        ${au ? `<div class="stat-sub">zpětně ${fmtNum(au.avg, 2)} zásahu/tah vs. náhoda ${fmtNum(au.random_avg, 2)}</div>` : ""}</td>
      <td class="sig-green"><strong>${f(r.osmicka)}</strong></td>
      <td><div><b class="amber">T:</b> ${f(r.T)}</div><div><b class="accent">D:</b> ${f(r.D1)} | <b class="accent">D:</b> ${f(r.D2)}</div>
        <div><b class="muted">S:</b> ${f(r.S)}</div></td></tr>`;
  }).join("");
  return ocard(ctx, { id: 26, tag: "Turnaj T1–T5", wide: true, rule: true,
    title: `Turnaj strategií (T1–T5) — výběr ${m.pick} čísel a rozklad Kombi Plus`,
    body: `<div class="table-wrap"><table><thead><tr><th>Kód</th><th>Strategie z turnaje</th><th>Vybraná čísla (${m.pick})</th><th>Rozklad Kombi Plus</th></tr></thead>
      <tbody>${rows}</tbody></table></div>` });
}

function card27(ctx, m) {
  const au = m.audit;
  if (!au) return "";
  const best = au.rows.slice().sort((a, b) => b.avg - a.avg || b.hit1_pct - a.hit1_pct)[0];
  const rows = au.rows.map((r) => `<tr class="${r.key === best.key ? "row-best" : ""}">
      <td><strong>${esc(r.label)}</strong>${r.key === best.key ? ` <span class="tag-best">NEJVYŠŠÍ PRŮMĚR</span>` : ""}</td>
      <td><b>${r.last_hits.length} / ${r.size}</b><div class="stat-sub accent">${r.last_hits.length ? esc(r.last_hits.map(pad).join(", ")) : "0 zásahů"}</div></td>
      <td class="sig-green"><b>${fmtNum(r.hit1_pct, 1)} %</b> <span class="stat-sub">(náhoda ${fmtNum(r.random_hit1_pct, 1)} %)</span></td>
      <td class="accent"><b>${fmtNum(r.hit2_pct, 1)} %</b> <span class="stat-sub">(náhoda ${fmtNum(r.random_hit2_pct, 1)} %)</span></td>
      <td><b>${fmtNum(r.avg, 2)}</b> / tah (max <b>${r.max}</b>) <span class="stat-sub">náhoda ${fmtNum(r.random_avg, 2)}</span></td>
      <td>${pValue(r.p)}</td></tr>`).join("");
  const r8 = au.rows.find((r) => r.key === "rep") || au.rows[0];
  return ocard(ctx, { id: 27, tag: "Zpětný audit", wide: true, rule: true,
    title: `Audit úspěšnosti modelů (Poslední tah & ${fmtInt(au.steps)} tahů)`,
    body: `<p class="card-note">Zpětný audit na <strong>${fmtInt(au.steps)} následných tazích</strong> (každé pravidlo vidí jen předchozích
        ${fmtInt(au.window)} tahů). Náhodné číslo padne s pravděpodobností ${fmtNum(m.random_hit_pct, 2)} %; u náhodného výběru
        ${r8.size} čísel padne aspoň 1 číslo v ${fmtNum(r8.random_hit1_pct, 1)} % tahů a 2+ čísla v ${fmtNum(r8.random_hit2_pct, 1)} % tahů.</p>
      <div class="table-wrap"><table><thead><tr><th>Metrika / Model</th><th>Poslední tah</th><th>Aspoň 1 zásah</th><th>2+ zásahy v tahu</th>
        <th>Průměr (Rekord)</th><th>Rozdíl od náhody</th></tr></thead><tbody>${rows}</tbody></table></div>
      <div class="best-box"><div><div class="box-sub">Nejvyšší průměr v okně ${fmtInt(au.steps)} tahů (${fmtNum(best.avg, 2)} zásahu/tah ·
        ${fmtNum(best.hit1_pct, 1)} % tahů se zásahem, ${pValue(best.p)} vs. náhoda)</div>
        <div><strong>${esc(best.label)}</strong> — současný výběr pravidla:</div></div>${grp(best.current, "green")}</div>` });
}

const MATRIX = [
  { label: "# Vlna", get: (x) => x.rankVlna }, { label: "# Report", get: (x) => x.rankRep }, { label: "Číslo", get: (x) => x.c },
  { label: "EMA 150 (%)", get: (x) => x.ema }, { label: "Okna (20/50/100/500)", get: null }, { label: "Akt. Gap", get: (x) => x.gap },
  { label: "Avg Gap (poměr)", get: (x) => x.gapRatio }, { label: "Hazard %", get: (x) => x.hazard },
  { label: "Momentum (500)", get: (x) => x.mom }, { label: "Hlasy (z 8)", get: (x) => x.hlasy },
  { label: "Režim vlny", get: (x) => x.rezim }, { label: "Skóre Vlna", get: (x) => x.skore }, { label: "Skóre Report", get: (x) => x.repScore },
];

function matrixBody(rows) {
  return rows.map((x) => `<tr><td><strong>${x.rankVlna}</strong></td><td><strong>${x.rankRep}</strong></td>
    <td><strong>${pad(x.c)}</strong>${Math.abs(x.rankVlna - x.rankRep) <= 5 ? `<span class="tag-shoda">SHODA</span>` : ""}</td>
    <td>${fmtNum(x.ema, 2)}</td><td>${x.c20} / ${x.c50} / ${x.c100} / <strong>${x.c500}</strong></td><td><strong>${x.gap}</strong></td>
    <td>${fmtNum(x.avgGap, 2)} (${fmtNum(x.gapRatio, 2)}×)</td><td>${fmtNum(x.hazard, 2)} %</td>
    <td class="${x.mom > 0 ? "mom-up" : "mom-down"}"><strong>${x.mom >= 0 ? "+" : ""}${fmtNum(x.mom, 2)} %</strong></td>
    <td><strong>${x.hlasy} / 8</strong></td><td class="rz-${esc(x.cls)}">${esc(x.rezim)}</td>
    <td><strong>${fmtNum(x.skore, 2)}</strong></td><td>${fmtNum(x.repScore, 2)}</td></tr>`).join("");
}

function card19(ctx, m, size) {
  const rows = m.byVlna.map((c) => m.rows[c - 1]);
  const head = MATRIX.map((c, i) => (c.get ? `<th data-col="${i}"><button type="button">${esc(c.label)}</button></th>` : `<th>${esc(c.label)}</th>`)).join("");
  return ocard(ctx, { id: 19, tag: `Matice ${size}`, wide: true, title: `Kompletní srovnávací tabulka 1–${size} (Vlna vs. Report)`,
    body: `<p class="card-note">Kliknutím na záhlaví sloupce tabulku seřadíte. SHODA = pořadí podle Vlny a Reportu se liší nejvýše o 5.</p>
      <div class="table-wrap"><table class="matrix-table"><thead><tr>${head}</tr></thead><tbody>${matrixBody(rows)}</tbody></table></div>` });
}

/** Click-to-sort for the matrix (card 19). */
export function bindMatrix(root, m) {
  const table = root.querySelector("table.matrix-table");
  if (!table || !m) return;
  let col = 0;
  let asc = true;
  table.querySelectorAll("th[data-col]").forEach((th) => th.addEventListener("click", () => {
    const i = Number(th.dataset.col);
    asc = i === col ? !asc : true;
    col = i;
    const get = MATRIX[i].get;
    const rows = m.rows.slice().sort((a, b) => {
      const va = get(a);
      const vb = get(b);
      return (typeof va === "string" ? va.localeCompare(vb, "cs") : va - vb) * (asc ? 1 : -1);
    });
    table.querySelector("tbody").innerHTML = matrixBody(rows);
  }));
}

export function cardsPart2(ctx, pro, m, info, game) {
  return [card16(ctx, m), card17(ctx, pro, m), card18(ctx, info, m), card20(ctx, m, game), card21(ctx, m), card22(ctx, m),
    card26(ctx, m), card27(ctx, m), card19(ctx, m, game.pools[0].size)].join("");
}
