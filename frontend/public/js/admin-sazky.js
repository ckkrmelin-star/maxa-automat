// Stránka Ceny sázek: cena jedné sázky podle loterie, typu sázky a velikosti skupiny/sloupce (0 = všechny).
import { ChybaApi, nacti, volejApi } from "./api.js";
import { $, escapuj, zobraz } from "./util.js";

/** Klíč ceny. */
const klic = (game, typ, size) => `${game}|${typ}|${size}`;

/** Skryje stránku a zobrazí důvod odepření přístupu. */
function odepriPristup(html) {
  const box = $("denied");
  box.innerHTML = html;
  zobraz(box, true);
  zobraz($("adminApp"), false);
  $("pricesBadge").textContent = "Bez přístupu";
  $("adminStatus").textContent = "Ceny sázek mohou upravovat jen správci.";
}

/** Řádek tabulky: loterie, typ sázky, velikost a pole ceny. */
function htmlRadku(hra, typ, size, ceny) {
  const cena = ceny.get(klic(hra.slug, typ.klic, size));
  const popisek = size === 0 ? "všechny velikosti" : (typ.nazvy_velikosti[size] || `${size} čísel`);
  return `<tr>
    <td>${escapuj(hra.name)}</td><td>${escapuj(typ.nazev)}</td><td>${escapuj(popisek)}</td>
    <td><input type="number" min="0.01" max="100000" step="0.01" class="modal-input admin-num"
      data-game="${escapuj(hra.slug)}" data-typ="${escapuj(typ.klic)}" data-size="${size}"
      aria-label="Cena ${escapuj(hra.name)} ${escapuj(typ.nazev)} ${escapuj(popisek)}" value="${cena ?? ""}" /></td>
  </tr>`;
}

/** Načte typy sázek a ceny a vykreslí tabulku. */
async function nactiCeny() {
  const data = await nacti("/api/admin/bet-prices");
  const ceny = new Map(data.ceny.map((c) => [klic(c.game, c.bet_type, c.size), c.amount_czk]));
  $("pricesHead").innerHTML = "<tr><th>Loterie</th><th>Typ sázky</th><th>Velikost</th><th>Cena (Kč)</th></tr>";
  $("pricesBody").innerHTML = data.hry.flatMap((hra) => hra.typy.flatMap((typ) => {
    const velikosti = typ.velikosti.length > 1 ? [0, ...typ.velikosti] : [0];
    return velikosti.map((size) => htmlRadku(hra, typ, size, ceny));
  })).join("");
  $("pricesBadge").textContent = `${data.ceny.length} cen`;
}

/** Uloží všechny vyplněné ceny (nahradí dosavadní). */
async function ulozCeny() {
  const msg = $("pricesMsg");
  const radky = [];
  for (const input of document.querySelectorAll("#pricesBody input[type=number]")) {
    const raw = input.value.trim();
    if (raw === "") continue;
    const amount = Number(raw);
    if (!Number.isFinite(amount) || amount <= 0) {
      msg.textContent = `Neplatná cena: ${input.getAttribute("aria-label")}.`;
      return;
    }
    radky.push({ game: input.dataset.game, bet_type: input.dataset.typ, size: Number(input.dataset.size), amount_czk: amount });
  }
  msg.textContent = "Ukládám…";
  $("btnSave").disabled = true;
  try {
    await volejApi("PUT", "/api/admin/bet-prices", radky);
    await nactiCeny();
    msg.textContent = `Uloženo (${radky.length} cen).`;
  } catch (err) {
    msg.textContent = err.message;
  } finally {
    $("btnSave").disabled = false;
  }
}

/** Ověří přihlášení správce a spustí stránku. */
async function hlavni() {
  let me;
  try {
    me = await nacti("/api/auth/me");
  } catch (err) {
    const why = err instanceof ChybaApi && err.status === 401
      ? `Nejste přihlášeni. <a href="/">Přihlaste se na hlavní stránce</a> účtem správce a vraťte se sem.`
      : `Nepodařilo se ověřit přihlášení: ${escapuj(err.message)}`;
    odepriPristup(why);
    return;
  }
  $("adminUser").textContent = me.email;
  if (!me.admin) {
    odepriPristup(`Tento účet nemá oprávnění správce (nebo nemá ověřený e-mail). <a href="/">Zpět na přehled</a>`);
    return;
  }
  $("adminUser").classList.remove("pill-anon");
  $("adminStatus").textContent = "Bez nastavené ceny se cena rozpisu neukazuje.";
  zobraz($("adminApp"), true);
  $("btnSave").addEventListener("click", ulozCeny);
  try {
    await nactiCeny();
  } catch (err) {
    $("pricesMsg").textContent = err.message;
  }
}

hlavni();
