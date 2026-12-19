// "Přidat tah ručně" card: a form generated from the game's pools and slots.
import { post } from "./api.js";
import { $, esc, fmtInt, slotLabel, show } from "./util.js";

let game = null;
let onChanged = () => {};

function poolHtml(pool) {
  const inputs = Array.from({ length: pool.drawn }, (_, i) => `
    <input type="number" class="modal-input admin-num" inputmode="numeric" min="1" max="${pool.size}"
           data-pool="${esc(pool.name)}" data-index="${i}" aria-label="${esc(pool.label)} ${i + 1}" required />`).join("");
  const hint = `${pool.drawn} čísel z 1–${pool.size}${pool.ordered ? ", v pořadí tažení" : ""}`;
  return `
    <fieldset class="admin-pool">
      <legend class="admin-label">${esc(pool.label)} <span class="small">(${esc(hint)})</span></legend>
      <div class="admin-num-grid">${inputs}</div>
    </fieldset>`;
}

function defaultDateTime() {
  const now = new Date();
  now.setSeconds(0, 0);
  const pad = (n) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}T${pad(now.getHours())}:${pad(now.getMinutes())}`;
}

export function setFormGame(next) {
  game = next;
  $("poolInputs").innerHTML = game.pools.map(poolHtml).join("");
  const hasSlots = game.slots.length > 0;
  show($("slotField"), hasSlots);
  $("slotLabel").textContent = game.slot_label || "Čas tahu";
  $("drawSlot").innerHTML = hasSlots
    ? game.slots.map((s) => `<option value="${esc(s)}">${esc(slotLabel(s))}</option>`).join("")
    : "";
  if (!$("drawAt").value) $("drawAt").value = defaultDateTime();
  $("addMsg").textContent = "";
  bindPaste();
}

// Pasting "1 2 3 4 5 6" into one input spreads the numbers over the following inputs of the pool.
function bindPaste() {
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

function collect() {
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

async function submit(event) {
  event.preventDefault();
  const msg = $("addMsg");
  let body;
  try {
    body = collect();
  } catch (err) {
    msg.textContent = err.message;
    return;
  }
  $("btnAdd").disabled = true;
  msg.textContent = "Ukládám a přepočítávám statistiky…";
  try {
    const res = await post(`/api/admin/games/${encodeURIComponent(game.slug)}/draws`, body);
    msg.textContent = `Tah uložen (${fmtInt(res.draws_count)} tahů v databázi).`;
    $("poolInputs").querySelectorAll(".admin-num").forEach((i) => { i.value = ""; });
    onChanged(res.draws_count);
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    $("btnAdd").disabled = false;
  }
}

export function initDrawForm(changed) {
  onChanged = changed;
  $("drawForm").addEventListener("submit", submit);
  $("drawForm").addEventListener("reset", () => {
    $("addMsg").textContent = "";
    setTimeout(() => { $("drawAt").value = defaultDateTime(); }, 0);
  });
}
