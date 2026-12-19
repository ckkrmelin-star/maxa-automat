// Original app cards #28 and #1–#15 (same titles, order and metrics; neutral wording).
import { esc, fmtInt, fmtNum } from "../util.js";
import { ball, balls, card, row } from "./common.js";

export const RULE_NOTE = "Výběr podle historického pravidla, nezvyšuje šanci na výhru.";
const pad = (n) => String(n).padStart(2, "0");
const none = (txt = "žádné") => `<span class="stat-val">${esc(txt)}</span>`;
const grp = (arr, cls = "") => (arr && arr.length ? balls(arr, cls) : none("—"));


/** Shared card frame of the original: kicker "Karta #id · tag", footer with the regime. */
export function ocard(ctx, { id, tag, title, body, wide = false, rule = false }) {
  const note = rule ? `<p class="card-note">${esc(RULE_NOTE)}</p>` : "";
  return card({
    wide, title, kicker: `Karta #${id} · ${tag}`, body: body + note,
    footer: `<span>Režim: ${esc(ctx.regime)}</span><span>Aktivní analýza</span>`,
  });
}

/** One line "walk-forward: X hits per draw vs random Y" for a rule audited in card 27. */
export function auditLine(m, key) {
  const r = m.audit && m.audit.rows.find((x) => x.key === key);
  if (!r) return "";
  return `<p class="card-note audit-line">Zpětný test (${fmtInt(m.audit.steps)} tahů): ${fmtNum(r.avg, 2)} zásahu/tah,
    náhodný výběr ${fmtNum(r.random_avg, 2)} · aspoň 1 zásah ${fmtNum(r.hit1_pct, 1)} % vs. ${fmtNum(r.random_hit1_pct, 1)} %.</p>`;
}

function modelGroups(g, c1, c2, extra = "") {
  return row("A1 (1. trojice):", grp(g.troj, c1)) + row("A2 (2. trojice):", grp(g.troj2, c1))
    + row("B1 (1. dvojice):", grp(g.dvoj, c2)) + row("B2 (2. dvojice):", grp(g.dvoj2, c2))
    + row("4× Sólo:", grp(g.sola)) + extra;
}

function dayText(ctx) {
  const days = ["v neděli", "v pondělí", "v úterý", "ve středu", "ve čtvrtek", "v pátek", "v sobotu"];
  const now = new Date();
  return `${days[now.getDay()]} ${now.getDate()}. ${now.getMonth() + 1}.${ctx.target ? ` (${ctx.target})` : ""}`;
}

function roleText(x, idx) {
  if (idx === 0) return `#1 kombinovaného skóre — mezera ${x.gap} tahů.`;
  if (x.rezim === "ROZJETÁ VLNA") return `Rozjetá vlna — ${x.c20}×/20, mezera ${x.gap}.`;
  if (Math.abs(x.gap - x.avgGap) <= 1.2) return `Mezera přesně na historickém průměru (${fmtNum(x.avgGap, 2)}).`;
  if (x.ema >= 14.5) return `Silný střednědobý trend (EMA ${fmtNum(x.ema, 2)} %).`;
  return "Opora průniku — shoda více pravidel.";
}

function card28(ctx, m) {
  const d = m.daily;
  const s = d.groups;
  const core = d.core.map((x, idx) => {
    const opory = [`#${x.rankRep} v křížovém hlasování (${x.hlasy}/8 hlasů)`];
    if (x.dayRank <= 8) opory.push(`#${x.dayRank} v ${d.day_adj} žebříčku (${fmtInt(x.dayCount)}×)`);
    opory.push(`${x.c500}×/500 (z = ${x.z500 >= 0 ? "+" : ""}${fmtNum(x.z500, 1)}), ${x.c100}×/100, EMA ${fmtNum(x.ema, 2)} %`);
    opory.push(`gap ${x.gap} (avg ${fmtNum(x.avgGap, 2)})${x.inTopVlna ? ", v průniku TOP 10 vlny" : ""}`);
    return `<tr><td>${ball(x.c, idx === 0 ? "gold" : x.rezim === "ROZJETÁ VLNA" ? "green" : "blue")}</td>
      <td>${esc(opory.join(", "))}.</td><td class="rz-${esc(x.cls)}">${esc(roleText(x, idx))}</td></tr>`;
  }).join("");
  const evalRows = (d.evaluation || []).map((g) => row(`${g.kod}:`,
    `${grp(g.nums, g.hits.length ? "green" : "muted")} <span class="stat-sub">${g.hits.length ? `zásah ${g.hits.map(pad).join(", ")}` : "0 zásahů"}</span>`)).join("");
  const frozen = d.frozen_warning.length
    ? `<p class="card-note warn-msg">V hlasování jsou čísla ${esc(d.frozen_warning.map((f) => `${pad(f.c)} (gap ${f.gap})`).join(", "))}
       s 0 zásahy za posledních 20 tahů — filtr zmrzlých čísel je do skupin nezařazuje.</p>` : "";
  const body = `
    <div class="box-grid">
      <div class="inner-box">
        <div class="box-head">1. Minulý tah (${esc(ctx.lastDate)})</div>
        ${row("Tažená čísla:", grp(d.last, "green"))}
        ${d.longest_ended ? row("Ukončená nejdelší mezera:", `${ball(d.longest_ended.c, "gold")} <span class="stat-sub">${fmtInt(d.longest_ended.gap)} tahů bez zásahu</span>`) : ""}
        ${row("Opakování z předchozího tahu:", d.repeats.length ? grp(d.repeats, "blue") : none())}
        ${evalRows ? `<div class="box-sub">Jak dopadly skupiny A–F spočtené před tímto tahem:</div>${evalRows}` : ""}
      </div>
      <div class="inner-box">
        <div class="box-head box-head-green">2. Sestava skupin A–F &amp; Skupina 7</div>
        ${row("Skupina A (Trojice – hlavní shoda):", grp(s.A, "gold"))}
        ${row("Skupina B (Trojice – kotvy vlny):", grp(s.B, "blue"))}
        ${row("Skupina C (Dvojice – průnik):", grp(s.C, "blue"))}
        ${row("Skupina D (Dvojice – opory):", grp(s.D, "green"))}
        ${row("Skupina E (Dvojice – Report):", grp(s.E, "blue"))}
        ${row("Skupina F (Sólo):", grp(s.F, "green"))}
        <div class="box-sub">Skupina 7 (1×T + 3×D + 1×S):</div>
        <div class="seven">${["T1", "D1", "D2", "D3", "S1"].map((k) => `<span><b>${k}:</b> ${grp(s.seven[k], k === "T1" ? "gold" : k.startsWith("D") ? "blue" : "green")}</span>`).join("")}</div>
      </div>
    </div>
    <div class="box-head">3. Průnik ${d.core.length} klíčových kotev pro losování ${esc(dayText(ctx))} (${esc(ctx.regime)} · ${fmtInt(m.draws)} tahů)</div>
    <div class="table-wrap"><table><thead><tr><th>Číslo</th><th>Opora v datech &amp; Reportu</th><th>Stav a role</th></tr></thead>
      <tbody>${core}</tbody></table></div>${frozen}${auditLine(m, "combo")}`;
  return ocard(ctx, { id: 28, tag: "Živý rozbor", wide: true, rule: true,
    title: "Denní analytický rozbor & Sestava skupin (A–F + Skupina 7)", body });
}

const sortBy = (rows, key) => rows.slice().sort((a, b) => b[key] - a[key]);

export function cardsPart1(ctx, m) {
  const rows = m.rows;
  const byRep = m.byRep.map((c) => rows[c - 1]);
  const out = [card28(ctx, m)];
  out.push(ocard(ctx, { id: 1, tag: "Analytický model", rule: true, title: "1. Model Živá Vlna & Momentum (500)",
    body: modelGroups(m.vlna, "green", "blue") + auditLine(m, "vlna") }));
  out.push(ocard(ctx, { id: 2, tag: "Analytický model", rule: true, title: "2. Model Maxa Report (Křížový průnik)",
    body: modelGroups(m.rep, "blue", "purple") + auditLine(m, "rep") }));
  out.push(ocard(ctx, { id: 3, tag: "Analytický model", rule: true, title: "3. Spojený průnik (Vlna + Report bez zmrzlých)",
    body: modelGroups(m.combo, "purple", "gold", row(`Shoda TOP ${m.pick + 2}:`, m.shodaTop.length ? grp(m.shodaTop, "green") : none("žádná"))) + auditLine(m, "combo") }));
  const fd = m.final && m.final.final_ten;
  out.push(ocard(ctx, { id: 4, tag: "Výběr pravidlem", rule: true, title: "Finální desítka (Komplexní výběr)",
    body: fd
      ? row("A (Trojice):", grp(fd.trojice, "gold")) + row("B (Dvojice):", grp(fd.dvojice[0] || [], "gold")) + row("Sólo výběr:", grp(fd.solo))
        + row(`Celá ${fd.cisla.length}:`, grp(fd.cisla))
      : row("A (Trojice):", grp(m.combo.troj, "gold")) + row("B (Dvojice):", grp(m.combo.dvoj, "gold")) + row(`Doplnění TOP ${m.pick + 2}:`, grp(m.fallbackDesitka.slice(0, 5))) }));
  out.push(ocard(ctx, { id: 5, tag: "Výběr pravidlem", rule: true, title: "Vybraná osmička (celá historie)",
    body: row("A (Trojice):", grp(m.rep.troj, "blue")) + row("B (Dvojice):", grp(m.rep.dvoj, "blue"))
      + row("3× Sólo:", grp(m.fallbackOsmicka.slice(0, 3))) + auditLine(m, "rep") }));
  const top8 = byRep.slice(0, m.pick);
  const half = Math.ceil(top8.length / 2);
  out.push(ocard(ctx, { id: 6, tag: "Konsenzus", rule: true, title: "Hlasování TOP čísel (8 dílčích metrik)",
    body: row(`TOP ${half} (nejvíc hlasů):`, grp(top8.slice(0, half).map((x) => x.c), "gold"))
      + row(`Další ${top8.length - half} v pořadí:`, grp(top8.slice(half).map((x) => x.c)))
      + row("Lídr hlasování:", `č. ${top8[0].c} (${top8[0].hlasy}/8 hlasů)`) }));
  const byVlna = m.byVlna.map((c) => rows[c - 1]);
  const wave = byVlna.filter((x) => x.rezim === "ROZJETÁ VLNA").slice(0, 5).map((x) => x.c);
  const ret = byVlna.filter((x) => x.rezim === "ZDRAVÝ NÁVRAT").slice(0, 5).map((x) => x.c);
  out.push(ocard(ctx, { id: 7, tag: "Režimy vlny", title: "Rozjetá vlna & Zdravý návrat",
    body: row("Rozjetá vlna:", wave.length ? grp(wave, "green") : none()) + row("Zdravý návrat:", ret.length ? grp(ret, "blue") : none())
      + row("Aktivní celkem:", `${wave.length + ret.length} čísel`) }));
  const frozen = sortBy(byVlna.filter((x) => x.rezim === "ZMRZLÉ"), "gap");
  const damp = byVlna.filter((x) => x.rezim === "ÚTLUM").slice(0, 5).map((x) => x.c);
  out.push(ocard(ctx, { id: 8, tag: "Režimy vlny", title: "Zmrzlá čísla (0× za posledních 20 tahů)",
    body: row("Zmrzlá:", frozen.length ? grp(frozen.slice(0, 5).map((x) => x.c), "red") : none())
      + row("Útlum:", damp.length ? grp(damp, "muted") : none())
      + row("Nejdelší zmrzlé:", frozen[0] ? `č. ${frozen[0].c} (gap ${frozen[0].gap})` : "bez výskytu") }));
  const haz = sortBy(byVlna, "hazard").slice(0, 5);
  out.push(ocard(ctx, { id: 9, tag: "Hazard", title: "Nejvyšší Hazard % (empirická míra ukončení mezery)",
    body: row("TOP 5 Hazard %:", grp(haz.map((x) => x.c), "purple"))
      + row("1. nejvyšší:", `č. ${haz[0].c} (${fmtNum(haz[0].hazard, 2)} %)`) + row("2. nejvyšší:", `č. ${haz[1].c} (${fmtNum(haz[1].hazard, 2)} %)`)
      + `<p class="card-note">Podíl historických mezer stejné délky, které právě skončily. Při férovém losování je skutečná
        šance pro každé číslo stále ${fmtNum(m.random_hit_pct, 2)} %.</p>` }));
  const ema = sortBy(byVlna, "ema").slice(0, 5);
  out.push(ocard(ctx, { id: 10, tag: "Momentum", title: "Nejsilnější EMA 150 (%) & Momentum",
    body: row("TOP 5 EMA 150:", grp(ema.map((x) => x.c), "green")) + row("TOP 5 Momentum:", grp(sortBy(byVlna, "mom").slice(0, 5).map((x) => x.c), "blue"))
      + row("Nejsilnější tahoun:", `č. ${ema[0].c} (EMA ${fmtNum(ema[0].ema, 1)} %)`) }));
  out.push(ocard(ctx, { id: 11, tag: "Frekvence", title: "Výskyt v oknech (20 / 50 / 100 / 500)",
    body: row("Okno 20 tahů:", grp(sortBy(byVlna, "c20").slice(0, 5).map((x) => x.c), "green"))
      + row("Okno 50 tahů:", grp(sortBy(byVlna, "c50").slice(0, 5).map((x) => x.c), "blue"))
      + row("Okno 100 tahů:", grp(sortBy(byVlna, "c100").slice(0, 5).map((x) => x.c))) }));
  const gaps = sortBy(byVlna, "gap").slice(0, 5);
  out.push(ocard(ctx, { id: 12, tag: "Čekání", title: "Nejdelší aktuální mezery (Gapy & Poměr)",
    body: row("5 nejdéle čekajících:", grp(gaps.map((x) => x.c), "gold"))
      + gaps.slice(0, 2).map((g, i) => row(`${i + 1}. nejdelší mezera:`, `č. ${g.c} (${g.gap} tahů · ${fmtNum(g.gapRatio, 1)}×)`)).join("") }));
  const mkv = sortBy(byVlna, "mkvHits").slice(0, 5);
  out.push(ocard(ctx, { id: 13, tag: "Návaznost", title: "Přechody mezi tahy (Markov 1. řádu)",
    body: row("TOP 5 návazností:", grp(mkv.map((x) => x.c), "blue"))
      + row("Nejsilnější přechod:", `č. ${mkv[0].c} (${fmtInt(mkv[0].mkvHits)}×)`) + row("Druhý přechod:", `č. ${mkv[1].c} (${fmtInt(mkv[1].mkvHits)}×)`) }));
  const tp = m.topPairs;
  out.push(ocard(ctx, { id: 14, tag: "Kombinace", title: "Nejčastější dvojice (Souvýskyt)",
    body: tp.map((p, i) => row(`${i + 1}. pár (${fmtInt(p.pocet)}×):`, grp(p.cisla, i < 2 ? "purple" : ""))).join("") }));
  const all = sortBy(byVlna, "cAll");
  out.push(ocard(ctx, { id: 15, tag: "Statistika", title: "Nejčastější čísla (celý řetězec)",
    body: row("TOP 5 nejčastějších:", grp(all.slice(0, 5).map((x) => x.c), "green"))
      + row("5 nejméně tažených:", grp(all.slice(-5).reverse().map((x) => x.c), "muted"))
      + row("Rekordman řetězce:", `č. ${all[0].c} (${fmtInt(all[0].cAll)}×)`) }));
  return out.join("");
}
