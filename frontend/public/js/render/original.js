// Karty původní aplikace #28 a #1–#15 (stejné názvy, pořadí i metriky; neutrální formulace).
import { escapuj, formatujCele, formatujCislo } from "../util.js";
import { kulicka, kulicky, karta, radek } from "./common.js";

export const POZNAMKA_PRAVIDLA = "Výběr podle historického pravidla, nezvyšuje šanci na výhru.";
/** Číslo doplněné na dvě číslice. */
const dvojmistne = (n) => String(n).padStart(2, "0");
/** Text místo prázdné skupiny. */
const zadne = (txt = "žádné") => `<span class="stat-val">${escapuj(txt)}</span>`;
/** Kuličky skupiny, nebo pomlčka. */
const skupina = (arr, cls = "") => (arr && arr.length ? kulicky(arr, cls) : zadne("—"));


/** Společný rám karty z originálu: nadpis „Karta #id · tag“, patička s režimem. */
export function kartaOriginalu(ctx, { id, tag, title, body, wide = false, rule = false }) {
  const note = rule ? `<p class="card-note">${escapuj(POZNAMKA_PRAVIDLA)}</p>` : "";
  return karta({
    wide, title, kicker: `Karta #${id} · ${tag}`, body: body + note,
    footer: `<span>Režim: ${escapuj(ctx.regime)}</span><span>Aktivní analýza</span>`,
  });
}

/** Jeden řádek „zpětný test: X zásahů na tah vs. náhoda Y“ pro pravidlo auditované v kartě 27. */
export function radekAuditu(m, key) {
  const r = m.audit && m.audit.rows.find((x) => x.key === key);
  if (!r) return "";
  return `<p class="card-note audit-line">Zpětný test (${formatujCele(m.audit.steps)} tahů): ${formatujCislo(r.avg, 2)} zásahu/tah,
    náhodný výběr ${formatujCislo(r.random_avg, 2)} · aspoň 1 zásah ${formatujCislo(r.hit1_pct, 1)} % vs. ${formatujCislo(r.random_hit1_pct, 1)} %.</p>`;
}

/** Řádky trojic, dvojic a sól jednoho modelu. */
function skupinyModelu(g, c1, c2, extra = "") {
  return radek("A1 (1. trojice):", skupina(g.troj, c1)) + radek("A2 (2. trojice):", skupina(g.troj2, c1))
    + radek("B1 (1. dvojice):", skupina(g.dvoj, c2)) + radek("B2 (2. dvojice):", skupina(g.dvoj2, c2))
    + radek("4× Sólo:", skupina(g.sola)) + extra;
}

/** Den a datum příštího losování pro nadpis rozboru. */
function textDne(ctx) {
  const days = ["v neděli", "v pondělí", "v úterý", "ve středu", "ve čtvrtek", "v pátek", "v sobotu"];
  const now = new Date();
  return `${days[now.getDay()]} ${now.getDate()}. ${now.getMonth() + 1}.${ctx.target ? ` (${ctx.target})` : ""}`;
}

/** Krátký popis role čísla v průniku kotev. */
function textRole(x, idx) {
  if (idx === 0) return `#1 kombinovaného skóre — mezera ${x.gap} tahů.`;
  if (x.rezim === "ROZJETÁ VLNA") return `Rozjetá vlna — ${x.c20}×/20, mezera ${x.gap}.`;
  if (Math.abs(x.gap - x.avgGap) <= 1.2) return `Mezera přesně na historickém průměru (${formatujCislo(x.avgGap, 2)}).`;
  if (x.ema >= 14.5) return `Silný střednědobý trend (EMA ${formatujCislo(x.ema, 2)} %).`;
  return "Opora průniku — shoda více pravidel.";
}

/** Karta #28: denní analytický rozbor a sestava skupin. */
function karta28(ctx, m) {
  const d = m.daily;
  const s = d.groups;
  const core = d.core.map((x, idx) => {
    const opory = [`#${x.rankRep} v křížovém hlasování (${x.hlasy}/8 hlasů)`];
    if (x.dayRank <= 8) opory.push(`#${x.dayRank} v ${d.day_adj} žebříčku (${formatujCele(x.dayCount)}×)`);
    opory.push(`${x.c500}×/500 (z = ${x.z500 >= 0 ? "+" : ""}${formatujCislo(x.z500, 1)}), ${x.c100}×/100, EMA ${formatujCislo(x.ema, 2)} %`);
    opory.push(`gap ${x.gap} (avg ${formatujCislo(x.avgGap, 2)})${x.inTopVlna ? ", v průniku TOP 10 vlny" : ""}`);
    return `<tr><td>${kulicka(x.c, idx === 0 ? "gold" : x.rezim === "ROZJETÁ VLNA" ? "green" : "blue")}</td>
      <td>${escapuj(opory.join(", "))}.</td><td class="rz-${escapuj(x.cls)}">${escapuj(textRole(x, idx))}</td></tr>`;
  }).join("");
  const evalRows = (d.evaluation || []).map((g) => radek(`${g.kod}:`,
    `${skupina(g.nums, g.hits.length ? "green" : "muted")} <span class="stat-sub">${g.hits.length ? `zásah ${g.hits.map(dvojmistne).join(", ")}` : "0 zásahů"}</span>`)).join("");
  const frozen = d.frozen_warning.length
    ? `<p class="card-note warn-msg">V hlasování jsou čísla ${escapuj(d.frozen_warning.map((f) => `${dvojmistne(f.c)} (gap ${f.gap})`).join(", "))}
       s 0 zásahy za posledních 20 tahů — filtr zmrzlých čísel je do skupin nezařazuje.</p>` : "";
  const body = `
    <div class="box-grid">
      <div class="inner-box">
        <div class="box-head">1. Minulý tah (${escapuj(ctx.lastDate)})</div>
        ${radek("Tažená čísla:", skupina(d.last, "green"))}
        ${d.longest_ended ? radek("Ukončená nejdelší mezera:", `${kulicka(d.longest_ended.c, "gold")} <span class="stat-sub">${formatujCele(d.longest_ended.gap)} tahů bez zásahu</span>`) : ""}
        ${radek("Opakování z předchozího tahu:", d.repeats.length ? skupina(d.repeats, "blue") : zadne())}
        ${evalRows ? `<div class="box-sub">Jak dopadly skupiny A–F spočtené před tímto tahem:</div>${evalRows}` : ""}
      </div>
      <div class="inner-box">
        <div class="box-head box-head-green">2. Sestava skupin A–F &amp; Skupina 7</div>
        ${radek("Skupina A (Trojice – hlavní shoda):", skupina(s.A, "gold"))}
        ${radek("Skupina B (Trojice – kotvy vlny):", skupina(s.B, "blue"))}
        ${radek("Skupina C (Dvojice – průnik):", skupina(s.C, "blue"))}
        ${radek("Skupina D (Dvojice – opory):", skupina(s.D, "green"))}
        ${radek("Skupina E (Dvojice – Report):", skupina(s.E, "blue"))}
        ${radek("Skupina F (Sólo):", skupina(s.F, "green"))}
        <div class="box-sub">Skupina 7 (1×T + 3×D + 1×S):</div>
        <div class="seven">${["T1", "D1", "D2", "D3", "S1"].map((k) => `<span><b>${k}:</b> ${skupina(s.seven[k], k === "T1" ? "gold" : k.startsWith("D") ? "blue" : "green")}</span>`).join("")}</div>
      </div>
    </div>
    <div class="box-head">3. Průnik ${d.core.length} klíčových kotev pro losování ${escapuj(textDne(ctx))} (${escapuj(ctx.regime)} · ${formatujCele(m.draws)} tahů)</div>
    <div class="table-wrap"><table><thead><tr><th>Číslo</th><th>Opora v datech &amp; Reportu</th><th>Stav a role</th></tr></thead>
      <tbody>${core}</tbody></table></div>${frozen}${radekAuditu(m, "combo")}`;
  return kartaOriginalu(ctx, { id: 28, tag: "Živý rozbor", wide: true, rule: true,
    title: "Denní analytický rozbor & Sestava skupin (A–F + Skupina 7)", body });
}

/** Seřadí řádky sestupně podle klíče. */
const seradPodle = (rows, key) => rows.slice().sort((a, b) => b[key] - a[key]);

/** Karty #28 a #1–#15. */
export function kartyCast1(ctx, m) {
  const rows = m.rows;
  const byRep = m.byRep.map((c) => rows[c - 1]);
  const out = [karta28(ctx, m)];
  out.push(kartaOriginalu(ctx, { id: 1, tag: "Analytický model", rule: true, title: "1. Model Živá Vlna & Momentum (500)",
    body: skupinyModelu(m.vlna, "green", "blue") + radekAuditu(m, "vlna") }));
  out.push(kartaOriginalu(ctx, { id: 2, tag: "Analytický model", rule: true, title: "2. Model Maxa Report (Křížový průnik)",
    body: skupinyModelu(m.rep, "blue", "purple") + radekAuditu(m, "rep") }));
  out.push(kartaOriginalu(ctx, { id: 3, tag: "Analytický model", rule: true, title: "3. Spojený průnik (Vlna + Report bez zmrzlých)",
    body: skupinyModelu(m.combo, "purple", "gold", radek(`Shoda TOP ${m.pick + 2}:`, m.shodaTop.length ? skupina(m.shodaTop, "green") : zadne("žádná"))) + radekAuditu(m, "combo") }));
  const fd = m.final && m.final.final_ten;
  out.push(kartaOriginalu(ctx, { id: 4, tag: "Výběr pravidlem", rule: true, title: "Finální desítka (Komplexní výběr)",
    body: fd
      ? radek("A (Trojice):", skupina(fd.trojice, "gold")) + radek("B (Dvojice):", skupina(fd.dvojice[0] || [], "gold")) + radek("Sólo výběr:", skupina(fd.solo))
        + radek(`Celá ${fd.cisla.length}:`, skupina(fd.cisla))
      : radek("A (Trojice):", skupina(m.combo.troj, "gold")) + radek("B (Dvojice):", skupina(m.combo.dvoj, "gold")) + radek(`Doplnění TOP ${m.pick + 2}:`, skupina(m.fallbackDesitka.slice(0, 5))) }));
  out.push(kartaOriginalu(ctx, { id: 5, tag: "Výběr pravidlem", rule: true, title: "Vybraná osmička (celá historie)",
    body: radek("A (Trojice):", skupina(m.rep.troj, "blue")) + radek("B (Dvojice):", skupina(m.rep.dvoj, "blue"))
      + radek("3× Sólo:", skupina(m.fallbackOsmicka.slice(0, 3))) + radekAuditu(m, "rep") }));
  const top8 = byRep.slice(0, m.pick);
  const half = Math.ceil(top8.length / 2);
  out.push(kartaOriginalu(ctx, { id: 6, tag: "Konsenzus", rule: true, title: "Hlasování TOP čísel (8 dílčích metrik)",
    body: radek(`TOP ${half} (nejvíc hlasů):`, skupina(top8.slice(0, half).map((x) => x.c), "gold"))
      + radek(`Další ${top8.length - half} v pořadí:`, skupina(top8.slice(half).map((x) => x.c)))
      + radek("Lídr hlasování:", `č. ${top8[0].c} (${top8[0].hlasy}/8 hlasů)`) }));
  const byVlna = m.byVlna.map((c) => rows[c - 1]);
  const wave = byVlna.filter((x) => x.rezim === "ROZJETÁ VLNA").slice(0, 5).map((x) => x.c);
  const ret = byVlna.filter((x) => x.rezim === "ZDRAVÝ NÁVRAT").slice(0, 5).map((x) => x.c);
  out.push(kartaOriginalu(ctx, { id: 7, tag: "Režimy vlny", title: "Rozjetá vlna & Zdravý návrat",
    body: radek("Rozjetá vlna:", wave.length ? skupina(wave, "green") : zadne()) + radek("Zdravý návrat:", ret.length ? skupina(ret, "blue") : zadne())
      + radek("Aktivní celkem:", `${wave.length + ret.length} čísel`) }));
  const frozen = seradPodle(byVlna.filter((x) => x.rezim === "ZMRZLÉ"), "gap");
  const damp = byVlna.filter((x) => x.rezim === "ÚTLUM").slice(0, 5).map((x) => x.c);
  out.push(kartaOriginalu(ctx, { id: 8, tag: "Režimy vlny", title: "Zmrzlá čísla (0× za posledních 20 tahů)",
    body: radek("Zmrzlá:", frozen.length ? skupina(frozen.slice(0, 5).map((x) => x.c), "red") : zadne())
      + radek("Útlum:", damp.length ? skupina(damp, "muted") : zadne())
      + radek("Nejdelší zmrzlé:", frozen[0] ? `č. ${frozen[0].c} (gap ${frozen[0].gap})` : "bez výskytu") }));
  const haz = seradPodle(byVlna, "hazard").slice(0, 5);
  out.push(kartaOriginalu(ctx, { id: 9, tag: "Hazard", title: "Nejvyšší Hazard % (empirická míra ukončení mezery)",
    body: radek("TOP 5 Hazard %:", skupina(haz.map((x) => x.c), "purple"))
      + radek("1. nejvyšší:", `č. ${haz[0].c} (${formatujCislo(haz[0].hazard, 2)} %)`) + radek("2. nejvyšší:", `č. ${haz[1].c} (${formatujCislo(haz[1].hazard, 2)} %)`)
      + `<p class="card-note">Podíl historických mezer stejné délky, které právě skončily. Při férovém losování je skutečná
        šance pro každé číslo stále ${formatujCislo(m.random_hit_pct, 2)} %.</p>` }));
  const ema = seradPodle(byVlna, "ema").slice(0, 5);
  out.push(kartaOriginalu(ctx, { id: 10, tag: "Momentum", title: "Nejsilnější EMA 150 (%) & Momentum",
    body: radek("TOP 5 EMA 150:", skupina(ema.map((x) => x.c), "green")) + radek("TOP 5 Momentum:", skupina(seradPodle(byVlna, "mom").slice(0, 5).map((x) => x.c), "blue"))
      + radek("Nejsilnější tahoun:", `č. ${ema[0].c} (EMA ${formatujCislo(ema[0].ema, 1)} %)`) }));
  out.push(kartaOriginalu(ctx, { id: 11, tag: "Frekvence", title: "Výskyt v oknech (20 / 50 / 100 / 500)",
    body: radek("Okno 20 tahů:", skupina(seradPodle(byVlna, "c20").slice(0, 5).map((x) => x.c), "green"))
      + radek("Okno 50 tahů:", skupina(seradPodle(byVlna, "c50").slice(0, 5).map((x) => x.c), "blue"))
      + radek("Okno 100 tahů:", skupina(seradPodle(byVlna, "c100").slice(0, 5).map((x) => x.c))) }));
  const gaps = seradPodle(byVlna, "gap").slice(0, 5);
  out.push(kartaOriginalu(ctx, { id: 12, tag: "Čekání", title: "Nejdelší aktuální mezery (Gapy & Poměr)",
    body: radek("5 nejdéle čekajících:", skupina(gaps.map((x) => x.c), "gold"))
      + gaps.slice(0, 2).map((g, i) => radek(`${i + 1}. nejdelší mezera:`, `č. ${g.c} (${g.gap} tahů · ${formatujCislo(g.gapRatio, 1)}×)`)).join("") }));
  const mkv = seradPodle(byVlna, "mkvHits").slice(0, 5);
  out.push(kartaOriginalu(ctx, { id: 13, tag: "Návaznost", title: "Přechody mezi tahy (Markov 1. řádu)",
    body: radek("TOP 5 návazností:", skupina(mkv.map((x) => x.c), "blue"))
      + radek("Nejsilnější přechod:", `č. ${mkv[0].c} (${formatujCele(mkv[0].mkvHits)}×)`) + radek("Druhý přechod:", `č. ${mkv[1].c} (${formatujCele(mkv[1].mkvHits)}×)`) }));
  const tp = m.topPairs;
  out.push(kartaOriginalu(ctx, { id: 14, tag: "Kombinace", title: "Nejčastější dvojice (Souvýskyt)",
    body: tp.map((p, i) => radek(`${i + 1}. pár (${formatujCele(p.pocet)}×):`, skupina(p.cisla, i < 2 ? "purple" : ""))).join("") }));
  const all = seradPodle(byVlna, "cAll");
  out.push(kartaOriginalu(ctx, { id: 15, tag: "Statistika", title: "Nejčastější čísla (celý řetězec)",
    body: radek("TOP 5 nejčastějších:", skupina(all.slice(0, 5).map((x) => x.c), "green"))
      + radek("5 nejméně tažených:", skupina(all.slice(-5).reverse().map((x) => x.c), "muted"))
      + radek("Rekordman řetězce:", `č. ${all[0].c} (${formatujCele(all[0].cAll)}×)`) }));
  return out.join("");
}
