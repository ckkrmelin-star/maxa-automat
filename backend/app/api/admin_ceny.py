"""Endpointy správce pro ceník: přehled cen a jejich uložení se synchronizací do Stripe."""
import logging

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import ceny
from app.config import nacti_nastaveni
from app.db import db_relace_pozadavku
from app.deps import vyzaduj_spravce
from app.models import Price, User

audit = logging.getLogger("app.audit")
router = APIRouter(prefix="/api/admin", tags=["admin"], dependencies=[Depends(vyzaduj_spravce)])


class VstupCeny(BaseModel):
    """Jedna cena z tabulky ceníku (názvy polí jsou kontrakt s frontendem)."""

    product: str = Field(max_length=32)
    plan: str = Field(max_length=16)
    amount_czk: int = Field(ge=1, le=1_000_000)
    active: bool = True


@router.get("/prices")
def ceny_spravce(db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Produkty, tarify a všechny uložené ceny včetně neaktivních."""
    rows = db.scalars(select(Price).order_by(Price.product, Price.plan)).all()
    return {
        "products": [{"product": k, "name": v} for k, v in ceny.produkty().items()],
        "plans": [{"plan": k, "label": v["label"], "recurring": v["mode"] == "subscription"}
                  for k, v in ceny.PLANS.items()],
        "prices": [ceny.data_ceny(r) for r in rows],
        "stripe": bool(nacti_nastaveni().stripe_secret_key),
    }


@router.put("/prices")
def uloz_ceny(body: list[VstupCeny], user: User = Depends(vyzaduj_spravce),
              db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Uloží ceny (nejdřív ověří všechny řádky); vrátí výsledek synchronizace se Stripe pro každý řádek."""
    produkty = ceny.produkty()
    videne = set()
    for item in body:
        if item.product not in produkty:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Neznámý produkt: {item.product}")
        if item.plan not in ceny.PLANS:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Neznámý tarif: {item.plan}")
        if (item.product, item.plan) in videne:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Duplicitní řádek: {item.product}/{item.plan}")
        videne.add((item.product, item.plan))
    zmeny = [ceny.Zmena(i.product, i.plan, i.amount_czk, i.active) for i in body]
    vysledky = ceny.uloz_ceny(db, nacti_nastaveni(), zmeny)
    for v in vysledky:
        audit.info("%s uložil cenu %s/%s = %s Kč (aktivní=%s): %s", user.email, v["product"], v["plan"],
                   v["amount_czk"], v["active"], v["stripe"])
    return {"results": vysledky}
