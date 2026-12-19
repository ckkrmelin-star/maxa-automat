"""Assembles the data of the original app's cards (index.html cards #1-#28) for one slice."""
from collections.abc import Sequence
from datetime import datetime

from app.stats.audit import model_audit
from app.stats.daily import daily_analysis, last_draw_table
from app.stats.report import advanced, final_ten
from app.stats.wave import orthogonal_split, wave_model

MAX_MODEL_WORK = 6_000_000  # n * k^2 increments for the transition and co-occurrence matrices


def original_cards(seqs: Sequence[Sequence[int]], dates: Sequence[datetime], size: int, drawn: int, pick: int, *,
                   all_seqs: Sequence[Sequence[int]], same_seqs: Sequence[Sequence[int]] | None,
                   cloud: bool, target_day: int, target_slot: str | None) -> dict | None:
    """`cloud`: the slice of all draws (the original took cards 4, 18, 20-22 from vypocet.py there)."""
    if len(seqs) < 30 or drawn >= size:
        return None
    limit = max(500, MAX_MODEL_WORK // (drawn * drawn))
    seqs = [sorted(d) for d in seqs[-limit:]]
    dates = list(dates[-limit:])
    model, _ = wave_model(seqs, size, drawn, pick)
    model["orthogonal"] = orthogonal_split(model)
    model["audit"] = model_audit(seqs, size, drawn, pick)
    if model["audit"]:
        current = current_picks(model)
        for row in model["audit"]["rows"]:
            row["current"] = current[row["key"]]
    model["daily"] = daily_analysis(model, seqs, dates, size, drawn, target_day, target_slot or "")
    model["last_table"] = last_draw_table(model["rows"], seqs[-1], [sorted(d) for d in all_seqs[-limit:]],
                                          [sorted(d) for d in same_seqs[-limit:]] if same_seqs is not None else None,
                                          size, drawn)
    model["final"] = final_ten(seqs, size, drawn, pick)
    model["advanced"] = advanced(seqs, size, drawn, cloud)
    model["target_slot"] = target_slot
    return model


def current_picks(model: dict) -> dict[str, list[int]]:
    """The audited rules applied to the whole slice (original `aktPredsMap`)."""
    pick = model["pick"]
    rows = {r["c"]: r for r in model["rows"]}
    active = [rows[c] for c in model["active"]]
    ema3 = [r["c"] for r in sorted(active, key=lambda r: -r["ema"])[:3]]
    mkv3 = [r["c"] for r in sorted((r for r in active if r["c"] not in ema3), key=lambda r: -r["mkvHits"])[:3]]
    cold3 = [r["c"] for r in sorted((r for r in model["rows"] if r["c"] not in ema3 + mkv3),
                                    key=lambda r: -r["gap"])[:3]]
    t = {x["kod"]: x["osmicka"] for x in model["tournament"]}
    return {"vlna": sorted(model["active"][:pick]), "rep": sorted(model["byRep"][:pick]),
            "combo": sorted(model["byCombo"][:pick]), "orto9": sorted(ema3 + mkv3 + cold3),
            "cold": t["T3"], "ksink": t["T5"]}
