// "Nahrát soubor" card: dry-run check, upload, result summary and the table of rejected rows.
import { ApiError, upload } from "./api.js";
import { $, esc, fmtInt } from "./util.js";

const MAX_MB = 20;
let game = null;
let onChanged = () => {};
let busy = false;

export function setUploadGame(next) {
  game = next;
  $("templateLink").href = `/api/admin/template/${encodeURIComponent(game.slug)}.csv`;
  $("templateLink").setAttribute("download", `sablona-${game.slug}.csv`);
  $("csvHeader").textContent = ["drawn_at", "slot", "line", ...game.pools.map((p) => p.name)].join(",");
  $("uploadMsg").textContent = "";
  $("uploadResult").innerHTML = "";
}

function row(label, value) {
  return `<div class="stat-row"><span class="stat-label">${esc(label)}</span><span class="stat-val">${value}</span></div>`;
}

function renderResult(res) {
  const errors = res.errors || [];
  const newRows = Math.max(0, res.valid - res.duplicates);
  const summary = [
    row("Načteno řádků", fmtInt(res.parsed)),
    row("Platných tahů", fmtInt(res.valid)),
    row("Již uložených / duplicitních", fmtInt(res.duplicates)),
    res.dry_run ? row("Bude nově uloženo", fmtInt(newRows)) : row("Nově uloženo", fmtInt(res.inserted)),
    row("Chybných řádků", res.error_count ? `<span class="admin-bad">${fmtInt(res.error_count)}</span>` : "0"),
    row("Tahů v databázi", fmtInt(res.draws_count)),
  ].join("");
  const more = res.error_count > errors.length
    ? `<p class="warn-msg">Zobrazeno prvních ${errors.length} z ${fmtInt(res.error_count)} chyb.</p>` : "";
  const table = errors.length ? `
    <div class="table-wrap admin-errors">
      <table>
        <thead><tr><th>Řádek</th><th>Chyba</th></tr></thead>
        <tbody>${errors.map((e) => `<tr><td>${esc(e.row || "–")}</td><td class="admin-wrap">${esc(e.message)}</td></tr>`).join("")}</tbody>
      </table>
    </div>${more}` : "";
  $("uploadResult").innerHTML = `<div class="admin-summary">${summary}</div>${table}`;
}

async function send(dryRun) {
  if (busy) return;
  const msg = $("uploadMsg");
  const file = $("uploadFile").files[0];
  if (!file) {
    msg.textContent = "Vyberte soubor CSV nebo JSON.";
    return;
  }
  if (file.size > MAX_MB * 1024 * 1024) {
    msg.textContent = `Soubor je větší než ${MAX_MB} MB.`;
    return;
  }
  const form = new FormData();
  form.append("file", file, file.name);
  form.append("dry_run", dryRun ? "true" : "false");
  busy = true;
  $("btnCheck").disabled = $("btnUpload").disabled = true;
  msg.textContent = dryRun ? "Kontroluji soubor…" : "Nahrávám a přepočítávám statistiky…";
  try {
    const res = await upload(`/api/admin/games/${encodeURIComponent(game.slug)}/import`, form);
    renderResult(res);
    if (dryRun) {
      msg.textContent = res.error_count
        ? "Kontrola hotová – soubor obsahuje chyby, chybné řádky se při nahrání přeskočí."
        : "Kontrola hotová – soubor je v pořádku.";
    } else {
      msg.textContent = res.inserted
        ? `Uloženo ${fmtInt(res.inserted)} nových tahů.${res.recomputed ? " Statistiky jsou přepočítané." : " Přepočet statistik selhal, zkuste „Přepočítat statistiky“."}`
        : "Žádné nové tahy k uložení.";
      onChanged(res.draws_count);
    }
  } catch (err) {
    msg.textContent = err instanceof ApiError && err.status === 413
      ? `Soubor je příliš velký (max. ${MAX_MB} MB).` : err.message;
  } finally {
    busy = false;
    $("btnCheck").disabled = $("btnUpload").disabled = false;
  }
}

export function initUpload(changed) {
  onChanged = changed;
  $("btnCheck").addEventListener("click", () => send(true));
  $("btnUpload").addEventListener("click", () => send(false));
  $("uploadFile").addEventListener("change", () => {
    $("uploadMsg").textContent = "";
    $("uploadResult").innerHTML = "";
  });
}
