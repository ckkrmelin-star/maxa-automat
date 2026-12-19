// Moje sady: seznam uložených rozpisů se souhrnem a detail s vyhodnocením proti tahům po uložení.
import { ChybaApi, nacti, smaz } from "./api.js";
import { htmlUpozorneni } from "./generator-vysledek.js";
import { BARVY_OSUDI, htmlTahuOsudi, kulicka, radek } from "./render/common.js";
import { $, escapuj, formatujCele, formatujCislo, formatujDatumCas, popisekCasuTahu, zobraz } from "./util.js";

const stav = { hry: new Map(), sady: [] };

/** Vybraná čísla sady po osudích. */
function htmlCisel(sada) {
  const hra = stav.hry.get(sada.hra);
  const pools = hra ? hra.pools : Object.keys(sada.cisla).map((name) => ({ name }));
  return `<div class="balls-row">${pools.filter((p) => sada.cisla[p.name]).map((p, i) => sada.cisla[p.name]
    .map((n) => kulicka(n, `${BARVY_OSUDI[i] ?? "gold"} mini`)).join("")).join(`<span class="ball-sep">+</span>`)}</div>`;
}

/** Souhrn vyhodnocení jedné sady. */
function htmlSouhrnu(s, cilovy) {
  if (!s || !s.tahu) return `<span class="muted">Čeká na další tah${cilovy ? "" : " (cílový tah ještě neproběhl)"}.</span>`;
  return `Tahů po uložení: <strong>${formatujCele(s.tahu)}</strong> · průměr zásahů ${formatujCislo(s.prumer_zasahu, 2)}
    (náhoda ${formatujCislo(s.nahoda_prumer, 2)}) · nejvíce ${formatujCele(s.max_zasahu)} · sázek se všemi čísly
    ${formatujCele(s.plne_shody)}`;
}

/** Řádek seznamu sad. */
function htmlSady(sada) {
  const hra = stav.hry.get(sada.hra);
  return `<div class="gen-set">
    <div class="gen-set-head">
      <span><span class="gen-set-name">${escapuj(sada.nazev)}</span>
        <span class="muted small"> · ${escapuj(hra ? hra.name : sada.hra)} · ${escapuj(sada.metoda_nazev)}
        · uloženo ${formatujDatumCas(sada.created_at)}${sada.pocet_sazek ? ` · ${formatujCele(sada.pocet_sazek)} sázek` : ""}</span></span>
      <span class="gen-actions">
        <button type="button" class="btn-outline gen-small-btn" data-detail="${escapuj(sada.id)}">Vyhodnocení</button>
        <button type="button" class="btn-danger gen-small-btn" data-smazat="${escapuj(sada.id)}">Smazat</button>
      </span>
    </div>
    ${htmlCisel(sada)}
    <p class="card-note">${htmlSouhrnu(sada.souhrn, sada.cilovy_tah)}</p>
  </div>`;
}

/** Řádek jednoho tahu v detailu: tažená čísla, zásahy výběru a výsledky sázek. */
function htmlTahu(hra, t) {
  const zasahy = Object.entries(t.zasahy).map(([pool, vals]) => {
    const label = hra.pools.find((p) => p.name === pool)?.label || pool;
    return `${escapuj(label)}: <span class="gen-hit">${vals.length ? escapuj(vals.join(", ")) : "–"}</span>`;
  }).join(" · ");
  const rozdeleni = t.rozdeleni.map((r) => `<span class="chip">shoda ${escapuj(r.shoda)}: ${formatujCele(r.sazek)}×</span>`).join("");
  return `<tr>
    <td>${formatujDatumCas(t.drawn_at)}${t.slot ? ` · ${escapuj(popisekCasuTahu(t.slot))}` : ""}</td>
    <td>${htmlTahuOsudi(hra, t.numbers)}</td>
    <td class="gen-wrap">${zasahy}</td>
    <td>${formatujCele(t.plne_shody)}</td>
    <td class="gen-wrap">${rozdeleni || "–"}</td>
  </tr>`;
}

/** Detail sady: parametry, rozpis a vyhodnocení po tazích. */
function htmlDetailu(d) {
  const hra = stav.hry.get(d.hra);
  const vyh = d.vyhodnoceni;
  const rozpis = d.rozpis
    ? `${escapuj(d.rozpis.typ)} · ${escapuj(d.rozpis.rezim)} · ${formatujCele(d.pocet_sazek)} sázek` : "bez rozpisu";
  const sazky = d.sazky.slice(0, 100).map((s, i) => `<div class="gen-group">
      <div class="gen-group-head"><span>#${i + 1} · ${escapuj(s.druh)}</span></div>
      <div class="balls-row">${s.cisla.map((n) => kulicka(n, "mini")).join("")}${Object.values(s.doplnkova || {})
        .map((v) => `<span class="ball-sep">+</span>${v.map((n) => kulicka(n, "gold mini")).join("")}`).join("")}</div>
    </div>`).join("");
  const radky = vyh.tahy.map((t) => htmlTahu(hra, t)).join("");
  return `
    ${htmlUpozorneni(d.upozorneni)}
    ${radek("Loterie", escapuj(d.hra_nazev))}
    ${radek("Metoda", escapuj(d.metoda_nazev))}
    ${radek("Rozpis", rozpis)}
    ${radek("Uloženo", `${formatujDatumCas(d.created_at)} <span class="stat-sub">po tahu ${formatujDatumCas(d.po_tahu)}</span>`)}
    ${radek("Cílový tah", vyh.cilovy_tah ? formatujDatumCas(vyh.cilovy_tah.drawn_at) : "zatím neproběhl")}
    ${htmlCisel(d)}
    <p class="card-note">${htmlSouhrnu(vyh.souhrn, vyh.cilovy_tah)}</p>
    ${radky ? `<div class="table-wrap"><table><thead><tr><th>Tah</th><th>Tažená čísla</th><th>Zásahy výběru</th>
      <th>Sázky se všemi čísly</th><th>Shody sázek</th></tr></thead><tbody>${radky}</tbody></table></div>` : ""}
    ${sazky ? `<details class="gen-details"><summary>Sázky rozpisu</summary><div class="gen-groups">${sazky}</div></details>` : ""}`;
}

/** Načte a zobrazí detail sady. */
async function otevriDetail(id) {
  const box = $("detail");
  zobraz($("detailCard"), true);
  box.innerHTML = `<p class="card-note">Načítám…</p>`;
  try {
    const d = await nacti(`/api/sady/${encodeURIComponent(id)}`);
    $("detailKicker").textContent = d.nazev;
    box.innerHTML = htmlDetailu(d);
    $("detailCard").scrollIntoView({ behavior: "smooth" });
  } catch (err) {
    box.innerHTML = `<p class="card-note">${escapuj(err.message)}</p>`;
  }
}

/** Načte seznam sad a vykreslí ho. */
async function nactiSady() {
  stav.sady = await nacti("/api/sady");
  $("sadyBadge").textContent = `${formatujCele(stav.sady.length)} sad`;
  const box = $("seznam");
  box.innerHTML = stav.sady.length
    ? stav.sady.map(htmlSady).join("")
    : `<p class="card-note">Zatím žádná uložená sada. <a href="/generator.html">Vytvořte rozpis</a> a uložte ho.</p>`;
  box.querySelectorAll("[data-detail]").forEach((b) => b.addEventListener("click", () => otevriDetail(b.dataset.detail)));
  box.querySelectorAll("[data-smazat]").forEach((b) => b.addEventListener("click", async () => {
    if (!confirm("Smazat tuto sadu?")) return;
    try {
      await smaz(`/api/sady/${encodeURIComponent(b.dataset.smazat)}`);
      zobraz($("detailCard"), false);
      await nactiSady();
    } catch (err) {
      alert(err.message);
    }
  }));
}

/** Ověří přihlášení a načte sady. */
async function hlavni() {
  let me;
  try {
    me = await nacti("/api/auth/me");
  } catch (err) {
    const box = $("denied");
    box.innerHTML = err instanceof ChybaApi && err.status === 401
      ? `Nejste přihlášeni. <a href="/">Přihlaste se na hlavní stránce</a> a vraťte se sem.`
      : escapuj(err.message);
    zobraz(box, true);
    $("sadyBadge").textContent = "Nepřihlášen";
    return;
  }
  $("sadyUser").textContent = me.email;
  $("sadyUser").classList.remove("pill-anon");
  zobraz($("sadyApp"), true);
  $("btnTiskSady").addEventListener("click", () => window.print());
  try {
    (await nacti("/api/games")).forEach((g) => stav.hry.set(g.slug, g));
    await nactiSady();
  } catch (err) {
    $("seznam").innerHTML = `<p class="card-note">${escapuj(err.message)}</p>`;
  }
}

hlavni();
