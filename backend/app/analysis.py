"""Build, store and slice the precomputed statistics for one game."""
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import utcnow
from app.games import Game, default_pick
from app.models import Analysis, Draw
from app.stats.backtest import walk_forward
from app.stats.descriptive import number_table, ordered_positions, sum_stats, theoretical_gap
from app.stats.hypothesis import uniformity_test
from app.stats.lastdraw import last_draw_profile
from app.stats.original import original_cards
from app.stats.positional import order_stats
from app.stats.relations import compare_slots, markov_test, top_combinations, transitions_from_last
from app.stats.report import markov_top
from app.stats.seasonal import calendar_stats, slot_structure
from app.stats.structure import match_odds, structure_stats
from app.stats.temporal import serial_stats

log = logging.getLogger(__name__)
KEEP_ANALYSES = 5
FREE_TOP = 5
MAX_TUPLE_DRAWN = 7  # quadruples and quintuples only for lotto-type games (k <= 7)


def serialize_draw(d: Draw) -> dict:
    return {"drawn_at": d.drawn_at.isoformat(timespec="minutes"), "slot": d.slot, "line": d.line,
            "numbers": d.numbers, "meta": d.meta or {}}


def load_draws(db: Session, game: Game, limit: int) -> list[Draw]:
    stmt = (select(Draw).where(Draw.game == game.slug)
            .order_by(Draw.drawn_at.desc(), Draw.line.desc()).limit(limit))
    return list(reversed(db.scalars(stmt).all()))


def _pool_seqs(draws: Sequence[Draw], pool_name: str) -> list[list[int]]:
    return [d.numbers[pool_name] for d in draws if pool_name in d.numbers]


@dataclass
class SliceContext:
    """What the original-card model needs beyond the slice itself."""
    all_draws: Sequence[Draw]
    slot: str | None  # None = all draws
    target_day: int  # weekday of the next draw (0 = Monday)


def _next_slot(game: Game, ctx: SliceContext, draws: Sequence[Draw]) -> str | None:
    if ctx.slot or not game.slots or not draws:
        return ctx.slot
    last = draws[-1].slot
    if last in game.slots and game.slots.index(last) < len(game.slots) - 1:
        return game.slots[game.slots.index(last) + 1]
    return game.slots[0]


def _original(game: Game, pool, seqs: list[list[int]], draws: Sequence[Draw], ctx: SliceContext) -> dict | None:
    dated = [d for d in draws if pool.name in d.numbers]
    last_slot = dated[-1].slot if dated else None
    same = ([d.numbers[pool.name] for d in ctx.all_draws if d.slot == last_slot and pool.name in d.numbers]
            if game.slots and last_slot else None)
    return original_cards(seqs, [d.drawn_at for d in dated], pool.size, pool.drawn, default_pick(pool),
                          all_seqs=_pool_seqs(ctx.all_draws, pool.name), same_seqs=same, cloud=ctx.slot is None,
                          target_day=ctx.target_day, target_slot=_next_slot(game, ctx, dated))


def analyze_slice(game: Game, draws: Sequence[Draw], backtest_steps: int, ctx: SliceContext) -> dict:
    pools = {}
    for idx, pool in enumerate(game.pools):
        seqs = _pool_seqs(draws, pool.name)
        table = number_table(seqs, pool.size, pool.drawn)
        info = {
            "draws": len(seqs),
            "numbers": table,
            "uniformity": uniformity_test([r["count"] for r in table], len(seqs), pool.size, pool.drawn),
            "theoretical_gap": round(theoretical_gap(pool.size, pool.drawn), 2),
            "sums": sum_stats(seqs, pool.size, pool.drawn),
        }
        if pool.ordered:
            info["positions"] = ordered_positions(seqs, pool.size, pool.drawn)
        else:
            info["structure"] = structure_stats(seqs, pool.size, pool.drawn)
            info["order_stats"] = order_stats(seqs, pool.size, pool.drawn)
        info["serial"] = serial_stats(seqs, pool.size, pool.drawn)
        if idx == 0 and pool.drawn < pool.size:
            info["transitions"] = transitions_from_last(seqs, pool.size, pool.drawn)
            info["markov"] = markov_test(seqs, pool.size, pool.drawn)
            info["pairs"] = top_combinations(seqs, pool.size, pool.drawn, 2)
            info["triples"] = top_combinations(seqs, pool.size, pool.drawn, 3)
            if pool.drawn <= MAX_TUPLE_DRAWN:
                info["quads"] = top_combinations(seqs, pool.size, pool.drawn, 4)
                info["quints"] = top_combinations(seqs, pool.size, pool.drawn, 5)
            if not pool.ordered:
                info["last_draw"] = last_draw_profile(seqs, pool.size, pool.drawn)
            info["model"] = _original(game, pool, seqs, draws, ctx)
            info["backtest"] = walk_forward(seqs, pool.size, pool.drawn, default_pick(pool),
                                            max_steps=backtest_steps)
        pools[pool.name] = info
    return {"draws": len(draws), "pools": pools}


def build_analysis(game: Game, draws: Sequence[Draw], backtest_steps: int) -> dict:
    day = datetime.now(ZoneInfo("Europe/Prague")).weekday()
    slices = {"all": analyze_slice(game, draws, backtest_steps, SliceContext(draws, None, day))}
    by_slot: dict[str, list[Draw]] = {}
    for d in draws:
        if d.slot:
            by_slot.setdefault(d.slot, []).append(d)
    if not game.quick:
        for slot in game.slots:
            if by_slot.get(slot):
                slices[slot] = analyze_slice(game, by_slot[slot], backtest_steps, SliceContext(draws, slot, day))
    main = game.main
    slot_seqs = {s: _pool_seqs(v, main.name) for s, v in by_slot.items()}
    slot_cmp = compare_slots(slot_seqs, main.size, main.drawn) if len(by_slot) > 1 else None
    dated = [d for d in draws if main.name in d.numbers]
    calendar = calendar_stats([d.numbers[main.name] for d in dated], [d.drawn_at for d in dated],
                              main.size, main.drawn)
    return {
        "game": game.slug,
        "computed_at": utcnow().isoformat(timespec="seconds") + "Z",
        "draws_count": len(draws),
        "first_draw_at": draws[0].drawn_at.isoformat(timespec="minutes") if draws else None,
        "last_draw_at": draws[-1].drawn_at.isoformat(timespec="minutes") if draws else None,
        "last_draws": [serialize_draw(d) for d in draws[-10:][::-1]],
        "slot_comparison": slot_cmp,
        "slot_structure": slot_structure(slot_seqs, main.size, main.drawn) if len(by_slot) > 1 else None,
        "calendar": calendar,
        "free_markov": ({s: markov_top(slot_seqs[s]) for s in game.slots if len(slot_seqs.get(s, [])) > 1}
                        if len(slot_seqs) > 1 else {"all": markov_top(_pool_seqs(draws, main.name))}),
        "match_odds": {p.name: {"ticket": min(p.drawn, 10), "rows": match_odds(p.size, p.drawn, min(p.drawn, 10))}
                       for p in game.pools if not p.ordered},
        "slices": slices,
    }


def compute_and_store(db: Session, game: Game) -> Analysis | None:
    settings = get_settings()
    started = time.monotonic()
    draws = load_draws(db, game, settings.analysis_max_draws)
    if not draws:
        log.warning("%s: no draws, skipping analysis", game.slug)
        return None
    data = build_analysis(game, draws, settings.backtest_max_steps)
    row = Analysis(game=game.slug, draws_count=len(draws), data=data)
    db.add(row)
    db.commit()
    _prune(db, game.slug)
    log.info("%s: analysis of %d draws in %.1fs", game.slug, len(draws), time.monotonic() - started)
    return row


def _prune(db: Session, slug: str) -> None:
    keep = select(Analysis.id).where(Analysis.game == slug).order_by(Analysis.computed_at.desc(),
                                                                     Analysis.id.desc()).limit(KEEP_ANALYSES)
    keep_ids = set(db.scalars(keep).all())
    db.execute(delete(Analysis).where(Analysis.game == slug, Analysis.id.not_in(keep_ids)))
    db.commit()


def latest_analysis(db: Session, slug: str) -> Analysis | None:
    stmt = (select(Analysis).where(Analysis.game == slug)
            .order_by(Analysis.computed_at.desc(), Analysis.id.desc()).limit(1))
    return db.scalars(stmt).first()


def free_view(data: dict) -> dict:
    """Public subset: last draws, top/bottom numbers and the uniformity test."""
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
                "teaser": _teaser(info),
            }
        slices[name] = {"draws": sl["draws"], "pools": pools}
    weekday = (data.get("calendar") or {}).get("weekday")
    return {k: data.get(k) for k in ("game", "computed_at", "draws_count", "first_draw_at",
                                     "last_draw_at", "last_draws", "free_markov")} | {
        "slices": slices, "weekday": weekday}


def _teaser(info: dict) -> dict | None:
    """Odd/even distribution and sums: the free sample of the structure analyses."""
    structure = info.get("structure")
    if not structure:
        return None
    odd = structure["odd"]
    return {"odd": {k: odd[k] for k in ("rows", "p", "mean", "mean_expected")},
            "sum": {k: info["sums"].get(k) for k in ("sum_mean", "sum_mean_expected", "sum_sd", "sum_sd_expected")}}


TOP_LEVEL_PRO = ("slot_comparison", "slot_structure", "calendar", "match_odds", "free_markov")


def pro_view(data: dict, slice_name: str) -> dict | None:
    sl = data["slices"].get(slice_name)
    if sl is None:
        return None
    return {"game": data["game"], "computed_at": data["computed_at"], "slice": slice_name,
            **{k: data.get(k) for k in TOP_LEVEL_PRO}, "orthogonal": _orthogonal(data), **sl}


def _orthogonal(data: dict) -> dict:
    """Card 17 shows one block per draw time (or one block for games without draw times)."""
    names = [n for n in data["slices"] if n != "all"] or ["all"]
    out = {}
    for name in names:
        pools = data["slices"][name]["pools"]
        model = next(iter(pools.values())).get("model") if pools else None
        if model:
            out[name] = model["orthogonal"]
    return out
