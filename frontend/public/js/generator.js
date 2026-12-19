// Rozpis čísel podle zvolené metody: výběr loterie, metody a parametrů, výběr čísel se zpětným testem.
// Rozpis do sázek, export a uložení sady řeší generator-rozpis.js, vykreslení výsledku generator-vysledek.js.
import { ChybaApi, nacti, odesli } from "./api.js";
import { inicializujRozpis, pripravRozpis } from "./generator-rozpis.js";
import { htmlVyberu } from "./generator-vysledek.js";
import { $, escapuj, popisekCasuTahu, zobraz } from "./util.js";

const stav = { me: null, hry: [], hra: null, data: null, vyber: null, zadani: null, rozpis: null };

/** Skryje aplikaci a zobrazí důvod odepření přístupu. */
function odepri(html, badge) {
  const box = $("denied");
  box.innerHTML = html;
  zobraz(box, true);
  zobraz($("genApp"), false);
  $("genBadge").textContent = badge;
  $("genStatus").textContent = "Rozpis je dostupný přihlášeným předplatitelům dané loterie.";
}

/** Vstupní pole jednoho parametru metody podle schématu. */
function htmlParametru(p, hodnota) {
  const id = `param-${p.nazev}`;
  const popisek = escapuj(p.popisek);
  if (p.typ === "bool") {
    return `<label class="gen-field gen-field-check"><input type="checkbox" id="${escapuj(id)}" data-param="${escapuj(p.nazev)}"
      data-typ="bool" ${hodnota ? "checked" : ""} /> ${popisek}</label>`;
  }
  if (p.typ === "vyber") {
    const opts = p.moznosti.map((m) => `<option value="${escapuj(m)}"${m === hodnota ? " selected" : ""}>${escapuj(m)}</option>`);
    return `<label class="gen-field">${popisek}<select class="modal-input" id="${escapuj(id)}" data-param="${escapuj(p.nazev)}"
      data-typ="vyber">${opts.join("")}</select></label>`;
  }
  const meze = `${p.min != null ? ` min="${escapuj(p.min)}"` : ""}${p.max != null ? ` max="${escapuj(p.max)}"` : ""}`;
  return `<label class="gen-field">${popisek}<input type="number" class="modal-input" id="${escapuj(id)}"
    data-param="${escapuj(p.nazev)}" data-typ="${escapuj(p.typ)}" step="${p.typ === "int" ? "1" : "any"}"${meze}
    value="${escapuj(hodnota)}" /></label>`;
}

/** Aktuálně zvolená metoda z popisu metod. */
function zvolenaMetoda() {
  return stav.data.metody.find((m) => m.klic === $("metoda").value) || stav.data.metody[0];
}

/** Vykreslí parametry zvolené metody s výchozími hodnotami z konfigurace karty. */
function vykresliParametry() {
  const m = zvolenaMetoda();
  $("metodaPopis").textContent = m ? m.popis : "";
  $("params").innerHTML = m ? m.schema.map((p) => htmlParametru(p, m.vychozi[p.nazev])).join("") : "";
  if (m) $("pocet").min = String(Math.max(m.min_pocet, stav.data.pocet.min));
}

/** Nastaví číselné pole podle mezí {min, max, vychozi}. */
function nastavPole(input, meze) {
  input.min = String(meze.min);
  input.max = String(meze.max);
  input.value = String(meze.vychozi);
}

/** Vyplní formulář metody pro načtenou loterii. */
function vykresliFormular() {
  const d = stav.data;
  $("metoda").innerHTML = d.metody.map((m) => `<option value="${escapuj(m.klic)}">${escapuj(m.nazev)}</option>`).join("");
  nastavPole($("pocet"), d.pocet);
  nastavPole($("okno"), d.okno);
  nastavPole($("kroky"), d.kroky);
  zobraz($("casTahuField"), d.casy_tahu.length > 0);
  $("casTahu").innerHTML = `<option value="">Všechny tahy</option>${d.casy_tahu
    .map((s) => `<option value="${escapuj(s)}">Jen ${escapuj(popisekCasuTahu(s))}</option>`).join("")}`;
  $("doplnkova").innerHTML = d.doplnkova.map((p) => `<label class="gen-field">Počet – ${escapuj(p.label)}
    <input type="number" class="modal-input" data-pool="${escapuj(p.name)}" min="${escapuj(p.min)}" max="${escapuj(p.max)}"
      step="1" value="${escapuj(p.vychozi)}" /></label>`).join("");
  vykresliParametry();
}

/** Vykreslí záložky loterií, ke kterým má uživatel přístup. */
function vykresliZalozky() {
  $("gameTabs").innerHTML = stav.hry.map((g) => `
    <button type="button" class="regime-btn${g.slug === stav.hra.slug ? " active" : ""}" data-game="${escapuj(g.slug)}">
      ${escapuj(g.name)}</button>`).join("");
  $("gameTabs").querySelectorAll("[data-game]").forEach((btn) => {
    btn.addEventListener("click", () => vyberHru(btn.dataset.game));
  });
}

/** Přepne loterii a načte její metody, parametry a typy sázek. */
async function vyberHru(slug) {
  stav.hra = stav.hry.find((g) => g.slug === slug) || stav.hry[0];
  localStorage.setItem("hra", stav.hra.slug);
  const url = new URL(location.href);
  url.searchParams.set("hra", stav.hra.slug);
  history.replaceState(null, "", url);
  vykresliZalozky();
  stav.vyber = null;
  stav.rozpis = null;
  zobraz($("vyberCard"), false);
  zobraz($("rozpisCard"), false);
  $("vyberMsg").textContent = "Načítám metody…";
  try {
    stav.data = await nacti(`/api/generator/${encodeURIComponent(stav.hra.slug)}/metody`);
  } catch (err) {
    $("vyberMsg").textContent = err.message;
    return;
  }
  $("gameMeta").textContent = `${stav.hra.name} · ${stav.hra.pools.map((p) => `${p.drawn} z ${p.size}`).join(" + ")}`;
  $("vyberMsg").textContent = stav.data.metody.length ? "" : "Pro tuto loterii zatím není žádná metoda.";
  vykresliFormular();
}

/** Posbírá hodnoty parametrů metody z formuláře. */
function sesbirejParametry() {
  const out = {};
  $("params").querySelectorAll("[data-param]").forEach((el) => {
    const typ = el.dataset.typ;
    if (typ === "bool") out[el.dataset.param] = el.checked;
    else if (typ === "vyber") out[el.dataset.param] = el.value;
    else out[el.dataset.param] = Number(el.value);
  });
  return out;
}

/** Odešle výběr a vykreslí vybraná čísla, zpětný test a rozbor. */
async function vyberCisla(event) {
  event.preventDefault();
  const pocty = {};
  $("doplnkova").querySelectorAll("[data-pool]").forEach((el) => { pocty[el.dataset.pool] = Number(el.value); });
  const zadani = {
    metoda: $("metoda").value, parametry: sesbirejParametry(), pocet: Number($("pocet").value),
    okno: Number($("okno").value), kroky: Number($("kroky").value), cas_tahu: $("casTahu").value || null, pocty,
  };
  const msg = $("vyberMsg");
  msg.textContent = "Počítám výběr a zpětný test…";
  $("btnVyber").disabled = true;
  try {
    stav.vyber = await odesli(`/api/generator/${encodeURIComponent(stav.hra.slug)}/vyber`, zadani);
    stav.zadani = zadani;
    stav.rozpis = null;
    msg.textContent = "";
    $("vyberKicker").textContent = `${stav.hra.name} · ${stav.vyber.metoda.nazev}`;
    $("vyberBody").innerHTML = htmlVyberu(stav.vyber, stav.hra);
    zobraz($("vyberCard"), true);
    pripravRozpis();
  } catch (err) {
    msg.textContent = err instanceof ChybaApi && err.status === 429 ? "Příliš mnoho výpočtů, zkuste to za chvíli." : err.message;
  } finally {
    $("btnVyber").disabled = false;
  }
}

/** Ověří přihlášení a přístup, načte loterie a spustí stránku. */
async function hlavni() {
  try {
    stav.me = await nacti("/api/auth/me");
  } catch (err) {
    const why = err instanceof ChybaApi && err.status === 401
      ? `Nejste přihlášeni. <a href="/">Přihlaste se na hlavní stránce</a> a vraťte se sem.`
      : `Nepodařilo se ověřit přihlášení: ${escapuj(err.message)}`;
    odepri(why, "Nepřihlášen");
    return;
  }
  $("genUser").textContent = stav.me.email;
  $("genUser").classList.remove("pill-anon");
  const pristup = stav.me.pristup || [];
  if (!pristup.length) {
    odepri(`Rozpis čísel je součástí předplatného loterie. <a href="/">Ceník najdete na přehledu loterie</a>.`, "Bez předplatného");
    return;
  }
  try {
    stav.hry = (await nacti("/api/games")).filter((g) => pristup.includes(g.slug));
  } catch (err) {
    odepri(escapuj(err.message), "Chyba");
    return;
  }
  $("genBadge").textContent = `${stav.hry.length} ${stav.hry.length === 1 ? "loterie" : "loterií"}`;
  $("genStatus").textContent = "Zvolte loterii, metodu a počet čísel; výsledek vždy doprovází zpětný test proti náhodě.";
  zobraz($("genApp"), true);
  $("metoda").addEventListener("change", vykresliParametry);
  $("methodForm").addEventListener("submit", vyberCisla);
  inicializujRozpis(stav);
  const chtena = new URLSearchParams(location.search).get("hra") || localStorage.getItem("hra");
  await vyberHru(stav.hry.some((g) => g.slug === chtena) ? chtena : stav.hry[0].slug);
}

hlavni();
