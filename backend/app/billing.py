"""Napojení na Stripe: objednávka (checkout), zákaznický portál, výmaz zákazníka a události webhooku.

Produkt = jedna loterie (slug hry) nebo balíček 'vse'. Tarify (ceny v tabulce prices, viz app.ceny):
  weekly    jednorázová platba, dává APP_WEEKLY_PASS_DAYS dní přístupu, bez obnovy (sčítá se per produkt)
  monthly   opakované předplatné
  quarterly opakované předplatné
Produkt a tarif se odvozují z ceny Stripe (položka objednávky / předplatného), ne z metadat: ta
Stripe při změně tarifu v zákaznickém portálu nemění. Neznámá cena nedá žádný přístup.

Webhook je idempotentní: ID každé zpracované události (a každé uplatněné jednorázové objednávky)
se uloží do stripe_events v téže transakci jako její účinek; opakované doručení nic nezmění.
Řádek uživatele se při zpracování zamyká (SELECT … FOR UPDATE), takže souběžné události, objednávka
a výmaz účtu jednoho uživatele proběhnou postupně.
"""
import logging
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import partial

import stripe
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app import stripe_api
from app.ceny import BALICEK, PLANS, najdi_cenu, nazev_produktu, produkty, stripe_cena
from app.config import Nastaveni
from app.db import ted_utc
from app.mailer import mail_o_nakupu
from app.models import Price, StripeEvent, Subscription, User

log = logging.getLogger(__name__)
GRACE = timedelta(days=1)  # Stripe obnovu opakuje; během opakování přístup neodřízneme
Akce = Callable[[], None]  # odložená akce (mail) po potvrzení transakce


def zamkni_uzivatele(db: Session, user_id: int) -> User | None:
    """Načte uživatele znovu se zámkem řádku do konce transakce (None = mezitím smazán)."""
    return db.scalars(select(User).where(User.id == user_id).with_for_update()
                      .execution_options(populate_existing=True)).first()


def _zajisti_zakaznika(db: Session, klient: stripe.StripeClient, user: User) -> str:
    """ID zákazníka ve Stripe; při první objednávce ho založí."""
    if not user.stripe_customer_id:
        customer = klient.v1.customers.create(params={"email": user.email, "metadata": {"user_id": str(user.id)}})
        user.stripe_customer_id = customer.id
        db.commit()
    return user.stripe_customer_id


def vytvor_objednavku(db: Session, settings: Nastaveni, user: User, product: str, plan: str) -> str:
    """Vrátí URL platební stránky Stripe Checkout. Souhlasy už ověřil volající."""
    if product not in produkty():
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Neznámý produkt.")
    spec = PLANS.get(plan)
    if spec is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Neznámý tarif.")
    row = najdi_cenu(db, product, plan)
    if row is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Tento tarif není v nabídce.")
    # Zámek: souběžný výmaz účtu počká, než objednávka vznikne (a pak ji zruší), nebo naopak
    # objednávka po výmazu uživatele nenajde.
    user = zamkni_uzivatele(db, user.id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Přihlaste se prosím.")
    if _ma_obnovovane(user, product):  # týdenní přístup by obnova předplatného stejně přepsala
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Toto předplatné už máte. Změnit ho můžete v sekci Účet → Spravovat předplatné.")
    klient = stripe_api.klient_z_nastaveni(settings)
    price = stripe_cena(db, klient, row)
    waiver_at = ted_utc().isoformat(timespec="seconds")
    metadata = {"user_id": str(user.id), "product": product, "plan": plan, "withdrawal_waiver_at": waiver_at}
    base = settings.public_base_url.rstrip("/") + ("/" if product == BALICEK else f"/?hra={product}")
    params = {
        "mode": spec["mode"],
        "customer": _zajisti_zakaznika(db, klient, user),
        "client_reference_id": str(user.id),
        "line_items": [{"price": price, "quantity": 1}],
        "metadata": metadata,
        "locale": "cs",
        "success_url": f"{base}#checkout=success",
        "cancel_url": f"{base}#checkout=cancel",
    }
    if spec["mode"] == "subscription":
        params["subscription_data"] = {"metadata": metadata}
    session = klient.v1.checkout.sessions.create(params=params)
    db.commit()
    return session.url


def _ma_obnovovane(user: User, product: str) -> bool:
    """Běží uživateli obnovované předplatné daného produktu?"""
    return any(s.product == product and s.stripe_subscription_id and s.status in ("active", "trialing", "past_due")
               for s in user.subscriptions)


def vytvor_portal(settings: Nastaveni, user: User) -> str:
    """URL zákaznického portálu Stripe pro správu předplatného."""
    klient = stripe_api.klient_z_nastaveni(settings)
    if not user.stripe_customer_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Žádné předplatné ke správě.")
    session = klient.v1.billing_portal.sessions.create(params={"customer": user.stripe_customer_id,
                                                               "return_url": settings.public_base_url})
    return session.url


def _chybi(exc: stripe.StripeError) -> bool:
    """Objekt ve Stripe neexistuje (např. zákazník už byl smazán)."""
    return isinstance(exc, stripe.InvalidRequestError) and exc.code == "resource_missing"


def zrus_zakaznika(settings: Nastaveni, customer_id: str) -> None:
    """Před výmazem účtu: zruší všechna předplatná zákazníka a otevřené objednávky, pak zákazníka smaže.

    Předplatná se berou ze Stripe (ne z databáze), takže se zruší i ta, o kterých databáze neví.
    Smazání zákazníka ve Stripe nemaže jeho faktury a platby (účetní doklady zůstávají ve Stripe).
    Chyba Stripe (stripe.StripeError) se propaguje: volající výmaz účtu odmítne.
    """
    klient = stripe_api.klient_z_nastaveni(settings)
    try:
        for sub in klient.v1.subscriptions.list(
                params={"customer": customer_id, "status": "all", "limit": 100}).auto_paging_iter():
            if sub.status not in ("canceled", "incomplete_expired"):
                klient.v1.subscriptions.cancel(sub.id)
        for session in klient.v1.checkout.sessions.list(
                params={"customer": customer_id, "status": "open", "limit": 100}).auto_paging_iter():
            klient.v1.checkout.sessions.expire(session.id)
        klient.v1.customers.delete(customer_id)
    except stripe.StripeError as exc:
        if not _chybi(exc):
            raise
        log.warning("zákazník %s už ve Stripe neexistuje", customer_id)


def _cas_z_razitka(value) -> datetime | None:
    """Unixové razítko Stripe -> naivní UTC čas (prázdná hodnota -> None)."""
    if not value:
        return None
    return datetime.fromtimestamp(int(value), UTC).replace(tzinfo=None)


def _konec_obdobi(sub: dict) -> datetime | None:
    """current_period_end se v novějších verzích API přesunul z předplatného do jeho položek."""
    end = sub.get("current_period_end")
    if not end:
        items = (sub.get("items") or {}).get("data") or []
        end = items[0].get("current_period_end") if items else None
    return _cas_z_razitka(end)


def _uzivatel_pro(db: Session, metadata: dict | None, customer: str | None) -> User | None:
    """Najde a zamkne uživatele podle zákazníka Stripe, jinak podle user_id v metadatech."""
    user_id = None
    if customer:
        user_id = db.scalar(select(User.id).where(User.stripe_customer_id == customer))
    uid = (metadata or {}).get("user_id")
    if user_id is None and uid and str(uid).isdigit():
        user_id = int(uid)
    return zamkni_uzivatele(db, user_id) if user_id is not None else None


def _plan_z_ceny(price: dict) -> str | None:
    """Tarif podle typu ceny: jednorázová = weekly, jinak podle intervalu opakování."""
    recurring = price.get("recurring")
    if not recurring:
        return "weekly"
    for plan, spec in PLANS.items():
        r = spec["recurring"]
        if r and r["interval"] == recurring.get("interval") and r["interval_count"] == recurring.get(
                "interval_count", 1):
            return plan
    return None


def produkt_z_ceny(db: Session, price: dict | None) -> tuple[str, str] | None:
    """(produkt, tarif) podle ceny Stripe, nebo None pro cenu, kterou neznáme.

    Nejdřív aktuální cena v tabulce prices; starší (deaktivovaná) cena, na které běží dřívější
    předplatná, se pozná podle Stripe Productu, který aplikace pro produkt založila.
    """
    if not price or not price.get("id"):
        return None
    row = db.scalars(select(Price).where(Price.stripe_price_id == price["id"])).first()
    if row is not None:
        return row.product, row.plan
    stripe_product = price.get("product")
    if isinstance(stripe_product, dict):
        stripe_product = stripe_product.get("id")
    if not stripe_product:
        return None
    product = db.scalar(select(Price.product).where(Price.stripe_product_id == stripe_product).limit(1))
    plan = _plan_z_ceny(price)
    return (product, plan) if product in produkty() and plan else None


def _ceny_objednavky(settings: Nastaveni, session_id: str) -> list[dict]:
    """Ceny položek objednávky (webhook je neobsahuje, načtou se ze Stripe)."""
    klient = stripe_api.klient_z_nastaveni(settings)
    polozky = klient.v1.checkout.sessions.line_items.list(session_id, params={"limit": 10})
    return [(p.to_dict().get("price") or {}) for p in polozky.data]


def _zaber(db: Session, klic: str, typ: str) -> bool:
    """Zapíše klíč do stripe_events; False, pokud už tam je (zpracováno dřív nebo souběžně)."""
    vlozeno = db.execute(pg_insert(StripeEvent).values(id=klic, type=typ[:64], processed_at=ted_utc())
                         .on_conflict_do_nothing().returning(StripeEvent.id)).first()
    return vlozeno is not None


def _radek_predplatneho(db: Session, user: User, product: str, plan: str) -> Subscription:
    """Řádek předplatného uživatele pro produkt; pokud chybí, založí ho."""
    for row in user.subscriptions:
        if row.product == product:
            return row
    row = Subscription(product=product, plan=plan, status="incomplete")
    user.subscriptions.append(row)
    db.flush()
    return row


def _po_dokonceni_objednavky(db: Session, settings: Nastaveni, obj: dict, now: datetime) -> list[Akce]:
    """Zaplacená objednávka: týdenní přístup prodlouží, předplatné aktivuje; vrátí potvrzovací mail."""
    if obj.get("mode") == "payment" and obj.get("payment_status") != "paid":
        return []  # asynchronní platba: přístup až po checkout.session.async_payment_succeeded
    urceni = [produkt_z_ceny(db, p) for p in _ceny_objednavky(settings, obj.get("id", ""))]
    if len(urceni) != 1 or urceni[0] is None:
        log.error("objednávka %s: neznámá cena, přístup se neuděluje", obj.get("id"))
        return []
    product, plan = urceni[0]
    meta = obj.get("metadata") or {}
    user = _uzivatel_pro(db, meta, obj.get("customer"))
    if user is None:
        log.error("objednávka %s: uživatel nenalezen", obj.get("id"))
        return []
    row = _radek_predplatneho(db, user, product, plan)
    row.plan = plan
    if meta.get("withdrawal_waiver_at"):
        row.withdrawal_waiver_at = datetime.fromisoformat(meta["withdrawal_waiver_at"])
    if obj.get("customer") and not user.stripe_customer_id:
        user.stripe_customer_id = obj["customer"]
    if obj.get("mode") == "payment":
        # Jedna objednávka = jeden týden, i kdyby přišla ve více událostech.
        if not _zaber(db, f"checkout:{obj.get('id')}", "weekly"):
            return []
        start = row.valid_until if row.je_aktivni(now) and row.valid_until else now
        row.valid_until = start + timedelta(days=settings.weekly_pass_days)
        row.status = "active"
    else:
        row.stripe_subscription_id = obj.get("subscription")
        row.status = "active"
        row.valid_until = max(row.valid_until or now, now + GRACE)  # upřesní události předplatného
    label = f"{PLANS.get(plan, {}).get('label', plan)} – {nazev_produktu(product)}"
    return [partial(mail_o_nakupu, settings, user.email, label, meta.get("withdrawal_waiver_at"))]


def _cena_predplatneho(obj: dict) -> dict | None:
    """Cena první položky předplatného z události."""
    items = (obj.get("items") or {}).get("data") or []
    return items[0].get("price") if items else None


def _po_zruseni_predplatneho(db: Session, obj: dict) -> None:
    """Zrušené předplatné: přístup končí koncem zaplaceného období (bez ohledu na cenu)."""
    row = db.scalars(select(Subscription).where(Subscription.stripe_subscription_id == obj.get("id"))).first()
    if row is None:
        log.warning("zrušené předplatné %s v databázi není", obj.get("id"))
        return
    zamkni_uzivatele(db, row.user_id)
    end = _konec_obdobi(obj)
    row.status = "canceled"
    row.valid_until = min(row.valid_until or ted_utc(), end or ted_utc())


def _po_zmene_predplatneho(db: Session, obj: dict) -> None:
    """Promítne produkt (podle ceny), stav a konec období předplatného ze Stripe do databáze."""
    urceni = produkt_z_ceny(db, _cena_predplatneho(obj))
    if urceni is None:
        log.error("předplatné %s: neznámá cena, přístup se neuděluje", obj.get("id"))
        return
    product, plan = urceni
    user = _uzivatel_pro(db, obj.get("metadata"), obj.get("customer"))
    if user is None:
        log.error("předplatné %s: uživatel nenalezen", obj.get("id"))
        return
    row = next((s for s in user.subscriptions if s.stripe_subscription_id == obj.get("id")), None)
    if row is not None and row.product != product:
        # Změna tarifu v portálu na jiný produkt: původní produkt končí hned.
        row.stripe_subscription_id = None
        row.status = "canceled"
        row.valid_until = min(row.valid_until or ted_utc(), ted_utc())
        row = None
    if row is None:
        row = _radek_predplatneho(db, user, product, plan)
        row.stripe_subscription_id = obj.get("id")
    row.plan = plan
    row.status = obj.get("status", row.status)
    if end := _konec_obdobi(obj):
        row.valid_until = end + GRACE


def zpracuj_udalost(db: Session, settings: Nastaveni, event: dict, now: datetime | None = None) -> list[Akce]:
    """Zpracuje událost webhooku Stripe a potvrdí transakci; vrátí akce (maily) k provedení potom.

    Už zpracovaná událost (stejné `id`) nic nezmění a nevrátí žádnou akci. Ostatní typy se ignorují.
    """
    now = now or ted_utc()
    kind = event.get("type") or ""
    obj = (event.get("data") or {}).get("object") or {}
    if event.get("id") and not _zaber(db, str(event["id"]), kind):
        db.rollback()
        log.info("událost Stripe %s už byla zpracována", event["id"])
        return []
    akce: list[Akce] = []
    if kind in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        akce = _po_dokonceni_objednavky(db, settings, obj, now)
    elif kind in ("customer.subscription.created", "customer.subscription.updated"):
        _po_zmene_predplatneho(db, obj)
    elif kind == "customer.subscription.deleted":
        _po_zruseni_predplatneho(db, obj)
    else:
        log.debug("Ignoruji událost Stripe %s", kind)
    db.commit()
    return akce
