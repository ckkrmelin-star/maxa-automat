// Registr rendererů karet podle klíče karty (klíče odpovídají registru karet v backendu, app/karty/registr.py).
// Karty přicházejí z API jako [{klic, nazev, verejna, sekce, data}] v pořadí nastaveném správcem.
import { escapuj } from "../util.js";
import { karta, kartaPoslednichTahu } from "./common.js";
import { RENDERERY_ZDARMA } from "./free.js";
import { RENDERERY_CAST1 } from "./original.js";
import { NAVAZANI_CAST2, RENDERERY_CAST2 } from "./original2.js";
import { RENDERERY_PRO } from "./pro.js";
import { RENDERERY_TESTU } from "./tests.js";

const RENDERERY = { ...RENDERERY_ZDARMA, ...RENDERERY_CAST1, ...RENDERERY_CAST2, ...RENDERERY_PRO, ...RENDERERY_TESTU };
const NAVAZANI = { ...NAVAZANI_CAST2 };

/** HTML jedné karty; neznámý klíč nebo chyba vykreslení nezastaví zbytek stránky. */
function htmlKarty(k, kontext) {
  const fn = RENDERERY[k.klic];
  try {
    return fn ? fn(k.data, kontext) : karta({ title: k.nazev, body: `<p class="card-note">Kartu zatím nelze zobrazit.</p>` });
  } catch (err) {
    console.error(`Karta ${k.klic}:`, err);
    return "";
  }
}

/**
 * Vykreslí karty v daném pořadí; karty sekce „testy“ seskupí do rozbalovacího bloku.
 * kontext: { game, slice, rezim: {regime, lastDate, target}, posledniTahy } — posledniTahy se ukážou,
 * když žádná hlavní karta nemá data (málo tahů).
 */
export function vykresliKarty(karty, kontext) {
  const hlavni = [];
  const testy = [];
  for (const k of karty) {
    const html = htmlKarty(k, kontext);
    if (html) (k.sekce === "testy" ? testy : hlavni).push(html);
  }
  if (!hlavni.length && kontext.posledniTahy) hlavni.push(kartaPoslednichTahu(kontext.game, kontext.posledniTahy));
  if (testy.length) {
    hlavni.push(`<details class="extra-section">
    <summary>${escapuj("Statistické testy z původního reportu (rovnoměrnost, struktura tahů, nezávislost, kalendář)")}</summary>
    <div class="cards-grid">${testy.join("")}</div></details>`);
  }
  return hlavni.join("");
}

/** Napojí interaktivní části karet (např. řazení srovnávací tabulky). */
export function navazKarty(root, karty) {
  for (const k of karty) {
    if (NAVAZANI[k.klic]) NAVAZANI[k.klic](root, k.data);
  }
}
