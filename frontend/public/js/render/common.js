// Shared HTML building blocks. All dynamic values are escaped.
import { esc, fmtDateTime, fmtP, slotLabel } from "../util.js";

export function ball(n, cls = "") {
  return `<span class="ball ${esc(cls)}">${esc(String(n).padStart(2, "0"))}</span>`;
}

/** Colour of an extra pool (Eurojackpot euro numbers etc.), as in the original "gold" balls. */
export const POOL_COLORS = ["", "gold"];

export function balls(list, cls = "") {
  if (!Array.isArray(list) || list.length === 0) return `<span class="stat-val">—</span>`;
  return `<div class="balls-row">${list.map((n) => ball(n, cls)).join("")}</div>`;
}

export function card({ title, kicker = "", body, wide = false, footer = "" }) {
  return `
    <article class="card${wide ? " span-full" : ""}">
      <div>
        <div class="card-top">
          ${kicker ? `<span class="card-kicker">${esc(kicker)}</span>` : ""}
          <h2 class="card-title">${esc(title)}</h2>
        </div>
        <div class="card-body">${body}</div>
      </div>
      ${footer ? `<div class="card-footer">${footer}</div>` : ""}
    </article>`;
}

export function row(label, valueHtml) {
  return `<div class="stat-row"><span class="stat-label">${esc(label)}</span><span class="stat-val">${valueHtml}</span></div>`;
}

/** p or q value with a hint whether it is below 0.05. */
export function pValue(p, label = "p") {
  const cls = p != null && p < 0.05 ? "sig" : "nonsig";
  return `<span class="pval ${cls}">${esc(label)} = ${fmtP(p)}</span>`;
}

export function uniformityHtml(test) {
  if (!test) return "";
  const verdict = test.p < 0.05
    ? "Odchylka od rovnoměrnosti je statisticky významná – zkontrolujte kvalitu dat."
    : "Četnosti odpovídají férovému losování (žádné číslo není „zvýhodněné“).";
  return `${row("Chí² test rovnoměrnosti", `${esc(String(test.stat))} (df ${esc(String(test.df))}) · ${pValue(test.p)}`)}
    <p class="card-note">${esc(verdict)}</p>`;
}

/** All pools of one draw in a single row; extra pools are separated by "+" and coloured gold. */
export function poolDrawHtml(game, numbers) {
  const groups = game.pools
    .filter((p) => numbers && numbers[p.name])
    .map((p, i) => {
      const nums = p.ordered ? numbers[p.name] : [...numbers[p.name]].sort((a, b) => a - b);
      return nums.map((n) => ball(n, POOL_COLORS[i] ?? "gold")).join("");
    });
  return `<div class="balls-row">${groups.join(`<span class="ball-sep">+</span>`)}</div>`;
}

export function lastDrawsCard(game, draws) {
  const rows = (draws || []).map((d) => `
    <div class="draw-line">
      <span class="stat-label">${fmtDateTime(d.drawn_at)}${d.slot ? ` · ${esc(slotLabel(d.slot))}` : ""}</span>
      <span>${poolDrawHtml(game, d.numbers)}</span>
    </div>`).join("");
  return card({ title: "Posledních 10 tahů", kicker: `${game.name} · ${game.operator}`,
    body: rows || `<div class="empty-msg">Zatím žádná data.</div>` });
}
