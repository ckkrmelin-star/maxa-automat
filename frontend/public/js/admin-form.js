// Karta „Přidat tah ručně“: formulář sestavený podle osudí a časů tahů dané hry.
import { odesli } from "./api.js";
import { $, escapuj, formatujCele, popisekCasuTahu, zobraz } from "./util.js";

let game = null;
let onChanged = () => {};

/** HTML polí pro čísla jednoho osudí. */
function htmlOsudi(pool) {
  const inputs = Array.from({ length: pool.drawn }, (_, i) => `
    <input type="number" class="modal-input admin-num" inputmode="numeric" min="1" max="${pool.size}"
           data-pool="${escapuj(pool.name)}" data-index="${i}" aria-label="${escapuj(pool.label)} ${i + 1}" required />`).join("");
  const hint = `${pool.drawn} čísel z 1–${pool.size}${pool.ordered ? ", v pořadí tažení" : ""}`;
  return `
    <fieldset class="admin-pool">
      <legend class="admin-label">${escapuj(pool.label)} <span class="small">(${escapuj(hint)})</span></legend>
      <div class="admin-num-grid">${inputs}</div>
    </fieldset>`;
}

/** Aktuální místní datum a čas ve formátu pole datetime-local. */
function vychoziDatumCas() {
  const now = new Date();
  now.setSeconds(0, 0);
  const doplnNulu = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${doplnNulu(now.getMonth() + 1)}-${doplnNulu(now.getDate())}T${doplnNulu(now.getHours())}:${doplnNulu(now.getMinutes())}`;
}

/** Sestaví formulář podle osudí a časů tahů zvolené hry. */
export function nastavHruFormulare(next) {
  game = next;
  $("poolInputs").innerHTML = game.pools.map(htmlOsudi).join("");
  const hasSlots = game.slots.length > 0;
  zobraz($("slotField"), hasSlots);
  $("slotLabel").textContent = game.slot_label || "Čas tahu";
  $("drawSlot").innerHTML = hasSlots
    ? game.slots.map((s) => `<option value="${escapuj(s)}">${escapuj(popisekCasuTahu(s))}</option>`).join("")
    : "";
  if (!$("drawAt").value) $("drawAt").value = vychoziDatumCas();
  $("addMsg").textContent = "";
  navazVkladani();
}

// Vložení „1 2 3 4 5 6“ do jednoho pole rozdělí čísla do následujících polí téhož osudí.
function navazVkladani() {
  $("poolInputs").querySelectorAll(".admin-num").forEach((input) => {
    input.addEventListener("paste", (event) => {
      const text = (event.clipboardData || window.clipboardData).getData("text");
      const nums = text.split(/[^0-9]+/).filter(Boolean);
      if (nums.length < 2) return;
      event.preventDefault();
      const peers = [...$("poolInputs").querySelectorAll(`.admin-num[data-pool="${CSS.escape(input.dataset.pool)}"]`)];
      const start = Number(input.dataset.index);
      nums.forEach((n, i) => {
        if (peers[start + i]) peers[start + i].value = n;
      });
    });
  });
}

/** Posbírá a zkontroluje hodnoty formuláře; vrátí tělo požadavku. */
function posbirejTah() {
  const numbers = {};
  for (const pool of game.pools) {
    const inputs = [...$("poolInputs").querySelectorAll(`.admin-num[data-pool="${CSS.escape(pool.name)}"]`)];
    const values = inputs.map((i) => i.value.trim());
    if (values.some((v) => v === "")) throw new Error(`${pool.label}: vyplňte všech ${pool.drawn} čísel.`);
    const nums = values.map(Number);
    if (nums.some((n) => !Number.isInteger(n) || n < 1 || n > pool.size)) {
      throw new Error(`${pool.label}: čísla musí být v rozsahu 1–${pool.size}.`);
    }
    if (new Set(nums).size !== nums.length) throw new Error(`${pool.label}: čísla se nesmí opakovat.`);
    numbers[pool.name] = nums;
  }
  const drawnAt = $("drawAt").value;
  if (!drawnAt) throw new Error("Vyplňte datum a čas tahu.");
  return { drawn_at: drawnAt, slot: game.slots.length ? $("drawSlot").value : null, numbers };
}

/** Uloží ručně zadaný tah. */
async function odesliTah(event) {
  event.preventDefault();
  const msg = $("addMsg");
  let body;
  try {
    body = posbirejTah();
  } catch (err) {
    msg.textContent = err.message;
    return;
  }
  $("btnAdd").disabled = true;
  msg.textContent = "Ukládám a přepočítávám statistiky…";
  try {
    const res = await odesli(`/api/admin/games/${encodeURIComponent(game.slug)}/draws`, body);
    msg.textContent = `Tah uložen (${formatujCele(res.draws_count)} tahů v databázi).`;
    $("poolInputs").querySelectorAll(".admin-num").forEach((i) => { i.value = ""; });
    onChanged(res.draws_count);
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    $("btnAdd").disabled = false;
  }
}

/** Napojí odeslání a vymazání formuláře. */
export function inicializujFormularTahu(changed) {
  onChanged = changed;
  $("drawForm").addEventListener("submit", odesliTah);
  $("drawForm").addEventListener("reset", () => {
    $("addMsg").textContent = "";
    setTimeout(() => { $("drawAt").value = vychoziDatumCas(); }, 0);
  });
}
