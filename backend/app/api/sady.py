"""Uložené sady generátoru: uložení, seznam s vyhodnocením, detail a smazání (jen vlastník)."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import db_relace_pozadavku
from app.deps import ma_pristup, vyzaduj_uzivatele
from app.games import GAMES, Hra
from app.generator import UPOZORNENI
from app.generator.metody import METODY
from app.generator.rozpis import over_cisla, over_nastaveni, rozepis
from app.generator.vyber import over_zadani
from app.generator.vyhodnoceni import tahy_po, vyhodnot
from app.karty.zaklad import ChybaParametru
from app.models import Draw, SavedSet, User

router = APIRouter(prefix="/api/sady", tags=["generator"])
MAX_SAD = 100


class NastaveniRozpisuVstup(BaseModel):
    """Nastavení rozpisu ukládané se sadou (rozpis se při uložení sestaví znovu na serveru)."""

    typ: str = Field(max_length=32)
    rezim: str = Field(max_length=16)
    velikost: int | None = None
    struktura: dict[str, int] | None = None
    zaruka: int | None = None


class VstupSady(BaseModel):
    """Sada k uložení (názvy polí jsou kontrakt s frontendem)."""

    nazev: str = Field(min_length=1, max_length=100)
    hra: str = Field(max_length=32)
    metoda: str = Field(max_length=64)
    parametry: dict = Field(default_factory=dict)
    pocet: int | None = None
    okno: int | None = None
    kroky: int | None = None
    cas_tahu: str | None = Field(default=None, max_length=16)
    cisla: dict[str, list[int]]
    rozpis: NastaveniRozpisuVstup | None = None


def _sada_nebo_404(db: Session, user: User, sada_id: int) -> SavedSet:
    """Sada přihlášeného uživatele; cizí i neexistující sada -> 404 (neprozradí, že existuje)."""
    sada = db.get(SavedSet, sada_id)
    if sada is None or sada.user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Sada nenalezena.")
    return sada


def _zaklad(sada: SavedSet, hra: Hra) -> dict:
    metoda = METODY.get(sada.method)
    layout = sada.layout or {}
    return {"id": sada.id, "nazev": sada.name, "hra": sada.game, "hra_nazev": hra.name, "metoda": sada.method,
            "metoda_nazev": metoda.nazev if metoda else sada.method, "cisla": sada.numbers,
            "rozpis": layout.get("nastaveni"), "pocet_sazek": len(layout.get("sazky") or []),
            "created_at": sada.created_at.isoformat(timespec="seconds") + "Z",
            "po_tahu": sada.after_draw_at.isoformat(timespec="minutes") if sada.after_draw_at else None}


def _detail(db: Session, sada: SavedSet) -> dict:
    hra = GAMES[sada.game]
    vyh = vyhodnot(hra, sada, tahy_po(db, hra, sada.after_draw_at))
    return _zaklad(sada, hra) | {"parametry": sada.params, "sazky": (sada.layout or {}).get("sazky") or [],
                                 "vyhodnoceni": vyh, "upozorneni": UPOZORNENI}


@router.get("")
def seznam_sad(response: Response, user: User = Depends(vyzaduj_uzivatele),
               db: Session = Depends(db_relace_pozadavku)) -> list[dict]:
    """Sady uživatele (nejnovější první) se souhrnem vyhodnocení."""
    rows = db.scalars(select(SavedSet).where(SavedSet.user_id == user.id)
                      .order_by(SavedSet.created_at.desc(), SavedSet.id.desc())).all()
    out = []
    for sada in rows:
        hra = GAMES.get(sada.game)
        if hra is None:
            continue
        vyh = vyhodnot(hra, sada, tahy_po(db, hra, sada.after_draw_at))
        out.append(_zaklad(sada, hra) | {"souhrn": vyh["souhrn"], "cilovy_tah": vyh["cilovy_tah"]})
    response.headers["Cache-Control"] = "private, no-store"
    return out


@router.post("", status_code=201)
def uloz_sadu(body: VstupSady, user: User = Depends(vyzaduj_uzivatele),
              db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Uloží sadu; čísla, parametry i rozpis se ověří a rozpis se sestaví znovu na serveru."""
    hra = GAMES.get(body.hra)
    if hra is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámá hra.")
    if not ma_pristup(user, hra.slug):
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, "Tato část vyžaduje předplatné této loterie.")
    pocet = db.scalar(select(func.count()).select_from(SavedSet).where(SavedSet.user_id == user.id))
    if pocet >= MAX_SAD:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Uložit lze nejvýše {MAX_SAD} sad; nějaké smažte.")
    try:
        z = over_zadani(hra, body.metoda, body.parametry, body.pocet, body.okno, body.kroky, body.cas_tahu, None)
        layout = None
        if body.rozpis is not None:
            r = body.rozpis
            nast = over_nastaveni(hra, r.typ, r.rezim, r.velikost, r.struktura, r.zaruka)
            cisla = over_cisla(hra, body.cisla, nast.typ)
            layout = {"nastaveni": nast.data(), "sazky": rozepis(hra, cisla, nast)}
        else:
            cisla = over_cisla(hra, body.cisla)
    except ChybaParametru as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from None
    posledni = db.scalar(select(func.max(Draw.drawn_at)).where(Draw.game == hra.slug))
    sada = SavedSet(user_id=user.id, name=body.nazev.strip() or "Sada", game=hra.slug, method=z.metoda.klic,
                    params={"parametry": z.parametry, "pocet": z.pocet, "okno": z.okno, "kroky": z.kroky,
                            "cas_tahu": z.cas_tahu},
                    numbers=cisla, layout=layout, after_draw_at=posledni)
    db.add(sada)
    db.commit()
    return _detail(db, sada)


@router.get("/{sada_id}")
def detail_sady(sada_id: int, response: Response, user: User = Depends(vyzaduj_uzivatele),
                db: Session = Depends(db_relace_pozadavku)) -> dict:
    """Sada s rozpisem a vyhodnocením proti tahům po uložení (jen vlastník)."""
    response.headers["Cache-Control"] = "private, no-store"
    return _detail(db, _sada_nebo_404(db, user, sada_id))


@router.delete("/{sada_id}", status_code=204)
def smaz_sadu(sada_id: int, user: User = Depends(vyzaduj_uzivatele), db: Session = Depends(db_relace_pozadavku)):
    """Smaže sadu (jen vlastník)."""
    db.delete(_sada_nebo_404(db, user, sada_id))
    db.commit()
