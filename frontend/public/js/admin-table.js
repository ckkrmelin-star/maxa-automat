// "Poslední tahy" card: paged list of stored draws with delete buttons, plus manual recompute.
import { del, get, post } from "./api.js";
import { $, esc, fmtInt, slotLabel, show } from "./util.js";

const PAGE = 50;
const view = { game: null, offset: 0, total: 0, seq: 0 };
let onCount = () => {};

function fmtLocal(iso) {
  // drawn_at is Prague local time without an offset: show it as is, Czech style.
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${Number(m[3])}. ${Number(m[2])}. ${m[1]} ${m[4]}:${m[5]}` : esc(iso);
}

function renderHead() {
  const pools = view.game.pools.map((p) => `<th>${esc(p.label)}</th>`).join("");
  const slot = view.game.slots.length ? `<th>${esc(view.game.slot_label || "Čas tahu")}</th>` : "";
  $("drawsHead").innerHTML = `<tr><th>Datum</th>${slot}<th>Ř.</th>${pools}<th>Zdroj</th><th></th></tr>`;
}

function renderRows(items) {
  const cols = 4 + view.game.pools.length + (view.game.slots.length ? 1 : 0);
  if (!items.length) {
    $("drawsBody").innerHTML = `<tr><td colspan="${cols}" class="admin-empty">Pro tuto hru zatím nejsou uložené žádné tahy.</td></tr>`;
    return;
  }
  $("drawsBody").innerHTML = items.map((d) => {
    const slot = view.game.slots.length ? `<td>${esc(d.slot ? slotLabel(d.slot) : "–")}</td>` : "";
    const pools = view.game.pools.map((p) => `<td class="admin-nums">${esc((d.numbers[p.name] || []).join(" "))}</td>`).join("");
    return `<tr>
      <td>${fmtLocal(d.drawn_at)}</td>${slot}<td>${esc(d.line)}</td>${pools}
      <td class="small">${d.manual ? "ručně" : "import"}</td>
      <td><button type="button" class="btn-outline admin-del" data-id="${esc(d.id)}"
                  data-label="${esc(fmtLocal(d.drawn_at))}">Smazat</button></td>
    </tr>`;
  }).join("");
  $("drawsBody").querySelectorAll(".admin-del").forEach((btn) => {
    btn.addEventListener("click", () => removeDraw(btn.dataset.id, btn.dataset.label));
  });
}

function renderPager() {
  const from = view.total ? view.offset + 1 : 0;
  const to = Math.min(view.offset + PAGE, view.total);
  $("pageInfo").textContent = `${fmtInt(from)}–${fmtInt(to)} z ${fmtInt(view.total)}`;
  $("btnNewer").disabled = view.offset === 0;
  $("btnOlder").disabled = to >= view.total;
  show($("btnNewer").parentElement, view.total > PAGE);
}

export async function loadDraws(game, offset = view.offset) {
  if (game !== view.game) {
    view.game = game;
    renderHead();
  }
  const seq = ++view.seq;
  const msg = $("drawsMsg");
  try {
    const res = await get(`/api/admin/games/${encodeURIComponent(game.slug)}/draws?limit=${PAGE}&offset=${Math.max(0, offset)}`);
    if (seq !== view.seq) return; // a newer request (other game/page) won
    view.offset = res.offset;
    view.total = res.total;
    renderRows(res.items);
    renderPager();
    onCount(res.total);
    msg.textContent = "";
  } catch (err) {
    if (seq === view.seq) msg.textContent = err.message;
  }
}

async function removeDraw(id, label) {
  if (!confirm(`Opravdu smazat tah ${label}? Statistiky se přepočítají.`)) return;
  const msg = $("drawsMsg");
  msg.textContent = "Mažu a přepočítávám statistiky…";
  try {
    const res = await del(`/api/admin/games/${encodeURIComponent(view.game.slug)}/draws/${encodeURIComponent(id)}`);
    const offset = view.offset >= res.draws_count ? Math.max(0, view.offset - PAGE) : view.offset;
    await loadDraws(view.game, offset);
    msg.textContent = `Tah ${label} byl smazán.`;
  } catch (err) {
    msg.textContent = err.message;
  }
}

async function recompute() {
  const msg = $("drawsMsg");
  $("btnRecompute").disabled = true;
  msg.textContent = "Přepočítávám statistiky…";
  try {
    const res = await post(`/api/admin/games/${encodeURIComponent(view.game.slug)}/recompute`);
    msg.textContent = res.recomputed
      ? `Statistiky přepočítány (${fmtInt(res.draws_count)} tahů).`
      : "Přepočet selhal, podrobnosti jsou v logu serveru.";
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    $("btnRecompute").disabled = false;
  }
}

export function initDrawTable(countHandler) {
  onCount = countHandler;
  $("btnNewer").addEventListener("click", () => loadDraws(view.game, view.offset - PAGE));
  $("btnOlder").addEventListener("click", () => loadDraws(view.game, view.offset + PAGE));
  $("btnRecompute").addEventListener("click", recompute);
}
