// Rozpis vybraných čísel do sázek podle typu sázky loterie, export CSV, tisk a uložení sady.
import { odesli } from "./api.js";
import { htmlUpozorneni } from "./generator-vysledek.js";
import { BARVY_OSUDI, kulicka } from "./render/common.js";
import { $, escapuj, formatujCele, formatujCislo, formatujP, zobraz } from "./util.js";

const MAX_ZOBRAZENYCH = 300;
let stav = null;

/** Zvolený typ sázky. */
function typ() {
  return stav.data.typy_sazek.find((t) => t.klic === $("typSazky").value) || stav.data.typy_sazek[0];
}

/** Počet vybraných čísel hlavního osudí. */
function pocetHlavnich() {
  return stav.vyber ? stav.vyber.osudi[0].cisla.length : 0;
}

/** Přizpůsobí formulář zvolenému typu a režimu (velikost, struktura skupin, záruka). */
function vykresliVolby() {
  const t = typ();
  if (!t) return;
  const rezim = $("rezim").value;
  $("typPopis").textContent = t.popis;
  const skupiny = t.druh === "skupiny";
  zobraz($("struktura"), rezim === "struktura");
  zobraz($("velikostField"), rezim !== "struktura" && t.velikosti.length > 1);
  zobraz($("zarukaField"), rezim === "zkraceny");
  const n = pocetHlavnich();
  const platne = t.velikosti.filter((k) => k <= n);
  const vychozi = skupiny ? Math.min(...t.velikosti) : Math.max(...(platne.length ? platne : t.velikosti));
  $("velikost").innerHTML = t.velikosti.map((k) => `<option value="${k}"${k === vychozi ? " selected" : ""}>
    ${escapuj(t.nazvy_velikosti[k] || `${k} čísel`)}</option>`).join("");
  $("zaruka").max = String(Math.max(2, Number($("velikost").value) - 1));
}

/** Vyplní volby typu sázky; struktura skupin s výchozím 1×T + 2×D + 1×S (je-li dost čísel). */
function vykresliTyp() {
  const t = typ();
  if (!t) return;
  $("rezim").innerHTML = t.rezimy.map((r) => `<option value="${escapuj(r.klic)}">${escapuj(r.nazev)}</option>`).join("");
  const vychozi = { 3: 1, 2: 2, 1: 1 };
  $("struktura").innerHTML = t.druh === "skupiny"
    ? [...t.velikosti].reverse().map((k) => `<label class="gen-field">Počet skupin – ${escapuj(t.nazvy_velikosti[k])}
        <input type="number" class="modal-input" data-velikost="${k}" min="0" max="20" step="1" value="${vychozi[k] || 0}" /></label>`).join("")
    : "";
  vykresliVolby();
}

/** Po novém výběru čísel připraví rozpis (skryje starý výsledek). */
export function pripravRozpis() {
  const typy = stav.data.typy_sazek;
  zobraz($("rozpisCard"), true);
  zobraz($("rozpisAkce"), false);
  $("rozpisBody").innerHTML = typy.length ? "" : `<p class="card-note">Pro tuto loterii nejsou definované typy sázek.</p>`;
  zobraz($("rozpisForm"), typy.length > 0);
  $("typSazky").innerHTML = typy.map((t) => `<option value="${escapuj(t.klic)}">${escapuj(t.nazev)}</option>`).join("");
  $("rozpisMsg").textContent = "";
  $("ulozitMsg").textContent = "";
  vykresliTyp();
}

/** Nastavení rozpisu z formuláře (kontrakt s API). */
function nastaveni() {
  const rezim = $("rezim").value;
  const out = { typ: typ().klic, rezim };
  if (rezim === "struktura") {
    out.struktura = {};
    $("struktura").querySelectorAll("[data-velikost]").forEach((el) => {
      if (Number(el.value) > 0) out.struktura[el.dataset.velikost] = Number(el.value);
    });
  } else {
    out.velikost = Number($("velikost").value);
    if (rezim === "zkraceny") out.zaruka = Number($("zaruka").value);
  }
  return out;
}

/** Vybraná čísla po osudích v pořadí síly. */
function cisla() {
  return Object.fromEntries(stav.vyber.osudi.map((o) => [o.osudi, o.cisla]));
}

/** Odkaz na CSV se stejným rozpisem. */
function odkazCsv(nast) {
  const q = new URLSearchParams({ typ: nast.typ, rezim: nast.rezim, metoda: stav.vyber.metoda.klic });
  if (nast.velikost) q.set("velikost", String(nast.velikost));
  if (nast.zaruka) q.set("zaruka", String(nast.zaruka));
  if (nast.struktura) q.set("struktura", Object.entries(nast.struktura).map(([k, v]) => `${k}:${v}`).join(","));
  Object.entries(cisla()).forEach(([pool, vals]) => q.set(`c_${pool}`, vals.join(",")));
  return `/api/generator/${encodeURIComponent(stav.hra.slug)}/rozpis.csv?${q}`;
}

/** Historie jedné sázky: kolikrát padla všechna čísla společně vs. očekávání u férové náhody. */
function htmlHistorie(h) {
  if (!h) return "";
  const sig = h.q < 0.05 ? ` <span class="gen-sig">q = ${formatujP(h.q)}</span>` : ` · q = ${formatujP(h.q)}`;
  return `<div class="gen-group-stat">Všechna čísla společně: <strong>${formatujCele(h.spolecne)}×</strong>
    (náhoda ${formatujCislo(h.ocekavano, 1)}×) · p = ${formatujP(h.p)}${sig}</div>`;
}

/** Jedna sázka rozpisu jako karta skupiny/sloupce. */
function htmlSazky(s) {
  const dopl = Object.values(s.doplnkova || {}).map((vals) => vals.map((n) => kulicka(n, BARVY_OSUDI[1])).join(""));
  const cena = s.cena != null ? `${formatujCislo(s.cena, 2)} Kč` : "";
  return `<div class="gen-group">
    <div class="gen-group-head"><span>#${escapuj(s.poradi)} · ${escapuj(s.druh)}</span><span>${escapuj(cena)}</span></div>
    <div class="balls-row">${s.cisla.map((n) => kulicka(n, "mini")).join("")}${dopl.length
      ? `<span class="ball-sep">+</span>${dopl.join("")}` : ""}</div>
    ${htmlHistorie(s.historie)}
  </div>`;
}

/** Celý rozpis: souhrn, upozornění a sázky. */
function htmlRozpisu(r) {
  const cena = r.cena_celkem != null ? `${formatujCislo(r.cena_celkem, 2)} Kč` : "neuvedena (cenu sázky nenastavil správce)";
  const h = r.historie;
  const historie = h.spocteno
    ? `Historie ${formatujCele(h.tahu)} tahů · skupin s odchylkou po BH korekci (q &lt; 0,05): ${formatujCele(h.vyznamnych)}
       z ${formatujCele(h.skupin)}. Při mnoha skupinách se náhodné „odchylky“ objevují i ve férové loterii.`
    : escapuj(h.duvod || "");
  const zobrazene = r.sazky.slice(0, MAX_ZOBRAZENYCH);
  return `
    ${htmlUpozorneni(r.upozorneni)}
    <div class="gen-sum">
      <span>Typ: <strong>${escapuj(r.typ.nazev)}</strong> · ${escapuj(r.rezim.nazev)}</span>
      <span>Počet sázek: <strong>${formatujCele(r.pocet_sazek)}</strong></span>
      <span>Cena celkem: <strong>${escapuj(cena)}</strong></span>
    </div>
    <p class="card-note">${historie}</p>
    <div class="gen-groups">${zobrazene.map(htmlSazky).join("")}</div>
    ${r.sazky.length > zobrazene.length
      ? `<p class="card-note">Zobrazeno prvních ${MAX_ZOBRAZENYCH} sázek; kompletní rozpis je v CSV.</p>` : ""}`;
}

/** Odešle rozpis a vykreslí výsledek. */
async function rozepis(event) {
  event.preventDefault();
  const nast = nastaveni();
  const msg = $("rozpisMsg");
  msg.textContent = "Rozepisuji…";
  try {
    stav.rozpis = await odesli(`/api/generator/${encodeURIComponent(stav.hra.slug)}/rozpis`, { cisla: cisla(), ...nast });
    stav.rozpis.vstup = nast;
    msg.textContent = "";
    $("rozpisBody").innerHTML = htmlRozpisu(stav.rozpis);
    $("btnCsv").href = odkazCsv(nast);
    zobraz($("rozpisAkce"), true);
  } catch (err) {
    msg.textContent = err.message;
  }
}

/** Uloží výběr a rozpis jako sadu, která se vyhodnotí proti dalším tahům. */
async function ulozSadu() {
  const msg = $("ulozitMsg");
  const z = stav.zadani;
  const nazev = $("nazevSady").value.trim() || `${stav.hra.name} – ${stav.vyber.metoda.nazev}`;
  msg.textContent = "Ukládám…";
  try {
    await odesli("/api/sady", {
      nazev: nazev.slice(0, 100), hra: stav.hra.slug, metoda: z.metoda, parametry: stav.vyber.parametry,
      pocet: z.pocet, okno: z.okno, kroky: z.kroky, cas_tahu: z.cas_tahu, cisla: cisla(),
      rozpis: stav.rozpis ? stav.rozpis.vstup : null,
    });
    msg.innerHTML = `Uloženo. <a href="/sady.html">Moje sady</a>`;
  } catch (err) {
    msg.textContent = err.message;
  }
}

/** Připraví hlavičku tisku a otevře dialog tisku. */
function tisk() {
  $("printMeta").textContent = `${stav.hra.name} · ${stav.vyber.metoda.nazev} · ${new Date().toLocaleString("cs-CZ")}`;
  window.print();
}

/** Napojí ovládání rozpisu; `s` je sdílený stav stránky generátoru. */
export function inicializujRozpis(s) {
  stav = s;
  $("typSazky").addEventListener("change", vykresliTyp);
  $("rezim").addEventListener("change", vykresliVolby);
  $("velikost").addEventListener("change", () => { $("zaruka").max = String(Math.max(2, Number($("velikost").value) - 1)); });
  $("rozpisForm").addEventListener("submit", rozepis);
  $("btnUlozit").addEventListener("click", ulozSadu);
  $("btnTisk").addEventListener("click", tisk);
}
