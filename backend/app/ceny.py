"""Ceník: produkty (hry a balíček všech loterií), tarify, ceny z databáze a jejich zrcadlo ve Stripe.

Ceny se zadávají v administraci v celých Kč. Stripe ceny jsou neměnné, proto se při změně
částky vytvoří nová Price a stará se deaktivuje. Product vzniká ve Stripe jednou na produkt.
Bez Stripe klíče (vývoj) se cena uloží jen do databáze; Stripe objekty se doplní později
(při dalším uložení nebo při první objednávce).
"""
import logging
from dataclasses import dataclass

import stripe
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import stripe_api
from app.config import Nastaveni
from app.games import GAMES
from app.models import Price

log = logging.getLogger(__name__)

BALICEK = "vse"
NAZEV_BALICKU = "Všechny loterie"

PLANS = {
    "weekly": {"mode": "payment", "label": "Týdenní přístup (7 dní)", "recurring": None},
    "monthly": {"mode": "subscription", "label": "Měsíční předplatné",
                "recurring": {"interval": "month", "interval_count": 1}},
    "quarterly": {"mode": "subscription", "label": "Čtvrtletní předplatné",
                  "recurring": {"interval": "month", "interval_count": 3}},
}


def produkty() -> dict[str, str]:
    """Prodávané produkty: slug -> název (všechny hry a nakonec balíček)."""
    return {**{slug: hra.name for slug, hra in GAMES.items()}, BALICEK: NAZEV_BALICKU}


def nazev_produktu(product: str) -> str:
    """Čitelný název produktu (neznámý slug vrátí beze změny)."""
    return produkty().get(product, product)


def najdi_cenu(db: Session, product: str, plan: str) -> Price | None:
    """Aktivní cena tarifu produktu, nebo None (tarif se neprodává)."""
    row = db.scalars(select(Price).where(Price.product == product, Price.plan == plan)).first()
    return row if row is not None and row.active else None


def verejne_ceny(db: Session, product: str) -> list[dict]:
    """Aktivní ceny produktu a balíčku všech loterií (klíče JSON jsou kontrakt s frontendem)."""
    wanted = [product] if product == BALICEK else [product, BALICEK]
    rows = db.scalars(select(Price).where(Price.product.in_(wanted), Price.active.is_(True))).all()
    poradi = list(PLANS)
    rows = sorted(rows, key=lambda r: (wanted.index(r.product), poradi.index(r.plan) if r.plan in PLANS else 99))
    return [{
        "product": r.product, "product_name": nazev_produktu(r.product), "plan": r.plan,
        "plan_label": PLANS[r.plan]["label"], "recurring": PLANS[r.plan]["mode"] == "subscription",
        "amount_czk": r.amount_czk,
    } for r in rows if r.plan in PLANS]


def data_ceny(r: Price) -> dict:
    """Řádek ceny pro administraci."""
    return {"product": r.product, "plan": r.plan, "amount_czk": r.amount_czk, "active": r.active,
            "stripe_price_id": r.stripe_price_id, "stripe_product_id": r.stripe_product_id,
            "updated_at": r.updated_at.isoformat() + "Z" if r.updated_at else None}


@dataclass
class Zmena:
    """Požadovaný stav jedné ceny z administrace."""

    product: str
    plan: str
    amount_czk: int
    active: bool


def _stripe_produkt(db: Session, klient: stripe.StripeClient, row: Price) -> str:
    """ID Stripe Productu pro produkt řádku; založí ho jen jednou na produkt."""
    if row.stripe_product_id:
        return row.stripe_product_id
    known = db.scalars(select(Price.stripe_product_id).where(
        Price.product == row.product, Price.stripe_product_id.is_not(None))).first()
    if known:
        return known
    created = klient.v1.products.create(params={"name": f"Statistiky – {nazev_produktu(row.product)}",
                                                "metadata": {"product": row.product}})
    return created.id


def _synchronizuj(db: Session, klient: stripe.StripeClient, row: Price, amount: int, active: bool) -> str:
    """Promítne požadovaný stav do Stripe a pak do řádku. Vrátí popis změny."""
    product_id = _stripe_produkt(db, klient, row)
    old_price = row.stripe_price_id
    msg = "beze změny"
    if active and (old_price is None or amount != row.amount_czk):
        params = {"product": product_id, "unit_amount": amount * 100, "currency": "czk",
                  "metadata": {"product": row.product, "plan": row.plan}}
        if PLANS[row.plan]["recurring"]:
            params["recurring"] = PLANS[row.plan]["recurring"]
        new_price = klient.v1.prices.create(params=params)
        if old_price:
            klient.v1.prices.update(old_price, params={"active": False})
        row.stripe_price_id = new_price.id
        msg = f"nová cena ve Stripe {new_price.id}"
    elif old_price and active != row.active:
        klient.v1.prices.update(old_price, params={"active": active})
        msg = "znovu aktivováno ve Stripe" if active else "deaktivováno ve Stripe"
    row.stripe_product_id = product_id
    row.amount_czk = amount
    row.active = active
    return msg


def uloz_ceny(db: Session, settings: Nastaveni, zmeny: list[Zmena]) -> list[dict]:
    """Uloží ceny z administrace a sesynchronizuje je se Stripe; vrátí výsledek pro každý řádek."""
    vysledky = []
    klient = stripe_api.stripe_klient(settings.stripe_secret_key) if settings.stripe_secret_key else None
    for z in zmeny:
        row = db.scalars(select(Price).where(Price.product == z.product, Price.plan == z.plan)).first()
        if row is None:
            row = Price(product=z.product, plan=z.plan, amount_czk=z.amount_czk, active=z.active)
            db.add(row)
            db.flush()
        vysledek = {"product": z.product, "plan": z.plan, "amount_czk": z.amount_czk, "active": z.active, "ok": True}
        if klient is not None:
            try:
                vysledek["stripe"] = _synchronizuj(db, klient, row, z.amount_czk, z.active)
                db.commit()
            except stripe.StripeError as exc:
                db.rollback()
                log.exception("Synchronizace ceny %s/%s se Stripe selhala", z.product, z.plan)
                vysledek.update(ok=False, stripe=f"chyba Stripe, cena neuložena: {exc.user_message or exc}")
            vysledky.append(vysledek)
            continue
        if row.amount_czk != z.amount_czk:
            row.stripe_price_id = None  # stará Stripe cena už neodpovídá; doplní se se Stripe klíčem
        row.amount_czk = z.amount_czk
        row.active = z.active
        db.commit()
        vysledek["stripe"] = "bez Stripe klíče – uloženo jen do databáze"
        vysledky.append(vysledek)
    return vysledky


def stripe_cena(db: Session, klient: stripe.StripeClient, row: Price) -> str:
    """ID Stripe ceny pro objednávku; chybí-li (cena uložená bez klíče), vytvoří ji."""
    if not row.stripe_price_id:
        _synchronizuj(db, klient, row, row.amount_czk, True)
        db.commit()
    return row.stripe_price_id
