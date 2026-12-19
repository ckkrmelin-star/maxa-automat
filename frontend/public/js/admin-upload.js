// Karta „Nahrát soubor“: zkušební kontrola, nahrání, souhrn výsledku a tabulka odmítnutých řádků.
import { ChybaApi, nahraj } from "./api.js";
import { $, escapuj, formatujCele } from "./util.js";

const MAX_MB = 20;
let game = null;
let onChanged = () => {};
let busy = false;

/** Nastaví hru pro nahrávání: odkaz na šablonu a hlavičku CSV. */
export function nastavHruNahravani(next) {
  game = next;
  $("templateLink").href = `/api/admin/template/${encodeURIComponent(game.slug)}.csv`;
  $("templateLink").setAttribute("download", `sablona-${game.slug}.csv`);
  $("csvHeader").textContent = ["drawn_at", "slot", "line", ...game.pools.map((p) => p.name)].join(",");
  $("uploadMsg").textContent = "";
  $("uploadResult").innerHTML = "";
}

/** Řádek „popisek – hodnota“ souhrnu. */
function radek(label, value) {
  return `<div class="stat-row"><span class="stat-label">${escapuj(label)}</span><span class="stat-val">${value}</span></div>`;
}

/** Vykreslí souhrn kontroly/nahrání a tabulku chybných řádků. */
function vykresliVysledek(res) {
  const errors = res.errors || [];
  const newRows = Math.max(0, res.valid - res.duplicates);
  const summary = [
    radek("Načteno řádků", formatujCele(res.parsed)),
    radek("Platných tahů", formatujCele(res.valid)),
    radek("Již uložených / duplicitních", formatujCele(res.duplicates)),
    res.dry_run ? radek("Bude nově uloženo", formatujCele(newRows)) : radek("Nově uloženo", formatujCele(res.inserted)),
    radek("Chybných řádků", res.error_count ? `<span class="admin-bad">${formatujCele(res.error_count)}</span>` : "0"),
    radek("Tahů v databázi", formatujCele(res.draws_count)),
  ].join("");
  const more = res.error_count > errors.length
    ? `<p class="warn-msg">Zobrazeno prvních ${errors.length} z ${formatujCele(res.error_count)} chyb.</p>` : "";
  const table = errors.length ? `
    <div class="table-wrap admin-errors">
      <table>
        <thead><tr><th>Řádek</th><th>Chyba</th></tr></thead>
        <tbody>${errors.map((e) => `<tr><td>${escapuj(e.row || "–")}</td><td class="admin-wrap">${escapuj(e.message)}</td></tr>`).join("")}</tbody>
      </table>
    </div>${more}` : "";
  $("uploadResult").innerHTML = `<div class="admin-summary">${summary}</div>${table}`;
}

/** Odešle soubor na kontrolu (dryRun) nebo k uložení. */
async function odesliSoubor(dryRun) {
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
    const res = await nahraj(`/api/admin/games/${encodeURIComponent(game.slug)}/import`, form);
    vykresliVysledek(res);
    if (dryRun) {
      msg.textContent = res.error_count
        ? "Kontrola hotová – soubor obsahuje chyby, chybné řádky se při nahrání přeskočí."
        : "Kontrola hotová – soubor je v pořádku.";
    } else {
      msg.textContent = res.inserted
        ? `Uloženo ${formatujCele(res.inserted)} nových tahů.${res.recomputed ? " Statistiky jsou přepočítané." : " Přepočet statistik selhal, zkuste „Přepočítat statistiky“."}`
        : "Žádné nové tahy k uložení.";
      onChanged(res.draws_count);
    }
  } catch (err) {
    msg.textContent = err instanceof ChybaApi && err.status === 413
      ? `Soubor je příliš velký (max. ${MAX_MB} MB).` : err.message;
  } finally {
    busy = false;
    $("btnCheck").disabled = $("btnUpload").disabled = false;
  }
}

/** Napojí tlačítka karty nahrávání. */
export function inicializujNahravani(changed) {
  onChanged = changed;
  $("btnCheck").addEventListener("click", () => odesliSoubor(true));
  $("btnUpload").addEventListener("click", () => odesliSoubor(false));
  $("uploadFile").addEventListener("change", () => {
    $("uploadMsg").textContent = "";
    $("uploadResult").innerHTML = "";
  });
}
