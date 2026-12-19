"""Rozpis čísel podle zvolené metody: metody, výběr se zpětným testem, rozpis do sázek a export CSV.

Jen pro přihlášené s přístupem k dané loterii. Router zahrnuje i uložené sady a ceny sázek správce.
"""
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api import admin_sazky, sady
from app.db import db_relace_pozadavku
from app.deps import OmezovacPozadavku, vyzaduj_pristup_ke_hre
from app.games import Hra, najdi_hru
from app.generator import NADPIS, UPOZORNENI
from app.generator.metody import METODY
from app.generator.rozpis import over_cisla, over_nastaveni
from app.generator.typy_sazek import typy_hry
from app.generator.vyber import KROKY, OKNO, max_pocet, over_zadani, ulozene_parametry, vyber
from app.generator.vystup import rozpis_csv, sestav_rozpis
from app.karty.registr import KARTY
from app.karty.zaklad import ChybaParametru
from app.models import User

router = APIRouter(tags=["generator"])
router.include_router(sady.router)
router.include_router(admin_sazky.router)

vyber_limiter = OmezovacPozadavku(limit=20, window_seconds=60)


def omez_vyber(user: User = Depends(vyzaduj_pristup_ke_hre)) -> User:
    """Omezí počet výpočtů výběru na uživatele (klíčem je id uživatele, ne IP adresa)."""
    vyber_limiter.zapocitej(f"uzivatel:{user.id}")
    return user


def chyba_400(exc: ChybaParametru) -> HTTPException:
    """Chyba zadání jako odpověď 400 se zprávou pro uživatele."""
    return HTTPException(status.HTTP_400_BAD_REQUEST, str(exc))


class VstupVyberu(BaseModel):
    """Zadání výběru čísel (názvy polí jsou kontrakt s frontendem)."""

    metoda: str = Field(max_length=64)
    parametry: dict = Field(default_factory=dict)
    pocet: int | None = None
    okno: int | None = None
    kroky: int | None = None
    cas_tahu: str | None = Field(default=None, max_length=16)
    pocty: dict[str, int] = Field(default_factory=dict)


class VstupRozpisu(BaseModel):
    """Vybraná čísla (osudí -> čísla v pořadí výběru) a nastavení rozpisu."""

    cisla: dict[str, list[int]]
    typ: str = Field(max_length=32)
    rezim: str = Field(max_length=16)
    velikost: int | None = None
    struktura: dict[str, int] | None = None
    zaruka: int | None = None


@router.get("/api/generator/{slug}/metody")
def metody(slug: str, response: Response, _user: User = Depends(vyzaduj_pristup_ke_hre),
           db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Metody výběru s parametry (výchozí hodnoty z konfigurace karet loterie), meze a typy sázek."""
    hra = najdi_hru(slug)
    out = []
    for m in METODY.values():
        if hra.hlavni_osudi.drawn < m.min_tazenych or not KARTY[m.karta].plati(hra):
            continue
        vychozi = m.vychozi(hra, ulozene_parametry(db, hra, m))
        out.append({"klic": m.klic, "nazev": m.nazev, "popis": m.popis, "karta": m.karta,
                    "min_pocet": m.min_pocet, "vychozi": vychozi,
                    "schema": [p.schema(hra) | {"vychozi": vychozi[p.nazev]} for p in m.schema(hra)]})
    hlavni = hra.hlavni_osudi
    response.headers["Cache-Control"] = "private, no-store"
    return {
        "hra": hra.verejna_data(), "nadpis": NADPIS, "upozorneni": UPOZORNENI, "metody": out,
        "pocet": {"min": 1, "max": max_pocet(hlavni), "vychozi": min(8, max_pocet(hlavni))},
        "okno": dict(zip(("min", "max", "vychozi"), OKNO, strict=True)),
        "kroky": dict(zip(("min", "max", "vychozi"), KROKY, strict=True)),
        "casy_tahu": [] if hra.quick else list(hra.slots),
        "doplnkova": [{"name": p.name, "label": p.label, "min": 1, "max": max_pocet(p), "vychozi": p.drawn}
                      for p in hra.pools[1:]],
        "typy_sazek": [t.data() for t in typy_hry(hra.slug)],
    }


@router.post("/api/generator/{slug}/vyber")
def vyber_cisel(slug: str, body: VstupVyberu, response: Response, _user: User = Depends(omez_vyber),
                db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Vybraná čísla zvolenou metodou, rozbor „proč“ a zpětný test pravidla proti náhodě."""
    hra = najdi_hru(slug)
    metoda = METODY.get(body.metoda)
    try:
        z = over_zadani(hra, body.metoda, body.parametry, body.pocet, body.okno, body.kroky, body.cas_tahu,
                        body.pocty, ulozene_parametry(db, hra, metoda) if metoda else None)
        out = vyber(db, hra, z)
    except ChybaParametru as exc:
        raise chyba_400(exc) from None
    response.headers["Cache-Control"] = "private, no-store"
    return out


def _rozpis(db: Session, hra: Hra, body: VstupRozpisu) -> dict:
    try:
        nast = over_nastaveni(hra, body.typ, body.rezim, body.velikost, body.struktura, body.zaruka)
        return sestav_rozpis(db, hra, over_cisla(hra, body.cisla, nast.typ), nast)
    except ChybaParametru as exc:
        raise chyba_400(exc) from None


@router.post("/api/generator/{slug}/rozpis")
def rozpis(slug: str, body: VstupRozpisu, response: Response, _user: User = Depends(vyzaduj_pristup_ke_hre),
           db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Rozpis vybraných čísel do sázek: počet sázek, cena (je-li nastavená) a historie skupin."""
    response.headers["Cache-Control"] = "private, no-store"
    return _rozpis(db, najdi_hru(slug), body)


def _seznam_cisel(text: str, nazev: str) -> list[int]:
    try:
        return [int(x) for x in text.split(",") if x.strip()]
    except ValueError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"{nazev}: očekávána čísla oddělená čárkou.") from None


def _int_nebo_none(text: str | None, nazev: str) -> int | None:
    return _seznam_cisel(text, nazev)[0] if text and text.strip() else None


@router.get("/api/generator/{slug}/rozpis.csv")
def rozpis_jako_csv(slug: str, request: Request, _user: User = Depends(vyzaduj_pristup_ke_hre),
                    db: Session = Depends(db_relace_pozadavku)) -> Response:
    """Rozpis jako CSV. Dotaz: typ, rezim, velikost, zaruka, struktura=3:1,2:2, metoda, c_<osudí>=1,2,3."""
    hra = najdi_hru(slug)
    q = request.query_params
    struktura = {}
    for part in filter(None, (q.get("struktura") or "").split(",")):
        k, _, v = part.partition(":")
        struktura[k] = _int_nebo_none(v, "struktura") or 0
    body = VstupRozpisu.model_validate({
        "cisla": {p.name: _seznam_cisel(q[f"c_{p.name}"], p.label) for p in hra.pools if q.get(f"c_{p.name}")},
        "typ": q.get("typ", "")[:32], "rezim": q.get("rezim", "")[:16],
        "velikost": _int_nebo_none(q.get("velikost"), "velikost"), "struktura": struktura or None,
        "zaruka": _int_nebo_none(q.get("zaruka"), "zaruka")})
    metoda = METODY.get(q.get("metoda", ""))
    text = rozpis_csv(hra, _rozpis(db, hra, body), metoda.nazev if metoda else None)
    return Response(text, media_type="text/csv; charset=utf-8",
                    headers={"Content-Disposition": f'attachment; filename="rozpis-{hra.slug}.csv"',
                             "Cache-Control": "private, no-store"})
