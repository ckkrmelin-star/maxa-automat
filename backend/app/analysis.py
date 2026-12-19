"""Sestavení, uložení a výřezy předpočítaných statistik jedné hry."""
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import nacti_nastaveni
from app.db import ted_utc
from app.games import Hra, vychozi_pocet_vyberu
from app.models import Analysis, Draw
from app.stats.backtest import postupny_zpetny_test
from app.stats.descriptive import poradi_na_pozicich, statistiky_souctu, tabulka_cisel, teoreticka_mezera
from app.stats.hypothesis import testuj_rovnomernost
from app.stats.lastdraw import profil_posledniho_tahu
from app.stats.original import puvodni_karty
from app.stats.positional import poradove_statistiky
from app.stats.relations import nejcastejsi_kombinace, porovnej_casy_tahu, prechody_z_posledniho, testuj_markov
from app.stats.report import nejcastejsi_markovovy_prechody
from app.stats.seasonal import kalendarni_statistiky, struktura_podle_casu_tahu
from app.stats.structure import sance_na_shodu, statistiky_struktury
from app.stats.temporal import seriove_statistiky

log = logging.getLogger(__name__)
KEEP_ANALYSES = 5
FREE_TOP = 5
MAX_TUPLE_DRAWN = 7  # čtveřice a pětice jen u her typu loto (k <= 7)


def serializuj_tah(d: Draw) -> dict:
    """Tah pro JSON odpověď API."""
    return {"drawn_at": d.drawn_at.isoformat(timespec="minutes"), "slot": d.slot, "line": d.line,
            "numbers": d.numbers, "meta": d.meta or {}}


def nacti_tahy(db: Session, game: Hra, limit: int) -> list[Draw]:
    """Posledních `limit` tahů hry v chronologickém pořadí."""
    stmt = (select(Draw).where(Draw.game == game.slug)
            .order_by(Draw.drawn_at.desc(), Draw.line.desc()).limit(limit))
    return list(reversed(db.scalars(stmt).all()))


def _posloupnosti_osudi(draws: Sequence[Draw], pool_name: str) -> list[list[int]]:
    """Čísla daného osudí ze všech tahů, které ho obsahují."""
    return [d.numbers[pool_name] for d in draws if pool_name in d.numbers]


@dataclass
class KontextVyrezu:
    """Co model původních karet potřebuje kromě samotného výřezu."""
    all_draws: Sequence[Draw]
    slot: str | None  # None = všechny tahy
    target_day: int  # den v týdnu příštího tahu (0 = pondělí)


def _dalsi_cas_tahu(game: Hra, ctx: KontextVyrezu, draws: Sequence[Draw]) -> str | None:
    """Čas příštího tahu: u výřezu jeho čas, jinak čas následující po posledním tahu."""
    if ctx.slot or not game.slots or not draws:
        return ctx.slot
    last = draws[-1].slot
    if last in game.slots and game.slots.index(last) < len(game.slots) - 1:
        return game.slots[game.slots.index(last) + 1]
    return game.slots[0]


def _puvodni_model(game: Hra, pool, seqs: list[list[int]], draws: Sequence[Draw], ctx: KontextVyrezu) -> dict | None:
    """Karty původní aplikace pro jedno osudí výřezu."""
    dated = [d for d in draws if pool.name in d.numbers]
    last_slot = dated[-1].slot if dated else None
    same = ([d.numbers[pool.name] for d in ctx.all_draws if d.slot == last_slot and pool.name in d.numbers]
            if game.slots and last_slot else None)
    return puvodni_karty(seqs, [d.drawn_at for d in dated], pool.size, pool.drawn, vychozi_pocet_vyberu(pool),
                         all_seqs=_posloupnosti_osudi(ctx.all_draws, pool.name), same_seqs=same,
                         cloud=ctx.slot is None, target_day=ctx.target_day,
                         target_slot=_dalsi_cas_tahu(game, ctx, dated))


def analyzuj_vyrez(game: Hra, draws: Sequence[Draw], backtest_steps: int, ctx: KontextVyrezu) -> dict:
    """Všechny statistiky jednoho výřezu (všechny tahy, nebo jen jeden čas tahu)."""
    pools = {}
    for idx, pool in enumerate(game.pools):
        seqs = _posloupnosti_osudi(draws, pool.name)
        table = tabulka_cisel(seqs, pool.size, pool.drawn)
        info = {
            "draws": len(seqs),
            "numbers": table,
            "uniformity": testuj_rovnomernost([r["count"] for r in table], len(seqs), pool.size, pool.drawn),
            "theoretical_gap": round(teoreticka_mezera(pool.size, pool.drawn), 2),
            "sums": statistiky_souctu(seqs, pool.size, pool.drawn),
        }
        if pool.ordered:
            info["positions"] = poradi_na_pozicich(seqs, pool.size, pool.drawn)
        else:
            info["structure"] = statistiky_struktury(seqs, pool.size, pool.drawn)
            info["order_stats"] = poradove_statistiky(seqs, pool.size, pool.drawn)
        info["serial"] = seriove_statistiky(seqs, pool.size, pool.drawn)
        if idx == 0 and pool.drawn < pool.size:
            info["transitions"] = prechody_z_posledniho(seqs, pool.size, pool.drawn)
            info["markov"] = testuj_markov(seqs, pool.size, pool.drawn)
            info["pairs"] = nejcastejsi_kombinace(seqs, pool.size, pool.drawn, 2)
            info["triples"] = nejcastejsi_kombinace(seqs, pool.size, pool.drawn, 3)
            if pool.drawn <= MAX_TUPLE_DRAWN:
                info["quads"] = nejcastejsi_kombinace(seqs, pool.size, pool.drawn, 4)
                info["quints"] = nejcastejsi_kombinace(seqs, pool.size, pool.drawn, 5)
            if not pool.ordered:
                info["last_draw"] = profil_posledniho_tahu(seqs, pool.size, pool.drawn)
            info["model"] = _puvodni_model(game, pool, seqs, draws, ctx)
            info["backtest"] = postupny_zpetny_test(seqs, pool.size, pool.drawn, vychozi_pocet_vyberu(pool),
                                                    max_steps=backtest_steps)
        pools[pool.name] = info
    return {"draws": len(draws), "pools": pools}


def sestav_analyzu(game: Hra, draws: Sequence[Draw], backtest_steps: int) -> dict:
    """Kompletní analýza hry: výřezy, porovnání časů tahů, kalendář a šance na shodu."""
    day = datetime.now(ZoneInfo("Europe/Prague")).weekday()
    slices = {"all": analyzuj_vyrez(game, draws, backtest_steps, KontextVyrezu(draws, None, day))}
    by_slot: dict[str, list[Draw]] = {}
    for d in draws:
        if d.slot:
            by_slot.setdefault(d.slot, []).append(d)
    if not game.quick:
        for slot in game.slots:
            if by_slot.get(slot):
                slices[slot] = analyzuj_vyrez(game, by_slot[slot], backtest_steps, KontextVyrezu(draws, slot, day))
    main = game.hlavni_osudi
    slot_seqs = {s: _posloupnosti_osudi(v, main.name) for s, v in by_slot.items()}
    slot_cmp = porovnej_casy_tahu(slot_seqs, main.size, main.drawn) if len(by_slot) > 1 else None
    dated = [d for d in draws if main.name in d.numbers]
    calendar = kalendarni_statistiky([d.numbers[main.name] for d in dated], [d.drawn_at for d in dated],
                                     main.size, main.drawn)
    return {
        "game": game.slug,
        "computed_at": ted_utc().isoformat(timespec="seconds") + "Z",
        "draws_count": len(draws),
        "first_draw_at": draws[0].drawn_at.isoformat(timespec="minutes") if draws else None,
        "last_draw_at": draws[-1].drawn_at.isoformat(timespec="minutes") if draws else None,
        "last_draws": [serializuj_tah(d) for d in draws[-10:][::-1]],
        "slot_comparison": slot_cmp,
        "slot_structure": struktura_podle_casu_tahu(slot_seqs, main.size, main.drawn) if len(by_slot) > 1 else None,
        "calendar": calendar,
        "free_markov": ({s: nejcastejsi_markovovy_prechody(slot_seqs[s])
                         for s in game.slots if len(slot_seqs.get(s, [])) > 1}
                        if len(slot_seqs) > 1
                        else {"all": nejcastejsi_markovovy_prechody(_posloupnosti_osudi(draws, main.name))}),
        "match_odds": {p.name: {"ticket": min(p.drawn, 10), "rows": sance_na_shodu(p.size, p.drawn, min(p.drawn, 10))}
                       for p in game.pools if not p.ordered},
        "slices": slices,
    }


def spocitej_a_uloz(db: Session, game: Hra) -> Analysis | None:
    """Spočítá analýzu, uloží ji a promaže staré; bez tahů vrací None."""
    settings = nacti_nastaveni()
    started = time.monotonic()
    draws = nacti_tahy(db, game, settings.analysis_max_draws)
    if not draws:
        log.warning("%s: žádné tahy, analýzu přeskakuji", game.slug)
        return None
    data = sestav_analyzu(game, draws, settings.backtest_max_steps)
    row = Analysis(game=game.slug, draws_count=len(draws), data=data)
    db.add(row)
    db.commit()
    _promaz_stare(db, game.slug)
    log.info("%s: analýza %d tahů za %.1f s", game.slug, len(draws), time.monotonic() - started)
    return row


def _promaz_stare(db: Session, slug: str) -> None:
    """Ponechá jen posledních KEEP_ANALYSES analýz hry."""
    keep = select(Analysis.id).where(Analysis.game == slug).order_by(Analysis.computed_at.desc(),
                                                                     Analysis.id.desc()).limit(KEEP_ANALYSES)
    keep_ids = set(db.scalars(keep).all())
    db.execute(delete(Analysis).where(Analysis.game == slug, Analysis.id.not_in(keep_ids)))
    db.commit()


def posledni_analyza(db: Session, slug: str) -> Analysis | None:
    """Nejnovější uložená analýza hry, nebo None."""
    stmt = (select(Analysis).where(Analysis.game == slug)
            .order_by(Analysis.computed_at.desc(), Analysis.id.desc()).limit(1))
    return db.scalars(stmt).first()


def verejny_pohled(data: dict) -> dict:
    """Veřejná část: poslední tahy, nejčastější/nejvzácnější čísla a test rovnoměrnosti."""
    slices = {}
    for name, sl in data["slices"].items():
        pools = {}
        for pool_name, info in sl["pools"].items():
            ranked = sorted(info["numbers"], key=lambda r: (-r["count"], r["n"]))
            pools[pool_name] = {
                "draws": info["draws"],
                "most": [{"n": r["n"], "count": r["count"]} for r in ranked[:FREE_TOP]],
                "least": [{"n": r["n"], "count": r["count"]} for r in ranked[-FREE_TOP:][::-1]],
                "uniformity": info["uniformity"],
                "teaser": _ukazka(info),
            }
        slices[name] = {"draws": sl["draws"], "pools": pools}
    weekday = (data.get("calendar") or {}).get("weekday")
    return {k: data.get(k) for k in ("game", "computed_at", "draws_count", "first_draw_at",
                                     "last_draw_at", "last_draws", "free_markov")} | {
        "slices": slices, "weekday": weekday}


def _ukazka(info: dict) -> dict | None:
    """Lichá/sudá a součty: bezplatná ukázka analýz struktury."""
    structure = info.get("structure")
    if not structure:
        return None
    odd = structure["odd"]
    return {"odd": {k: odd[k] for k in ("rows", "p", "mean", "mean_expected")},
            "sum": {k: info["sums"].get(k) for k in ("sum_mean", "sum_mean_expected", "sum_sd", "sum_sd_expected")}}


TOP_LEVEL_PRO = ("slot_comparison", "slot_structure", "calendar", "match_odds", "free_markov")


def pro_pohled(data: dict, slice_name: str) -> dict | None:
    """Data pro předplatitele: celý výřez a souhrny přes všechny tahy; neznámý výřez -> None."""
    sl = data["slices"].get(slice_name)
    if sl is None:
        return None
    return {"game": data["game"], "computed_at": data["computed_at"], "slice": slice_name,
            **{k: data.get(k) for k in TOP_LEVEL_PRO}, "orthogonal": _ortogonalni(data), **sl}


def _ortogonalni(data: dict) -> dict:
    """Karta 17 ukazuje jeden blok na čas tahu (u her bez časů tahů jediný blok)."""
    names = [n for n in data["slices"] if n != "all"] or ["all"]
    out = {}
    for name in names:
        pools = data["slices"][name]["pools"]
        model = next(iter(pools.values())).get("model") if pools else None
        if model:
            out[name] = model["orthogonal"]
    return out
