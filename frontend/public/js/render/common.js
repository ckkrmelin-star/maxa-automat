// Sdílené stavební bloky HTML. Všechny dynamické hodnoty se escapují.
import { escapuj, formatujDatumCas, formatujP, popisekCasuTahu } from "../util.js";

/** Jedna kulička s číslem. */
export function kulicka(n, cls = "") {
  return `<span class="ball ${escapuj(cls)}">${escapuj(String(n).padStart(2, "0"))}</span>`;
}

/** Barva dalšího osudí (např. euro čísla Eurojackpotu), jako „zlaté“ kuličky v původní aplikaci. */
export const BARVY_OSUDI = ["", "gold"];

/** Řada kuliček; prázdný seznam jako pomlčka. */
export function kulicky(list, cls = "") {
  if (!Array.isArray(list) || list.length === 0) return `<span class="stat-val">—</span>`;
  return `<div class="balls-row">${list.map((n) => kulicka(n, cls)).join("")}</div>`;
}

/** Rám karty: nadpis, nadtitulek, tělo a patička. */
export function karta({ title, kicker = "", body, wide = false, footer = "" }) {
  return `
    <article class="card${wide ? " span-full" : ""}">
      <div>
        <div class="card-top">
          ${kicker ? `<span class="card-kicker">${escapuj(kicker)}</span>` : ""}
          <h2 class="card-title">${escapuj(title)}</h2>
        </div>
        <div class="card-body">${body}</div>
      </div>
      ${footer ? `<div class="card-footer">${footer}</div>` : ""}
    </article>`;
}

/** Řádek karty „popisek – hodnota“. */
export function radek(label, valueHtml) {
  return `<div class="stat-row"><span class="stat-label">${escapuj(label)}</span><span class="stat-val">${valueHtml}</span></div>`;
}

/** Hodnota p nebo q se zvýrazněním, zda je pod 0,05. */
export function hodnotaP(p, label = "p") {
  const cls = p != null && p < 0.05 ? "sig" : "nonsig";
  return `<span class="pval ${cls}">${escapuj(label)} = ${formatujP(p)}</span>`;
}

/** Řádek chí² testu rovnoměrnosti s verdiktem. */
export function htmlRovnomernosti(test) {
  if (!test) return "";
  const verdict = test.p < 0.05
    ? "Odchylka od rovnoměrnosti je statisticky významná – zkontrolujte kvalitu dat."
    : "Četnosti odpovídají férovému losování (žádné číslo není „zvýhodněné“).";
  return `${radek("Chí² test rovnoměrnosti", `${escapuj(String(test.stat))} (df ${escapuj(String(test.df))}) · ${hodnotaP(test.p)}`)}
    <p class="card-note">${escapuj(verdict)}</p>`;
}

/** Všechna osudí jednoho tahu v jednom řádku; další osudí jsou oddělena „+“ a obarvena zlatě. */
export function htmlTahuOsudi(game, numbers) {
  const groups = game.pools
    .filter((p) => numbers && numbers[p.name])
    .map((p, i) => {
      const nums = p.ordered ? numbers[p.name] : [...numbers[p.name]].sort((a, b) => a - b);
      return nums.map((n) => kulicka(n, BARVY_OSUDI[i] ?? "gold")).join("");
    });
  return `<div class="balls-row">${groups.join(`<span class="ball-sep">+</span>`)}</div>`;
}

/** Karta s posledními tahy hry. */
export function kartaPoslednichTahu(game, draws) {
  const rows = (draws || []).map((d) => `
    <div class="draw-line">
      <span class="stat-label">${formatujDatumCas(d.drawn_at)}${d.slot ? ` · ${escapuj(popisekCasuTahu(d.slot))}` : ""}</span>
      <span>${htmlTahuOsudi(game, d.numbers)}</span>
    </div>`).join("");
  return karta({ title: "Posledních 10 tahů", kicker: `${game.name} · ${game.operator}`,
    body: rows || `<div class="empty-msg">Zatím žádná data.</div>` });
}
