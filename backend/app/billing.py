"""Napojení na Stripe: objednávka (checkout), zákaznický portál a zpracování událostí webhooku.

Produkt = jedna loterie (slug hry) nebo balíček 'vse'. Tarify (ceny v tabulce prices, viz app.ceny):
  weekly    jednorázová platba, dává APP_WEEKLY_PASS_DAYS dní přístupu, bez obnovy (sčítá se per produkt)
  monthly   opakované předplatné
  quarterly opakované předplatné
Produkt putuje v metadatech objednávky i předplatného; události bez něj (starší) patří balíčku.
"""
import logging
from datetime import UTC, datetime, timedelta

import stripe
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.ceny import BALICEK, PLANS, najdi_cenu, nazev_produktu, produkty, stripe_cena
from app.config import Nastaveni
from app.db import ted_utc
from app.mailer import mail_o_nakupu
from app.models import Subscription, User

log = logging.getLogger(__name__)
GRACE = timedelta(days=1)  # Stripe obnovu opakuje; během opakování přístup neodřízneme


def _nastav_stripe(settings: Nastaveni) -> None:
    """Nastaví API klíč Stripe; bez něj 503."""
    if not settings.stripe_secret_key:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Platby nejsou nakonfigurované.")
    stripe.api_key = settings.stripe_secret_key


def _zajisti_zakaznika(db: Session, user: User) -> str:
    """ID zákazníka ve Stripe; při první objednávce ho založí."""
    if not user.stripe_customer_id:
        customer = stripe.Customer.create(email=user.email, metadata={"user_id": str(user.id)})
        user.stripe_customer_id = customer["id"]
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
    if _ma_obnovovane(user, product):  # týdenní přístup by obnova předplatného stejně přepsala
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "Toto předplatné už máte. Změnit ho můžete v sekci Účet → Spravovat předplatné.")
    _nastav_stripe(settings)
    price = stripe_cena(db, row)
    waiver_at = ted_utc().isoformat(timespec="seconds")
    metadata = {"user_id": str(user.id), "product": product, "plan": plan, "withdrawal_waiver_at": waiver_at}
    base = settings.public_base_url.rstrip("/") + ("/" if product == BALICEK else f"/?hra={product}")
    params = {
        "mode": spec["mode"],
        "customer": _zajisti_zakaznika(db, user),
        "client_reference_id": str(user.id),
        "line_items": [{"price": price, "quantity": 1}],
        "metadata": metadata,
        "locale": "cs",
        "success_url": f"{base}#checkout=success",
        "cancel_url": f"{base}#checkout=cancel",
    }
    if spec["mode"] == "subscription":
        params["subscription_data"] = {"metadata": metadata}
    session = stripe.checkout.Session.create(**params)
    return session["url"]


def _ma_obnovovane(user: User, product: str) -> bool:
    """Běží uživateli obnovované předplatné daného produktu?"""
    return any(s.product == product and s.stripe_subscription_id and s.status in ("active", "trialing", "past_due")
               for s in user.subscriptions)


def vytvor_portal(settings: Nastaveni, user: User) -> str:
    """URL zákaznického portálu Stripe pro správu předplatného."""
    _nastav_stripe(settings)
    if not user.stripe_customer_id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Žádné předplatné ke správě.")
    session = stripe.billing_portal.Session.create(customer=user.stripe_customer_id,
                                                   return_url=settings.public_base_url)
    return session["url"]


def zrus_predplatne(settings: Nastaveni, subscription_id: str) -> None:
    """Zruší předplatné ve Stripe; chyba se jen zaloguje."""
    try:
        _nastav_stripe(settings)
        stripe.Subscription.cancel(subscription_id)
    except Exception:  # noqa: BLE001  smazání účtu nesmí selhat kvůli chybě Stripe
        log.exception("Zrušení předplatného %s ve Stripe selhalo", subscription_id)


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
    """Najde uživatele podle user_id v metadatech, jinak podle zákazníka Stripe."""
    uid = (metadata or {}).get("user_id")
    if uid and str(uid).isdigit():
        user = db.get(User, int(uid))
        if user:
            return user
    if customer:
        return db.scalars(select(User).where(User.stripe_customer_id == customer)).first()
    return None


def _produkt_z(metadata: dict | None) -> str:
    """Produkt z metadat Stripe; chybí-li (starší objednávky), jde o balíček všech loterií."""
    return (metadata or {}).get("product") or BALICEK


def _radek_predplatneho(db: Session, user: User, product: str, plan: str) -> Subscription:
    """Řádek předplatného uživatele pro produkt; pokud chybí, založí ho."""
    for row in user.subscriptions:
        if row.product == product:
            return row
    row = Subscription(product=product, plan=plan, status="incomplete")
    user.subscriptions.append(row)
    db.flush()
    return row


def _po_dokonceni_objednavky(db: Session, settings: Nastaveni, obj: dict, now: datetime) -> None:
    """Zaplacená objednávka: týdenní přístup prodlouží, předplatné aktivuje, pošle potvrzení."""
    user = _uzivatel_pro(db, obj.get("metadata"), obj.get("customer"))
    if user is None:
        log.error("objednávka %s: uživatel nenalezen", obj.get("id"))
        return
    meta = obj.get("metadata") or {}
    plan = meta.get("plan", "monthly")
    product = _produkt_z(meta)
    row = _radek_predplatneho(db, user, product, plan)
    row.plan = plan
    if meta.get("withdrawal_waiver_at"):
        row.withdrawal_waiver_at = datetime.fromisoformat(meta["withdrawal_waiver_at"])
    if obj.get("customer") and not user.stripe_customer_id:
        user.stripe_customer_id = obj["customer"]
    if obj.get("mode") == "payment":
        if obj.get("payment_status") != "paid":
            return
        start = row.valid_until if row.je_aktivni(now) and row.valid_until else now
        row.valid_until = start + timedelta(days=settings.weekly_pass_days)
        row.status = "active"
    else:
        row.stripe_subscription_id = obj.get("subscription")
        row.status = "active"
        row.valid_until = max(row.valid_until or now, now + GRACE)  # upřesní události předplatného
    db.commit()
    label = f"{PLANS.get(plan, {}).get('label', plan)} – {nazev_produktu(product)}"
    mail_o_nakupu(settings, user.email, label, meta.get("withdrawal_waiver_at"))


def _po_zmene_predplatneho(db: Session, obj: dict, deleted: bool) -> None:
    """Promítne stav a konec období předplatného ze Stripe do databáze."""
    row = db.scalars(select(Subscription).where(Subscription.stripe_subscription_id == obj.get("id"))).first()
    if row is None:
        user = _uzivatel_pro(db, obj.get("metadata"), obj.get("customer"))
        if user is None:
            log.error("předplatné %s: uživatel nenalezen", obj.get("id"))
            return
        meta = obj.get("metadata") or {}
        row = _radek_predplatneho(db, user, _produkt_z(meta), meta.get("plan", "monthly"))
        row.stripe_subscription_id = obj.get("id")
    row.status = "canceled" if deleted else obj.get("status", row.status)
    end = _konec_obdobi(obj)
    if end and not deleted:
        row.valid_until = end + GRACE
    elif deleted:
        row.valid_until = min(row.valid_until or ted_utc(), end or ted_utc())
    db.commit()


def zpracuj_udalost(db: Session, settings: Nastaveni, event: dict, now: datetime | None = None) -> None:
    """Rozdělí událost webhooku Stripe podle typu; ostatní typy ignoruje."""
    now = now or ted_utc()
    kind = event.get("type")
    obj = (event.get("data") or {}).get("object") or {}
    if kind == "checkout.session.completed" or kind == "checkout.session.async_payment_succeeded":
        _po_dokonceni_objednavky(db, settings, obj, now)
    elif kind in ("customer.subscription.created", "customer.subscription.updated"):
        _po_zmene_predplatneho(db, obj, deleted=False)
    elif kind == "customer.subscription.deleted":
        _po_zmene_predplatneho(db, obj, deleted=True)
    else:
        log.debug("Ignoruji událost Stripe %s", kind)
