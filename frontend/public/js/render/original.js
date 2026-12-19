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

/** Jeden řádek „zpětný test: X zásahů na tah vs. náhoda Y“ ({steps, row} z karty; null = nezobrazovat). */
export function radekAuditu(a) {
  if (!a || !a.row) return "";
  const r = a.row;
  return `<p class="card-note audit-line">Zpětný test (${formatujCele(a.steps)} tahů): ${formatujCislo(r.avg, 2)} zásahu/tah,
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
function karta28(x0, k) {
  const ctx = k.rezim;
  const d = x0.daily;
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
        <div class="seven">${["T1", "D1", "D2", "D3", "S1"].map((key) => `<span><b>${key}:</b> ${skupina(s.seven[key], key === "T1" ? "gold" : key.startsWith("D") ? "blue" : "green")}</span>`).join("")}</div>
      </div>
    </div>
    <div class="box-head">3. Průnik ${d.core.length} klíčových kotev pro losování ${escapuj(textDne(ctx))} (${escapuj(ctx.regime)} · ${formatujCele(x0.draws)} tahů)</div>
    <div class="table-wrap"><table><thead><tr><th>Číslo</th><th>Opora v datech &amp; Reportu</th><th>Stav a role</th></tr></thead>
      <tbody>${core}</tbody></table></div>${frozen}${radekAuditu(x0.audit)}`;
  return kartaOriginalu(ctx, { id: 28, tag: "Živý rozbor", wide: true, rule: true,
    title: "Denní analytický rozbor & Sestava skupin (A–F + Skupina 7)", body });
}

/** Seznam čísel z položek {c, …}. */
const cisla = (arr) => arr.map((x) => x.c);

/** Renderery karet #28 a #1–#15 podle klíče karty: (data, kontext) → HTML. */
export const RENDERERY_CAST1 = {
  zivy_rozbor: karta28,
  ziva_vlna: (d, k) => kartaOriginalu(k.rezim, { id: 1, tag: "Analytický model", rule: true, title: "1. Model Živá Vlna & Momentum (500)",
    body: skupinyModelu(d.skupiny, "green", "blue") + radekAuditu(d.audit) }),
  krizovy_prunik: (d, k) => kartaOriginalu(k.rezim, { id: 2, tag: "Analytický model", rule: true, title: "2. Model Maxa Report (Křížový průnik)",
    body: skupinyModelu(d.skupiny, "blue", "purple") + radekAuditu(d.audit) }),
  spojeny_prunik: (d, k) => kartaOriginalu(k.rezim, { id: 3, tag: "Analytický model", rule: true, title: "3. Spojený průnik (Vlna + Report bez zmrzlých)",
    body: skupinyModelu(d.skupiny, "purple", "gold", radek(`Shoda TOP ${d.top_n}:`, d.shoda_top.length ? skupina(d.shoda_top, "green") : zadne("žádná"))) + radekAuditu(d.audit) }),
  finalni_desitka: (d, k) => {
    const fd = d.final_ten;
    const z = d.zalozni;
    return kartaOriginalu(k.rezim, { id: 4, tag: "Výběr pravidlem", rule: true, title: "Finální desítka (Komplexní výběr)",
      body: fd
        ? radek("A (Trojice):", skupina(fd.trojice, "gold")) + radek("B (Dvojice):", skupina(fd.dvojice[0] || [], "gold")) + radek("Sólo výběr:", skupina(fd.solo))
          + radek(`Celá ${fd.cisla.length}:`, skupina(fd.cisla))
        : radek("A (Trojice):", skupina(z.troj, "gold")) + radek("B (Dvojice):", skupina(z.dvoj, "gold")) + radek(`Doplnění TOP ${d.top_n}:`, skupina(z.doplneni)) });
  },
  vybrana_osmicka: (d, k) => kartaOriginalu(k.rezim, { id: 5, tag: "Výběr pravidlem", rule: true, title: "Vybraná osmička (celá historie)",
    body: radek("A (Trojice):", skupina(d.troj, "blue")) + radek("B (Dvojice):", skupina(d.dvoj, "blue"))
      + radek(`${d.sola.length}× Sólo:`, skupina(d.sola)) + radekAuditu(d.audit) }),
  hlasovani: (d, k) => {
    const top = d.top;
    if (!top.length) return "";
    const half = Math.ceil(top.length / 2);
    return kartaOriginalu(k.rezim, { id: 6, tag: "Konsenzus", rule: true, title: `Hlasování TOP čísel (${d.metrik} dílčích metrik)`,
      body: radek(`TOP ${half} (nejvíc hlasů):`, skupina(cisla(top.slice(0, half)), "gold"))
        + radek(`Další ${top.length - half} v pořadí:`, skupina(cisla(top.slice(half))))
        + radek("Lídr hlasování:", `č. ${top[0].c} (${top[0].hlasy}/${d.metrik} hlasů)`) });
  },
  rezimy_vlny: (d, k) => kartaOriginalu(k.rezim, { id: 7, tag: "Režimy vlny", title: "Rozjetá vlna & Zdravý návrat",
    body: radek("Rozjetá vlna:", d.vlna.length ? skupina(d.vlna, "green") : zadne()) + radek("Zdravý návrat:", d.navrat.length ? skupina(d.navrat, "blue") : zadne())
      + radek("Aktivní celkem:", `${d.vlna.length + d.navrat.length} čísel`) }),
  zmrzla_cisla: (d, k) => kartaOriginalu(k.rezim, { id: 8, tag: "Režimy vlny", title: `Zmrzlá čísla (0× za posledních ${d.okno} tahů)`,
    body: radek("Zmrzlá:", d.zmrzla.length ? skupina(d.zmrzla, "red") : zadne())
      + radek("Útlum:", d.utlum.length ? skupina(d.utlum, "muted") : zadne())
      + radek("Nejdelší zmrzlé:", d.nejdelsi ? `č. ${d.nejdelsi.c} (gap ${d.nejdelsi.gap})` : "bez výskytu") }),
  hazard: (d, k) => {
    const haz = d.top;
    return kartaOriginalu(k.rezim, { id: 9, tag: "Hazard", title: "Nejvyšší Hazard % (empirická míra ukončení mezery)",
      body: radek(`TOP ${haz.length} Hazard %:`, skupina(cisla(haz), "purple"))
        + haz.slice(0, 2).map((h, i) => radek(`${i + 1}. nejvyšší:`, `č. ${h.c} (${formatujCislo(h.hazard, 2)} %)`)).join("")
        + `<p class="card-note">Podíl historických mezer stejné délky, které právě skončily. Při férovém losování je skutečná
          šance pro každé číslo stále ${formatujCislo(d.random_hit_pct, 2)} %.</p>` });
  },
  ema_momentum: (d, k) => kartaOriginalu(k.rezim, { id: 10, tag: "Momentum", title: `Nejsilnější EMA ${d.ema_okno} (%) & Momentum`,
    body: radek(`TOP ${d.top.length} EMA ${d.ema_okno}:`, skupina(cisla(d.top), "green")) + radek(`TOP ${d.momentum.length} Momentum:`, skupina(d.momentum, "blue"))
      + (d.top[0] ? radek("Nejsilnější tahoun:", `č. ${d.top[0].c} (EMA ${formatujCislo(d.top[0].ema, 1)} %)`) : "") }),
  vyskyt_v_oknech: (d, k) => kartaOriginalu(k.rezim, { id: 11, tag: "Frekvence", title: `Výskyt v oknech (${[...d.okna.map((o) => o.okno), d.okno_momentum].join(" / ")})`,
    body: d.okna.map((o, i) => radek(`Okno ${o.okno} tahů:`, skupina(o.cisla, ["green", "blue", ""][i]))).join("") }),
  nejdelsi_mezery: (d, k) => kartaOriginalu(k.rezim, { id: 12, tag: "Čekání", title: "Nejdelší aktuální mezery (Gapy & Poměr)",
    body: radek(`${d.top.length} nejdéle čekajících:`, skupina(cisla(d.top), "gold"))
      + d.top.slice(0, 2).map((g, i) => radek(`${i + 1}. nejdelší mezera:`, `č. ${g.c} (${g.gap} tahů · ${formatujCislo(g.gapRatio, 1)}×)`)).join("") }),
  prechody_markov: (d, k) => {
    const mkv = d.top;
    return kartaOriginalu(k.rezim, { id: 13, tag: "Návaznost", title: "Přechody mezi tahy (Markov 1. řádu)",
      body: radek(`TOP ${mkv.length} návazností:`, skupina(cisla(mkv), "blue"))
        + mkv.slice(0, 2).map((m, i) => radek(i === 0 ? "Nejsilnější přechod:" : "Druhý přechod:", `č. ${m.c} (${formatujCele(m.mkvHits)}×)`)).join("") });
  },
  dvojice_souvyskyt: (d, k) => kartaOriginalu(k.rezim, { id: 14, tag: "Kombinace", title: "Nejčastější dvojice (Souvýskyt)",
    body: d.top.map((p, i) => radek(`${i + 1}. pár (${formatujCele(p.pocet)}×):`, skupina(p.cisla, i < 2 ? "purple" : ""))).join("") }),
  cetnosti_retezce: (d, k) => kartaOriginalu(k.rezim, { id: 15, tag: "Statistika", title: "Nejčastější čísla (celý řetězec)",
    body: radek(`TOP ${d.most.length} nejčastějších:`, skupina(cisla(d.most), "green"))
      + radek(`${d.least.length} nejméně tažených:`, skupina(d.least, "muted"))
      + (d.most[0] ? radek("Rekordman řetězce:", `č. ${d.most[0].c} (${formatujCele(d.most[0].cAll)}×)`) : "") }),
};
