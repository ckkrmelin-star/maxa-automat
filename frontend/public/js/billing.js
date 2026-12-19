// Ceník hry a balíčku „Všechny loterie“ se souhlasy povinnými před platbou
// (obchodní podmínky + vzdání se práva na odstoupení, § 1837 písm. l) OZ). Ceny zadává správce v administraci.
import { nacti, odesli } from "./api.js";
import { otevriPrihlaseni } from "./auth.js";
import { escapuj, formatujCele } from "./util.js";

const BALICEK = "vse";
const OBDOBI = { weekly: "/ 7 dní", monthly: "/ měsíc", quarterly: "/ 3 měsíce" };
const POZNAMKY = {
  weekly: "Jednorázová platba, bez automatického obnovení",
  monthly: "Obnovuje se každý měsíc, kdykoli zrušitelné",
  quarterly: "Obnovuje se každé 3 měsíce, kdykoli zrušitelné",
};

/** Slug hry z objektu hry nebo řetězce. */
function slugHry(hra) {
  return typeof hra === "string" ? hra : (hra && hra.slug) || "";
}

/** Načte ceník hry (ceny hry + balíčku); při chybě vrátí prázdný ceník. */
export async function nactiCenik(hra) {
  const slug = slugHry(hra);
  try {
    return await nacti(`/api/billing/prices?product=${encodeURIComponent(slug)}`);
  } catch (err) {
    console.warn(err);
    return { product: slug, prices: [] };
  }
}

/** Karta jednoho tarifu. */
function htmlTarifu(cena, featured) {
  return `
    <div class="plan-card${featured ? " featured" : ""}">
      <div>
        <div class="plan-name">${escapuj(cena.plan_label)}</div>
        <div class="plan-price">${formatujCele(cena.amount_czk)} Kč <small>${OBDOBI[cena.plan] || ""}</small></div>
        <div class="plan-note">${POZNAMKY[cena.plan] || ""}</div>
      </div>
      <button type="button" class="${featured ? "" : "btn-outline"}" data-product="${escapuj(cena.product)}"
        data-plan="${escapuj(cena.plan)}">Objednat</button>
    </div>`;
}

/** Skupina tarifů jednoho produktu s nadpisem. */
function htmlSkupiny(nazev, ceny, featured) {
  if (!ceny.length) return "";
  return `<p><strong>${escapuj(nazev)}</strong></p>
    <div class="pricing-grid">${ceny.map((c) => htmlTarifu(c, featured)).join("")}</div>`;
}

/** HTML ceníku: tarify hry, balíček všech loterií (zvýrazněný) a povinné souhlasy. */
export function htmlCeniku(ja, hra, cenik) {
  const slug = slugHry(hra);
  const ceny = (cenik && cenik.prices) || [];
  const hry = ceny.filter((c) => c.product !== BALICEK);
  const balicek = ceny.filter((c) => c.product === BALICEK);
  const nazevHry = (hra && hra.name) || (hry[0] && hry[0].product_name) || slug;
  const intro = `
      <h2>🔒 Podrobné statistiky jsou pro předplatitele</h2>
      <p>Tabulka všech čísel (okna, mezery, trend), přechody mezi tahy, dvojice a trojice s korekcí na
        mnohonásobné testování, srovnání časů tahů a zpětný test jednoduchých pravidel proti náhodě.
        Nic z toho nezvyšuje šanci na výhru – jde o popis historických dat.</p>`;
  if (!ceny.length) {
    return `<div class="paywall-box">${intro}<p>Předplatné pro tuto loterii zatím není v nabídce.</p></div>`;
  }
  const verifyNote = ja && !ja.verified
    ? `<p class="warn-msg">Před objednávkou potvrďte e-mail (odkaz jsme poslali při registraci, znovu ho pošlete v sekci Účet).</p>`
    : "";
  return `
    <div class="paywall-box">
      ${intro}
      ${htmlSkupiny(nazevHry, hry, false)}
      ${htmlSkupiny(balicek[0] ? `${balicek[0].product_name} – přístup ke všem hrám` : "", balicek, true)}
      <div class="consents">
        <label><input type="checkbox" id="consentTerms" />
          Souhlasím s <a href="/metodika.html#vop" target="_blank" rel="noopener">obchodními podmínkami</a>
          a beru na vědomí <a href="/metodika.html#gdpr" target="_blank" rel="noopener">zpracování osobních údajů</a>.</label>
        <label><input type="checkbox" id="consentWaiver" />
          Výslovně žádám o zpřístupnění obsahu ihned po zaplacení, tedy před uplynutím 14denní lhůty pro
          odstoupení, a beru na vědomí, že tím ztrácím právo od smlouvy odstoupit.</label>
        <p class="small">Ceny jsou konečné. Platbu zpracovává Stripe. Potvrzení objednávky přijde e-mailem.</p>
      </div>
      ${verifyNote}
      <div class="form-msg" id="checkoutMsg" role="alert"></div>
    </div>`;
}

/** Napojí tlačítka „Objednat“ na vytvoření objednávky a přesměrování k platbě. */
export function navazCenik(koren, ja, hra) {
  koren.querySelectorAll("[data-plan]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const msg = koren.querySelector("#checkoutMsg");
      if (!ja) {
        otevriPrihlaseni("Pro objednávku se nejprve přihlaste nebo zaregistrujte.");
        return;
      }
      const accept = koren.querySelector("#consentTerms").checked;
      const waive = koren.querySelector("#consentWaiver").checked;
      if (!accept || !waive) {
        msg.textContent = "Pro objednávku je potřeba zaškrtnout oba souhlasy.";
        return;
      }
      msg.textContent = "Přesměrovávám na platební bránu…";
      try {
        const { url } = await odesli("/api/billing/checkout", {
          product: btn.dataset.product || slugHry(hra), plan: btn.dataset.plan, accept_terms: accept, waive_withdrawal: waive,
        });
        location.assign(url);
      } catch (err) {
        msg.textContent = err.message;
      }
    });
  });
}
