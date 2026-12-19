// Drobné pomocné funkce sdílené všemi moduly. Vše, co končí v innerHTML, prochází přes escapuj().

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

/** Escapuje hodnotu pro bezpečné vložení do HTML. */
export function escapuj(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ESCAPES[ch]);
}

const numberFmt = new Intl.NumberFormat("cs-CZ");

/** Celé číslo v českém formátu (s mezerami mezi tisíci). */
export function formatujCele(value) {
  return value == null ? "–" : numberFmt.format(value);
}

/** Desetinné číslo v českém formátu se zadaným počtem míst. */
export function formatujCislo(value, digits = 2) {
  if (value == null || Number.isNaN(value)) return "–";
  return Number(value).toLocaleString("cs-CZ", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

/** p-hodnota na 4 desetinná místa; velmi malé hodnoty jako „< 0,0001“. */
export function formatujP(p) {
  if (p == null) return "–";
  if (p < 0.0001) return "< 0,0001";
  return formatujCislo(p, 4);
}

/** Datum a čas z ISO řetězce v českém formátu. */
export function formatujDatumCas(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return escapuj(iso);
  return d.toLocaleString("cs-CZ", { day: "numeric", month: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

/** Zkratka pro document.getElementById. */
export function $(id) {
  return document.getElementById(id);
}

/** Zobrazí nebo skryje prvek přepnutím třídy „hidden“. */
export function zobraz(el, visible = true) {
  el.classList.toggle("hidden", !visible);
}

export const POPISKY_CASU_TAHU = {
  all: "Všechny tahy",
  odpoledne: "Odpoledne",
  vecer: "Večer",
  poledne: "Poledne",
  tah1: "1. tah",
  tah2: "2. tah",
};

/** Český popisek času tahu (slotu). */
export function popisekCasuTahu(slot) {
  return POPISKY_CASU_TAHU[slot] || slot;
}
