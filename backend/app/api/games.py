"""Public game data and the subscriber-only statistics."""
from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis import free_view, latest_analysis, pro_view, serialize_draw
from app.db import get_db
from app.deps import require_pro
from app.games import GAMES, Game, get_game
from app.models import Draw, User

router = APIRouter(prefix="/api/games", tags=["games"])


def _game(slug: str) -> Game:
    try:
        return get_game(slug)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámá hra.") from None


@router.get("")
def list_games(response: Response) -> list[dict]:
    response.headers["Cache-Control"] = "public, max-age=300"
    return [g.to_public() for g in GAMES.values()]


@router.get("/{slug}/draws")
def draws(slug: str, response: Response, limit: int = Query(20, ge=1, le=100),
          db: Session = Depends(get_db)) -> list[dict]:
    game = _game(slug)
    rows = db.scalars(select(Draw).where(Draw.game == game.slug)
                      .order_by(Draw.drawn_at.desc(), Draw.line.desc()).limit(limit)).all()
    response.headers["Cache-Control"] = "public, max-age=60"
    return [serialize_draw(d) for d in rows]


@router.get("/{slug}/stats")
def stats(slug: str, response: Response, db: Session = Depends(get_db)) -> dict:
    game = _game(slug)
    row = latest_analysis(db, game.slug)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Statistiky zatím nejsou spočítané.")
    response.headers["Cache-Control"] = "public, max-age=60"
    return free_view(row.data)


@router.get("/{slug}/pro")
def pro(slug: str, response: Response, slice: str = Query("all", max_length=16),
        _user: User = Depends(require_pro), db: Session = Depends(get_db)) -> dict:
    game = _game(slug)
    row = latest_analysis(db, game.slug)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Statistiky zatím nejsou spočítané.")
    data = pro_view(row.data, slice)
    if data is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Neznámý výřez dat.")
    response.headers["Cache-Control"] = "private, no-store"
    return data
