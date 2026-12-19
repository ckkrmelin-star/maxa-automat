// Stránka Ceník: tabulka produktů (hry + „Všechny loterie“) × tarify, uložení se synchronizací do Stripe.
import { ChybaApi, nacti, volejApi } from "./api.js";
import { $, escapuj, zobraz } from "./util.js";

const state = { products: [], plans: [], prices: new Map() };

/** Klíč buňky tabulky. */
const klic = (product, plan) => `${product}|${plan}`;

/** Skryje stránku a zobrazí důvod odepření přístupu. */
function odepriPristup(html) {
  const box = $("denied");
  box.innerHTML = html;
  zobraz(box, true);
  zobraz($("adminApp"), false);
  $("stripeBadge").textContent = "Bez přístupu";
  $("adminStatus").textContent = "Ceník mohou upravovat jen správci.";
}

/** Buňka s částkou a přepínačem „v nabídce“. */
function htmlBunky(product, plan) {
  const cena = state.prices.get(klic(product, plan));
  const id = `cena-${product}-${plan}`;
  return `<td>
    <input type="number" min="1" max="1000000" step="1" class="modal-input admin-num" id="${escapuj(id)}"
      data-product="${escapuj(product)}" data-plan="${escapuj(plan)}" aria-label="Cena ${escapuj(product)} ${escapuj(plan)}"
      value="${cena ? cena.amount_czk : ""}" />
    <label class="admin-check small"><input type="checkbox" data-active-for="${escapuj(id)}"
      ${!cena || cena.active ? "checked" : ""} /> v nabídce</label>
  </td>`;
}

/** Vykreslí tabulku ceníku. */
function vykresliTabulku() {
  $("pricesHead").innerHTML = `<tr><th>Produkt</th>${state.plans.map((p) => `<th>${escapuj(p.label)}</th>`).join("")}
    <th>Výsledek uložení</th></tr>`;
  $("pricesBody").innerHTML = state.products.map((p) => `
    <tr>
      <td class="admin-wrap"><strong>${escapuj(p.name)}</strong></td>
      ${state.plans.map((pl) => htmlBunky(p.product, pl.plan)).join("")}
      <td class="admin-wrap small" data-result="${escapuj(p.product)}"></td>
    </tr>`).join("");
}

/** Načte ceník z API. */
async function nactiCeny() {
  const data = await nacti("/api/admin/prices");
  state.products = data.products;
  state.plans = data.plans;
  state.prices = new Map(data.prices.map((c) => [klic(c.product, c.plan), c]));
  $("stripeBadge").textContent = data.stripe ? "Stripe připojen" : "Bez Stripe klíče";
  vykresliTabulku();
}

/** Posbírá vyplněné buňky (a dříve uložené ceny, jejichž pole se vymazalo → stažení z nabídky). */
function sesbirejZmeny() {
  const zmeny = [];
  document.querySelectorAll("#pricesBody input[type=number]").forEach((input) => {
    const { product, plan } = input.dataset;
    const active = document.querySelector(`[data-active-for="${input.id}"]`).checked;
    const ulozena = state.prices.get(klic(product, plan));
    const raw = input.value.trim();
    if (raw === "") {
      if (ulozena && ulozena.active) zmeny.push({ product, plan, amount_czk: ulozena.amount_czk, active: false });
      return;
    }
    const amount = Number(raw);
    if (!Number.isInteger(amount) || amount < 1) throw new Error(`Neplatná cena u ${product} / ${plan}.`);
    zmeny.push({ product, plan, amount_czk: amount, active });
  });
  return zmeny;
}

/** Uloží ceny a vypíše výsledek synchronizace se Stripe po řádcích. */
async function ulozCeny() {
  const msg = $("pricesMsg");
  let zmeny;
  try {
    zmeny = sesbirejZmeny();
  } catch (err) {
    msg.textContent = err.message;
    return;
  }
  msg.textContent = "Ukládám…";
  $("btnSave").disabled = true;
  try {
    const { results } = await volejApi("PUT", "/api/admin/prices", zmeny);
    await nactiCeny();
    const popisky = new Map(state.plans.map((p) => [p.plan, p.label]));
    const poProduktu = new Map();
    results.forEach((r) => {
      const radek = `<div class="${r.ok ? "" : "admin-bad"}">${escapuj(popisky.get(r.plan) || r.plan)}: ${escapuj(r.stripe)}</div>`;
      poProduktu.set(r.product, (poProduktu.get(r.product) || "") + radek);
    });
    poProduktu.forEach((html, product) => {
      const cell = document.querySelector(`[data-result="${CSS.escape(product)}"]`);
      if (cell) cell.innerHTML = html;
    });
    const chyby = results.filter((r) => !r.ok).length;
    msg.textContent = chyby ? `Uloženo s chybami (${chyby}), viz sloupec Výsledek.` : `Uloženo (${results.length} cen).`;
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
  $("adminStatus").textContent = "Bez nastavené ceny se tarif neprodává.";
  zobraz($("adminApp"), true);
  $("btnSave").addEventListener("click", ulozCeny);
  try {
    await nactiCeny();
  } catch (err) {
    $("pricesMsg").textContent = err.message;
  }
}

hlavni();
