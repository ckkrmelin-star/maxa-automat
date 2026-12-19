"""Sestaví data karet původní aplikace (karty #1–#28 v index.html) pro jeden výřez."""
from collections.abc import Sequence
from datetime import datetime

from app.stats.audit import audit_modelu
from app.stats.daily import denni_analyza, tabulka_posledniho_tahu
from app.stats.report import finalni_desitka, pokrocile_analyzy
from app.stats.wave import model_vlny, ortogonalni_rozpis

MAX_MODEL_WORK = 6_000_000  # n * k^2 přírůstků pro matice přechodů a spoluvýskytu


def puvodni_karty(seqs: Sequence[Sequence[int]], dates: Sequence[datetime], size: int, drawn: int, pick: int, *,
                  all_seqs: Sequence[Sequence[int]], same_seqs: Sequence[Sequence[int]] | None,
                  cloud: bool, target_day: int, target_slot: str | None) -> dict | None:
    """`cloud`: výřez všech tahů (původní aplikace tam brala karty 4, 18, 20–22 z vypocet.py)."""
    if len(seqs) < 30 or drawn >= size:
        return None
    limit = max(500, MAX_MODEL_WORK // (drawn * drawn))
    seqs = [sorted(d) for d in seqs[-limit:]]
    dates = list(dates[-limit:])
    model, _ = model_vlny(seqs, size, drawn, pick)
    model["orthogonal"] = ortogonalni_rozpis(model)
    model["audit"] = audit_modelu(seqs, size, drawn, pick)
    if model["audit"]:
        current = aktualni_vybery(model)
        for row in model["audit"]["rows"]:
            row["current"] = current[row["key"]]
    model["daily"] = denni_analyza(model, seqs, dates, size, drawn, target_day, target_slot or "")
    same = [sorted(d) for d in same_seqs[-limit:]] if same_seqs is not None else None
    model["last_table"] = tabulka_posledniho_tahu(model["rows"], seqs[-1], [sorted(d) for d in all_seqs[-limit:]],
                                                  same, size, drawn)
    model["final"] = finalni_desitka(seqs, size, drawn, pick)
    model["advanced"] = pokrocile_analyzy(seqs, size, drawn, cloud)
    model["target_slot"] = target_slot
    return model


def aktualni_vybery(model: dict) -> dict[str, list[int]]:
    """Auditovaná pravidla použitá na celý výřez (původní `aktPredsMap`)."""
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
