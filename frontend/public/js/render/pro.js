// Karty pro předplatitele mimo původní model: další osudí, přechody, kombinace, zpětný test, časy tahů.
import { escapuj, formatujCele, formatujCislo, popisekCasuTahu } from "../util.js";
import { kulicka, kulicky, karta, hodnotaP, radek, htmlRovnomernosti } from "./common.js";

/** Karta přechodů z posledního tahu. */
function kartaPrechodu(tr) {
  if (!tr || !tr.sources.length) return "";
  const rows = tr.sources.map((s) => `
    <tr><td>${kulicka(s.from)}</td>
      <td>${s.top.slice(0, 3).map((c) => `${kulicka(c.to, "blue")} <span class="stat-sub">${formatujCele(c.observed)}× / ${formatujCislo(c.expected, 1)}</span>`).join(" ")}</td>
      <td>${hodnotaP(s.top[0]?.q, "q")}</td></tr>`).join("");
  return karta({
    title: "Přechody z posledního tahu",
    kicker: `${formatujCele(tr.tests)} testů · významných po korekci: ${formatujCele(tr.significant)}`,
    body: `<p class="card-note">Jak často po čísle z posledního tahu padlo v dalším tahu jiné číslo (pozorováno / očekáváno).
      Hodnota q je po Benjamini-Hochbergově korekci; q ≥ 0,05 znamená běžný náhodný výkyv.</p>
      <div class="table-wrap"><table><thead><tr><th>Z čísla</th><th>Nejčastější následníci</th><th>Nejsilnější</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

/** Karta nejčastějších dvojic/trojic s korekcí BH. */
function kartaKombinaci(title, combos) {
  if (!combos) return "";
  const rows = combos.top.map((c) => `
    <tr><td>${kulicky(c.numbers)}</td><td>${formatujCele(c.observed)}×</td><td>${formatujCislo(c.ratio, 2)}×</td><td>${hodnotaP(c.q, "q")}</td></tr>`).join("");
  return karta({
    title,
    kicker: `očekáváno ${formatujCislo(combos.expected, 2)}× · ${formatujCele(combos.tuples)} kombinací · významných: ${formatujCele(combos.significant)}`,
    body: `<p class="card-note">Nejčastější kombinace mají poměr nad 1 vždy – vybíráme maximum z tisíců možností.
      Proto rozhoduje q po korekci, ne samotný poměr.</p>
      <div class="table-wrap"><table><thead><tr><th>Čísla</th><th>Pozorováno</th><th>Poměr</th><th>q</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

/** Karta nejčastějších čísel podle pořadí tažení. */
function kartaPozic({ positions }) {
  if (!positions) return "";
  const rows = positions.map((p) => `
    <tr><td>${p.position}.</td><td>${p.top.map((t) => `${kulicka(t.n)} <span class="stat-sub">${formatujCele(t.count)}×</span>`).join(" ")}</td>
      <td>${formatujCislo(p.expected, 1)}</td><td>${hodnotaP(p.p)}</td></tr>`).join("");
  return karta({
    title: "Pořadí tažení: nejčastější čísla na pozici",
    body: `<div class="table-wrap"><table><thead><tr><th>Pozice</th><th>Nejčastější</th><th>Očekáváno</th><th>Test</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

/** Karta zpětného testu jednoduchých pravidel proti náhodě. */
function kartaZpetnehoTestu(bt) {
  if (!bt) return "";
  const rows = bt.rules.map((r) => `
    <tr><td>${escapuj(r.label)}</td><td>${formatujCele(r.steps)}</td><td>${formatujCislo(r.mean_hits, 3)}</td>
      <td>${formatujCislo(r.ci95[0], 3)} – ${formatujCislo(r.ci95[1], 3)}</td><td>${hodnotaP(r.p)}</td></tr>`).join("");
  return karta({
    wide: true,
    title: "Zpětný test jednoduchých pravidel proti náhodě",
    kicker: `výběr ${bt.pick} čísel · očekávaně ${formatujCislo(bt.expected_hits, 3)} trefených na tah`,
    body: `<p class="card-note">Každé pravidlo vybíralo čísla jen z tahů před testovaným tahem. Pokud interval spolehlivosti
      obsahuje očekávanou hodnotu, pravidlo není lepší než náhodný výběr.</p>
      <div class="table-wrap"><table><thead><tr><th>Pravidlo</th><th>Testů</th><th>Průměr trefených</th><th>95% interval</th><th>Rozdíl od náhody</th></tr></thead>
      <tbody>${rows}</tbody></table></div>`,
  });
}

/** Karta srovnání četností mezi časy tahů. */
function kartaCasuTahu(cmp) {
  if (!cmp) return "";
  const rows = Object.entries(cmp.slots).map(([name, s]) =>
    radek(`${popisekCasuTahu(name)} (${formatujCele(s.draws)} tahů)`, kulicky(s.top))).join("");
  return karta({
    title: "Liší se časy tahů?",
    kicker: "Test homogenity četností",
    body: `${rows}${radek("Chí² test", `${formatujCislo(cmp.stat, 1)} (df ${formatujCele(cmp.df)}) · ${hodnotaP(cmp.p)}`)}`,
  });
}

/** Karta nejčastějších čísel dalšího osudí. */
function kartaDalsihoOsudi(pool, info) {
  return karta({
    title: `${pool.label}: nejčastější a nejméně tažená`,
    kicker: `${formatujCele(info.draws)} tahů · ${pool.drawn} z ${pool.size}`,
    body: `${radek(`TOP ${info.most.length} nejčastějších:`, kulicky(info.most, "gold"))}
      ${radek(`${info.least.length} nejméně tažených:`, kulicky(info.least, "muted"))}
      ${htmlRovnomernosti(info.uniformity)}`,
  });
}

/** Karta po osudích: jedna karta za každé osudí v datech ({osudi: [{name, …}]}). */
export function poOsudich(fn) {
  return (d, k) => d.osudi.map((o) => {
    const pool = k.game.pools.find((p) => p.name === o.name);
    return pool ? fn(pool, o) : "";
  }).join("");
}

/** Renderery podle klíče karty. */
export const RENDERERY_PRO = {
  dalsi_osudi: poOsudich(kartaDalsihoOsudi),
  poradi_na_pozicich: poOsudich((pool, o) => kartaPozic(o)),
  prechody_z_posledniho: kartaPrechodu,
  nejcastejsi_dvojice: (d) => kartaKombinaci("Nejčastější dvojice (Poisson + BH)", d),
  nejcastejsi_trojice: (d) => kartaKombinaci("Nejčastější trojice (Poisson + BH)", d),
  zpetny_test: kartaZpetnehoTestu,
  casy_tahu: kartaCasuTahu,
};
