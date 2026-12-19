"""Načtení a uložení konfigurace karet jedné hry (tabulka `card_configs`)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.games import Hra
from app.karty.registr import KARTY, NastaveniKarty, sluc_konfiguraci, vychozi_nastaveni
from app.karty.zaklad import ChybaParametru
from app.models import CardConfig


def nacti_konfiguraci(db: Session, hra: Hra) -> list[NastaveniKarty]:
    """Nastavení všech karet hry (registr sloučený s řádky v DB), seřazené podle pozice."""
    rows = db.scalars(select(CardConfig).where(CardConfig.game == hra.slug)).all()
    return sluc_konfiguraci(hra, {r.card_key: {"enabled": r.enabled, "public": r.public, "position": r.position,
                                              "params": r.params} for r in rows})


def popis_konfigurace(hra: Hra, konfigurace: list[NastaveniKarty]) -> list[dict]:
    """Konfigurace pro administraci: schéma parametrů, aktuální a výchozí hodnoty, použitelnost."""
    out = []
    for n in konfigurace:
        default = vychozi_nastaveni(hra, n.karta)
        out.append({"klic": n.klic, "nazev": n.karta.nazev, "sekce": n.karta.sekce, "rozsah": n.karta.rozsah,
                    "applicable": n.karta.plati(hra), "enabled": n.enabled, "public": n.public,
                    "position": n.position, "params": n.params,
                    "schema": [p.schema(hra) for p in n.karta.parametry],
                    "default": {"enabled": default.enabled, "public": default.public, "position": default.position}})
    return out


def uloz_konfiguraci(db: Session, hra: Hra, polozky: list[dict]) -> None:
    """Ověří a uloží položky {card_key, enabled, public, position, params}; chyba -> ChybaParametru (nic neuloží).

    Uloží se jen parametry odlišné od výchozích, aby budoucí změna výchozí hodnoty v registru platila
    i pro karty, které správce v tomto parametru neměnil.
    """
    validated = []
    for item in polozky:
        karta = KARTY.get(item["card_key"])
        if karta is None:
            raise ChybaParametru(f"Neznámá karta: {item['card_key']}.")
        try:
            params = karta.over_parametry(hra, item.get("params"))
        except ChybaParametru as exc:
            raise ChybaParametru(f"{karta.nazev}: {exc}") from None
        defaults = karta.vychozi_parametry(hra)
        validated.append((karta.klic, item, {k: v for k, v in params.items() if defaults[k] != v}))
    existing = {r.card_key: r for r in db.scalars(select(CardConfig).where(CardConfig.game == hra.slug))}
    for klic, item, params in validated:
        row = existing.get(klic) or CardConfig(game=hra.slug, card_key=klic)
        row.enabled, row.public, row.position, row.params = item["enabled"], item["public"], item["position"], params
        db.add(row)
    db.commit()
