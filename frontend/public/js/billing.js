// Ceník se souhlasy povinnými před platbou (obchodní podmínky + vzdání se práva na odstoupení, § 1837 písm. l) OZ).
import { odesli } from "./api.js";
import { otevriPrihlaseni } from "./auth.js";

const PLANS = [
  { id: "weekly", name: "Týdenní přístup", price: "78 Kč", per: "/ 7 dní", note: "Jednorázová platba, bez automatického obnovení" },
  { id: "monthly", name: "Měsíční předplatné", price: "270 Kč", per: "/ měsíc", note: "Obnovuje se každý měsíc, kdykoli zrušitelné", featured: true },
  { id: "quarterly", name: "Čtvrtletní předplatné", price: "690 Kč", per: "/ 3 měsíce", note: "Obnovuje se každé 3 měsíce, kdykoli zrušitelné" },
];

/** HTML ceníku s tarify a povinnými souhlasy. */
export function htmlCeniku(me) {
  const plans = PLANS.map((p) => `
    <div class="plan-card${p.featured ? " featured" : ""}">
      <div>
        <div class="plan-name">${p.name}</div>
        <div class="plan-price">${p.price} <small>${p.per}</small></div>
        <div class="plan-note">${p.note}</div>
      </div>
      <button type="button" class="${p.featured ? "" : "btn-outline"}" data-plan="${p.id}">Objednat</button>
    </div>`).join("");
  const verifyNote = me && !me.verified
    ? `<p class="warn-msg">Před objednávkou potvrďte e-mail (odkaz jsme poslali při registraci, znovu ho pošlete v sekci Účet).</p>`
    : "";
  return `
    <div class="paywall-box">
      <h2>🔒 Podrobné statistiky jsou pro předplatitele</h2>
      <p>Tabulka všech čísel (okna, mezery, trend), přechody mezi tahy, dvojice a trojice s korekcí na
        mnohonásobné testování, srovnání časů tahů a zpětný test jednoduchých pravidel proti náhodě.
        Nic z toho nezvyšuje šanci na výhru – jde o popis historických dat.</p>
      <div class="pricing-grid">${plans}</div>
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
export function navazCenik(root, me) {
  root.querySelectorAll("[data-plan]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const msg = root.querySelector("#checkoutMsg");
      if (!me) {
        otevriPrihlaseni("Pro objednávku se nejprve přihlaste nebo zaregistrujte.");
        return;
      }
      const accept = root.querySelector("#consentTerms").checked;
      const waive = root.querySelector("#consentWaiver").checked;
      if (!accept || !waive) {
        msg.textContent = "Pro objednávku je potřeba zaškrtnout oba souhlasy.";
        return;
      }
      msg.textContent = "Přesměrovávám na platební bránu…";
      try {
        const { url } = await odesli("/api/billing/checkout", { plan: btn.dataset.plan, accept_terms: accept, waive_withdrawal: waive });
        location.assign(url);
      } catch (err) {
        msg.textContent = err.message;
      }
    });
  });
}
