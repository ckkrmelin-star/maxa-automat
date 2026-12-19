// Vykreslení výsledku výběru: vybraná čísla, zpětný test proti náhodě a rozbor „proč“ u každého čísla.
import { BARVY_OSUDI, hodnotaP, kulicka, radek } from "./render/common.js";
import { escapuj, formatujCele, formatujCislo, formatujDatumCas, popisekCasuTahu } from "./util.js";

const POPISKY_ROZBORU = {
  rezim: "Režim", skore: "Skóre vlny", repScore: "Skóre reportu", hlasy: "Hlasy", ema: "EMA %", mom: "Momentum",
  gap: "Mezera", avgGap: "Prům. mezera", hazard: "Hazard %", mkvHits: "Přechody", c20: "Krátké okno",
  c100: "Dlouhé okno", cAll: "Celkem", role: "Role", spolecne: "Společně v horizontech",
};

/** Upozornění, které doprovází každý výsledek (i v tisku). */
export function htmlUpozorneni(text) {
  return `<div class="gen-note"><strong>${escapuj(text)}</strong> Zpětný test popisuje minulost; budoucí tahy jsou
    nezávislé a každá kombinace má stejnou pravděpodobnost.</div>`;
}

/** Hodnota buňky rozboru (čísla na 2 desetinná místa). */
function hodnotaRozboru(v) {
  if (typeof v === "number") return Number.isInteger(v) ? formatujCele(v) : formatujCislo(v, 2);
  return escapuj(v ?? "–");
}

/** Tabulka rozboru: proč metoda vybrala každé číslo. */
function htmlRozboru(rozbor) {
  if (!rozbor.length) return "";
  const pole = Object.keys(POPISKY_ROZBORU).filter((k) => rozbor.some((r) => k in r));
  const head = `<tr><th>Pořadí</th><th>Číslo</th>${pole.map((k) => `<th>${escapuj(POPISKY_ROZBORU[k])}</th>`).join("")}</tr>`;
  const rows = rozbor.map((r) => `<tr><td>${escapuj(r.poradi)}.</td><td>${kulicka(r.c, "mini")}</td>
    ${pole.map((k) => `<td>${hodnotaRozboru(r[k])}</td>`).join("")}</tr>`).join("");
  return `<details class="gen-details" open><summary>Rozbor: metriky, podle kterých metoda čísla seřadila</summary>
    <div class="table-wrap"><table><thead>${head}</thead><tbody>${rows}</tbody></table></div></details>`;
}

/** Slovní shrnutí zpětného testu (neutrální). */
function verdikt(zt) {
  if (zt.p >= 0.05) return "Rozdíl proti náhodnému výběru není statisticky významný – pravidlo se v minulosti chovalo jako náhoda.";
  return "Rozdíl proti náhodě vyšel formálně významný, ale jde o jeden z mnoha možných testů a minulost se do budoucích tahů nepřenáší.";
}

/** Karta zpětného testu: pravidlo vs. náhodný výběr stejné velikosti. */
export function htmlZpetnehoTestu(zt, pocet) {
  if (!zt) return `<p class="card-note">Na zpětný test je zatím málo tahů.</p>`;
  const rozdeleni = zt.rozdeleni.map((r) => `<tr><td>${escapuj(r.zasahu)}</td><td>${formatujCele(r.pozorovano)}</td>
    <td>${formatujCislo(r.ocekavano, 1)}</td></tr>`).join("");
  return `
    ${radek("Testovaných tahů", `${formatujCele(zt.kroky)} <span class="stat-sub">(okno ${formatujCele(zt.okno)} tahů)</span>`)}
    ${radek(`Průměr zásahů z ${pocet} čísel`, `${formatujCislo(zt.prumer, 3)} <span class="stat-sub">95% IS ${formatujCislo(zt.ci95[0], 2)}–${formatujCislo(zt.ci95[1], 2)}</span>`)}
    ${radek("Náhodný výběr (očekávání)", formatujCislo(zt.nahoda_prumer, 3))}
    ${radek("Aspoň 1 zásah: pravidlo / náhoda", `${formatujCislo(zt.zasah1_pct, 1)} % / ${formatujCislo(zt.nahoda_zasah1_pct, 1)} %`)}
    ${radek("Aspoň 2 zásahy: pravidlo / náhoda", `${formatujCislo(zt.zasah2_pct, 1)} % / ${formatujCislo(zt.nahoda_zasah2_pct, 1)} %`)}
    ${radek("Nejvíce zásahů v jednom tahu", formatujCele(zt.max))}
    ${radek("Srovnání s náhodou", `z = ${formatujCislo(zt.z, 2)} · ${hodnotaP(zt.p)}`)}
    <p class="card-note">${escapuj(verdikt(zt))}${zt.omezeno ? " Počet kroků byl zkrácen kvůli výpočetnímu limitu." : ""}</p>
    <details class="gen-details"><summary>Rozdělení zásahů vs. náhoda</summary>
      <div class="table-wrap"><table><thead><tr><th>Zásahů</th><th>Pozorováno</th><th>Náhoda (očekáváno)</th></tr></thead>
      <tbody>${rozdeleni}</tbody></table></div></details>`;
}

/** Jedno osudí: čísla v pořadí síly, zpětný test a rozbor. */
function htmlOsudi(o, i, vyber) {
  const barva = BARVY_OSUDI[i] ?? "gold";
  const nahradni = o.metoda !== vyber.metoda.klic
    ? `<p class="card-note">Pro toto osudí zvolená metoda nedává smysl; použity nejčastější čísla.</p>` : "";
  return `<div class="gen-pool">
    <div class="gen-pool-head">${escapuj(o.label)} – ${escapuj(o.cisla.length)} z ${escapuj(o.size)}</div>
    <div class="balls-row">${o.cisla.map((n) => kulicka(n, barva)).join("")}</div>
    <p class="card-note">Seřazeno: ${escapuj(o.serazena.join(", "))}</p>
    ${nahradni}
    <div class="gen-cols">
      <div>${htmlZpetnehoTestu(o.zpetny_test, o.cisla.length)}</div>
    </div>
    ${htmlRozboru(o.rozbor)}
  </div>`;
}

/** Celý výsledek výběru včetně upozornění. */
export function htmlVyberu(vyber) {
  const cas = vyber.cas_tahu ? ` · jen ${popisekCasuTahu(vyber.cas_tahu)}` : "";
  return `
    ${htmlUpozorneni(vyber.upozorneni)}
    <p class="card-note">Metoda <strong>${escapuj(vyber.metoda.nazev)}</strong> na posledních ${formatujCele(Math.min(vyber.okno, vyber.tahu))}
      tazích${escapuj(cas)} · poslední tah ${formatujDatumCas(vyber.posledni_tah)}</p>
    ${vyber.osudi.map((o, i) => htmlOsudi(o, i, vyber)).join("")}`;
}
