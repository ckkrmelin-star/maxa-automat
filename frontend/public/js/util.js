// Small helpers shared by all modules. Everything that ends up in innerHTML goes through esc().

const ESCAPES = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };

export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (ch) => ESCAPES[ch]);
}

const numberFmt = new Intl.NumberFormat("cs-CZ");

export function fmtInt(value) {
  return value == null ? "–" : numberFmt.format(value);
}

export function fmtNum(value, digits = 2) {
  if (value == null || Number.isNaN(value)) return "–";
  return Number(value).toLocaleString("cs-CZ", { minimumFractionDigits: digits, maximumFractionDigits: digits });
}

export function fmtP(p) {
  if (p == null) return "–";
  if (p < 0.0001) return "< 0,0001";
  return fmtNum(p, 4);
}

export function fmtDateTime(iso) {
  if (!iso) return "–";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return esc(iso);
  return d.toLocaleString("cs-CZ", { day: "numeric", month: "numeric", year: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function $(id) {
  return document.getElementById(id);
}

export function show(el, visible = true) {
  el.classList.toggle("hidden", !visible);
}

export const SLOT_LABELS = {
  all: "Všechny tahy",
  odpoledne: "Odpoledne",
  vecer: "Večer",
  poledne: "Poledne",
  tah1: "1. tah",
  tah2: "2. tah",
};

export function slotLabel(slot) {
  return SLOT_LABELS[slot] || slot;
}
