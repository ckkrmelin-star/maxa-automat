// Karta „Poslední tahy“: stránkovaný seznam uložených tahů s tlačítky pro smazání a ruční přepočet.
import { smaz, nacti, odesli } from "./api.js";
import { $, escapuj, formatujCele, popisekCasuTahu, zobraz } from "./util.js";

const PAGE = 50;
const view = { game: null, offset: 0, total: 0, seq: 0 };
let onCount = () => {};

/** Datum a čas tahu (bez časového posunu) v českém formátu. */
function formatujMistniCas(iso) {
  // drawn_at je pražský místní čas bez posunu: zobrazí se tak, jak je, v českém formátu.
  const m = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${Number(m[3])}. ${Number(m[2])}. ${m[1]} ${m[4]}:${m[5]}` : escapuj(iso);
}

/** Vykreslí záhlaví tabulky podle osudí hry. */
function vykresliHlavicku() {
  const pools = view.game.pools.map((p) => `<th>${escapuj(p.label)}</th>`).join("");
  const slot = view.game.slots.length ? `<th>${escapuj(view.game.slot_label || "Čas tahu")}</th>` : "";
  $("drawsHead").innerHTML = `<tr><th>Datum</th>${slot}<th>Ř.</th>${pools}<th>Zdroj</th><th></th></tr>`;
}

/** Vykreslí řádky tahů s tlačítky pro smazání. */
function vykresliRadky(items) {
  const cols = 4 + view.game.pools.length + (view.game.slots.length ? 1 : 0);
  if (!items.length) {
    $("drawsBody").innerHTML = `<tr><td colspan="${cols}" class="admin-empty">Pro tuto hru zatím nejsou uložené žádné tahy.</td></tr>`;
    return;
  }
  $("drawsBody").innerHTML = items.map((d) => {
    const slot = view.game.slots.length ? `<td>${escapuj(d.slot ? popisekCasuTahu(d.slot) : "–")}</td>` : "";
    const pools = view.game.pools.map((p) => `<td class="admin-nums">${escapuj((d.numbers[p.name] || []).join(" "))}</td>`).join("");
    return `<tr>
      <td>${formatujMistniCas(d.drawn_at)}</td>${slot}<td>${escapuj(d.line)}</td>${pools}
      <td class="small">${d.manual ? "ručně" : "import"}</td>
      <td><button type="button" class="btn-outline admin-del" data-id="${escapuj(d.id)}"
                  data-label="${escapuj(formatujMistniCas(d.drawn_at))}">Smazat</button></td>
    </tr>`;
  }).join("");
  $("drawsBody").querySelectorAll(".admin-del").forEach((btn) => {
    btn.addEventListener("click", () => smazTah(btn.dataset.id, btn.dataset.label));
  });
}

/** Vykreslí informace o stránce a tlačítka stránkování. */
function vykresliStrankovani() {
  const from = view.total ? view.offset + 1 : 0;
  const to = Math.min(view.offset + PAGE, view.total);
  $("pageInfo").textContent = `${formatujCele(from)}–${formatujCele(to)} z ${formatujCele(view.total)}`;
  $("btnNewer").disabled = view.offset === 0;
  $("btnOlder").disabled = to >= view.total;
  zobraz($("btnNewer").parentElement, view.total > PAGE);
}

/** Načte stránku uložených tahů hry. */
export async function nactiTahy(game, offset = view.offset) {
  if (game !== view.game) {
    view.game = game;
    vykresliHlavicku();
  }
  const seq = ++view.seq;
  const msg = $("drawsMsg");
  try {
    const res = await nacti(`/api/admin/games/${encodeURIComponent(game.slug)}/draws?limit=${PAGE}&offset=${Math.max(0, offset)}`);
    if (seq !== view.seq) return; // mezitím vyhrál novější požadavek (jiná hra/stránka)
    view.offset = res.offset;
    view.total = res.total;
    vykresliRadky(res.items);
    vykresliStrankovani();
    onCount(res.total);
    msg.textContent = "";
  } catch (err) {
    if (seq === view.seq) msg.textContent = err.message;
  }
}

/** Smaže tah po potvrzení a znovu načte tabulku. */
async function smazTah(id, label) {
  if (!confirm(`Opravdu smazat tah ${label}? Statistiky se přepočítají.`)) return;
  const msg = $("drawsMsg");
  msg.textContent = "Mažu a přepočítávám statistiky…";
  try {
    const res = await smaz(`/api/admin/games/${encodeURIComponent(view.game.slug)}/draws/${encodeURIComponent(id)}`);
    const offset = view.offset >= res.draws_count ? Math.max(0, view.offset - PAGE) : view.offset;
    await nactiTahy(view.game, offset);
    msg.textContent = `Tah ${label} byl smazán.`;
  } catch (err) {
    msg.textContent = err.message;
  }
}

/** Ručně spustí přepočet statistik hry. */
async function prepocitej() {
  const msg = $("drawsMsg");
  $("btnRecompute").disabled = true;
  msg.textContent = "Přepočítávám statistiky…";
  try {
    const res = await odesli(`/api/admin/games/${encodeURIComponent(view.game.slug)}/recompute`);
    msg.textContent = res.recomputed
      ? `Statistiky přepočítány (${formatujCele(res.draws_count)} tahů).`
      : "Přepočet selhal, podrobnosti jsou v logu serveru.";
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    $("btnRecompute").disabled = false;
  }
}

/** Napojí stránkování a tlačítko přepočtu. */
export function inicializujTabulkuTahu(countHandler) {
  onCount = countHandler;
  $("btnNewer").addEventListener("click", () => nactiTahy(view.game, view.offset - PAGE));
  $("btnOlder").addEventListener("click", () => nactiTahy(view.game, view.offset + PAGE));
  $("btnRecompute").addEventListener("click", prepocitej);
}
