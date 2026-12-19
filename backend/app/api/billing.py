"""Endpointy plateb. Objednávka vyžaduje výslovný souhlas s podmínkami a vzdání se práva na odstoupení."""
import json
import logging

import stripe
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app import billing, ceny, stripe_api
from app.config import nacti_nastaveni
from app.db import db_relace_pozadavku
from app.deps import vyzaduj_overeny_mail, vyzaduj_uzivatele
from app.models import User

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/billing", tags=["billing"])


class VstupObjednavky(BaseModel):
    """Tělo požadavku na objednávku (názvy polí jsou kontrakt s frontendem)."""

    product: str = Field(max_length=32)  # slug hry nebo "vse"
    plan: str = Field(max_length=16)
    accept_terms: bool = False
    waive_withdrawal: bool = False


@router.post("/checkout")
def objednavka(body: VstupObjednavky, user: User = Depends(vyzaduj_overeny_mail),
               db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Vrátí URL platební stránky; bez obou souhlasů 400."""
    if not (body.accept_terms and body.waive_withdrawal):
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            "Pro objednávku je potřeba souhlas s podmínkami a s okamžitým zpřístupněním obsahu.")
    return {"url": billing.vytvor_objednavku(db, nacti_nastaveni(), user, body.product, body.plan)}


@router.get("/prices")
def cenik(product: str = Query(max_length=32), db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Aktivní ceny hry a balíčku všech loterií; neznámý produkt 404."""
    if product not in ceny.produkty():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámý produkt.")
    return {"product": product, "product_name": ceny.nazev_produktu(product),
            "prices": ceny.verejne_ceny(db, product)}


@router.post("/portal")
def portal_zakaznika(user: User = Depends(vyzaduj_uzivatele)) -> dict:
    """Vrátí URL zákaznického portálu Stripe."""
    return {"url": billing.vytvor_portal(nacti_nastaveni(), user)}


@router.post("/webhook", include_in_schema=False)
async def webhook_stripe(request: Request, ulohy: BackgroundTasks,
                         db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Přijme událost ze Stripe po ověření podpisu; maily se posílají až po odpovědi.

    Duplicitní doručení stejné události vrátí 200 a nic nezmění (viz app.billing).
    """
    settings = nacti_nastaveni()
    if not settings.stripe_webhook_secret:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Webhook není nakonfigurovaný.")
    payload = await request.body()
    try:
        text = stripe_api.over_podpis_webhooku(payload, request.headers.get("stripe-signature", ""),
                                               settings.stripe_webhook_secret)
    except (ValueError, stripe.SignatureVerificationError) as exc:
        log.warning("Odmítnutý webhook Stripe: %s", exc)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Neplatný podpis.") from exc
    event = json.loads(text)
    for akce in await run_in_threadpool(billing.zpracuj_udalost, db, settings, event):
        ulohy.add_task(akce)
    return {"received": True}
