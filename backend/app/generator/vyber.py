"""Výběr čísel zvolenou metodou a postupný zpětný test přesně téhož pravidla proti náhodnému výběru.

V kroku t vidí metoda jen `okno` tahů před tahem t (stejně jako u aktuálního výběru, který vidí
posledních `okno` tahů). Zásahy se porovnávají s přesným hypergeometrickým rozdělením náhodného
výběru stejné velikosti. Výpočet je omezený rozpočtem práce, aby jeden požadavek netrval dlouho.
"""
import math
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass
from threading import Lock

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.games import Hra, Osudi
from app.generator import UPOZORNENI
from app.generator.metody import METODY, Metoda, metoda_pro_osudi, rozbor_cisla
from app.karty.konfigurace import nacti_konfiguraci
from app.karty.zaklad import ChybaParametru
from app.models import Draw
from app.stats.hypothesis import (
    dvoustranna_normalni_p,
    hypergeometricka_pravdepodobnost,
    interval_spolehlivosti_prumeru,
)

MIN_HISTORIE = 30  # nejméně tahů, které metoda v jednom kroku vidí
OKNO = (50, 2000, 500)  # (min, max, výchozí) počet tahů historie, které metoda vidí
KROKY = (10, 300, 100)  # (min, max, výchozí) počet testovaných tahů
ROZPOCET_PRACE = 25_000_000  # kroky × okno × (velikost osudí + tažených²): zhruba 1–3 s výpočtu
MAX_POCET = 30


@dataclass(frozen=True)
class Zadani:
    """Ověřené zadání výběru."""

    metoda: Metoda
    parametry: dict
    pocet: int
    okno: int
    kroky: int
    cas_tahu: str | None
    pocty: dict[str, int]  # osudí -> počet vybíraných čísel


def _rozsah(nazev: str, hodnota: int | None, meze: tuple[int, int, int]) -> int:
    lo, hi, vychozi = meze
    hodnota = vychozi if hodnota is None else hodnota
    if not lo <= hodnota <= hi:
        raise ChybaParametru(f"{nazev}: hodnota musí být v rozsahu {lo}–{hi}.")
    return hodnota


def max_pocet(pool: Osudi) -> int:
    """Kolik čísel osudí lze nejvýše vybrat (méně než celé osudí, nejvýše MAX_POCET)."""
    return max(1, min(MAX_POCET, pool.size - 1))


def ulozene_parametry(db: Session, hra: Hra, metoda: Metoda) -> dict:
    """Parametry karty metody z konfigurace karet hry (výchozí hodnoty generátoru)."""
    return next((n.params for n in nacti_konfiguraci(db, hra) if n.klic == metoda.karta), {})


def over_zadani(hra: Hra, metoda_klic: str, parametry: dict | None, pocet: int | None, okno: int | None,
                kroky: int | None, cas_tahu: str | None, pocty: dict[str, int] | None,
                ulozene: dict | None = None) -> Zadani:
    """Ověří zadání výběru; chyba -> ChybaParametru (zpráva pro uživatele)."""
    metoda = METODY.get(metoda_klic)
    if metoda is None:
        raise ChybaParametru("Neznámá metoda.")
    hlavni = hra.hlavni_osudi
    if hlavni.drawn < metoda.min_tazenych:
        raise ChybaParametru("Tato metoda pro zvolenou loterii nedává smysl.")
    pocet = _rozsah("Počet čísel", pocet, (max(1, metoda.min_pocet), max_pocet(hlavni), min(8, max_pocet(hlavni))))
    if cas_tahu is not None and cas_tahu not in hra.slots:
        raise ChybaParametru("Neznámý čas tahu.")
    out_pocty = {hlavni.name: pocet}
    for pool in hra.pools[1:]:
        n = (pocty or {}).get(pool.name, pool.drawn)
        out_pocty[pool.name] = _rozsah(pool.label, n, (1, max_pocet(pool), pool.drawn))
    return Zadani(metoda, metoda.over(hra, parametry, ulozene), pocet, _rozsah("Okno historie", okno, OKNO),
                  _rozsah("Kroky zpětného testu", kroky, KROKY), cas_tahu, out_pocty)


def nacti_posloupnosti(db: Session, hra: Hra, cas_tahu: str | None, limit: int) -> tuple[dict[str, list], Draw | None]:
    """Posledních `limit` tahů (volitelně jen jednoho času tahu): osudí -> seřazená čísla, a poslední tah."""
    stmt = select(Draw).where(Draw.game == hra.slug)
    if cas_tahu:
        stmt = stmt.where(Draw.slot == cas_tahu)
    rows = list(reversed(db.scalars(stmt.order_by(Draw.drawn_at.desc(), Draw.line.desc()).limit(limit)).all()))
    seqs = {p.name: [sorted(d.numbers[p.name]) for d in rows if p.name in d.numbers] for p in hra.pools}
    return seqs, (rows[-1] if rows else None)


def nahodna_zakladna(size: int, drawn: int, pocet: int) -> dict:
    """Přesné rozdělení zásahů náhodného výběru `pocet` čísel (hypergeometrické)."""
    pmf = [hypergeometricka_pravdepodobnost(size, drawn, pocet, m) for m in range(min(pocet, drawn) + 1)]
    mean = pocet * drawn / size
    sd = math.sqrt(sum((m - mean) ** 2 * p for m, p in enumerate(pmf)))
    return {"pmf": pmf, "mean": mean, "sd": sd}


def kroky_v_rozpoctu(pool: Osudi, okno: int, kroky: int) -> int:
    """Počet kroků zpětného testu, který se vejde do rozpočtu práce."""
    za_krok = okno * (pool.size + pool.drawn * pool.drawn)
    return max(1, min(kroky, ROZPOCET_PRACE // max(1, za_krok)))


def zpetny_test(metoda: Metoda, seqs: Sequence[Sequence[int]], pool: Osudi, pocet: int, p: dict, okno: int,
                kroky: int) -> dict | None:
    """Postupný zpětný test pravidla: průměr zásahů, podíly ≥1 / ≥2 zásahů a srovnání s náhodou."""
    n = len(seqs)
    povolene = kroky_v_rozpoctu(pool, okno, kroky)
    steps = min(povolene, n - MIN_HISTORIE)
    if steps < 5:
        return None
    hits: list[int] = []
    for t in range(n - steps, n):
        chosen, _ = metoda.poradi(seqs[max(0, t - okno):t], pool.size, pool.drawn, pocet, p)
        target = set(seqs[t])
        hits.append(sum(1 for x in chosen[:pocet] if x in target))
    base = nahodna_zakladna(pool.size, pool.drawn, pocet)
    mean = sum(hits) / steps
    lo, hi = interval_spolehlivosti_prumeru(mean, base["sd"], steps)
    z = (mean - base["mean"]) / (base["sd"] / math.sqrt(steps)) if base["sd"] else 0.0
    pmf = base["pmf"]
    nahoda1 = 1 - pmf[0]
    nahoda2 = nahoda1 - (pmf[1] if len(pmf) > 1 else 0.0)
    return {
        "kroky": steps, "okno": okno, "omezeno": steps < kroky,
        "prumer": round(mean, 4), "ci95": [round(lo, 4), round(hi, 4)], "nahoda_prumer": round(base["mean"], 4),
        "z": round(z, 2), "p": round(dvoustranna_normalni_p(z), 4),
        "zasah1_pct": round(100 * sum(1 for h in hits if h >= 1) / steps, 1),
        "nahoda_zasah1_pct": round(100 * nahoda1, 1),
        "zasah2_pct": round(100 * sum(1 for h in hits if h >= 2) / steps, 1),
        "nahoda_zasah2_pct": round(100 * nahoda2, 1),
        "max": max(hits),
        "rozdeleni": [{"zasahu": m, "pozorovano": hits.count(m), "ocekavano": round(steps * pr, 2)}
                      for m, pr in enumerate(pmf)],
    }


def _vyber_osudi(metoda: Metoda, seqs: list, pool: Osudi, pocet: int, p: dict, okno: int, kroky: int) -> dict:
    if len(seqs) < MIN_HISTORIE:
        raise ChybaParametru(f"{pool.label}: málo tahů pro výběr (potřeba aspoň {MIN_HISTORIE}).")
    chosen, info = metoda.poradi(seqs[-okno:], pool.size, pool.drawn, pocet, p)
    chosen = chosen[:pocet]
    return {"osudi": pool.name, "label": pool.label, "size": pool.size, "drawn": pool.drawn,
            "metoda": metoda.klic, "cisla": chosen, "serazena": sorted(chosen),
            "rozbor": [rozbor_cisla(metoda, c, i + 1, info.get(c)) for i, c in enumerate(chosen)],
            "zpetny_test": zpetny_test(metoda, seqs, pool, pocet, p, okno, kroky)}


_PAMET: OrderedDict[tuple, dict] = OrderedDict()
_ZAMEK = Lock()
VELIKOST_PAMETI = 64


def _klic_pameti(hra: Hra, z: Zadani, posledni: Draw | None) -> tuple:
    return (hra.slug, z.metoda.klic, tuple(sorted(z.parametry.items())), z.pocet, z.okno, z.kroky, z.cas_tahu,
            tuple(sorted(z.pocty.items())), posledni.id if posledni else None)


def vyber(db: Session, hra: Hra, z: Zadani) -> dict:
    """Vybraná čísla každého osudí, rozbor a zpětný test; výsledky se pamatují do dalšího tahu."""
    seqs, posledni = nacti_posloupnosti(db, hra, z.cas_tahu, z.okno + z.kroky)
    klic = _klic_pameti(hra, z, posledni)
    with _ZAMEK:
        if klic in _PAMET:
            _PAMET.move_to_end(klic)
            return _PAMET[klic]
    osudi = []
    for pool in hra.pools:
        pocet = z.pocty[pool.name]
        metoda = metoda_pro_osudi(z.metoda, pool.drawn, pocet) if pool is not hra.hlavni_osudi else z.metoda
        p = z.parametry if metoda is z.metoda else metoda.vychozi(hra)
        osudi.append(_vyber_osudi(metoda, seqs[pool.name], pool, pocet, p, z.okno, z.kroky))
    out = {
        "hra": hra.slug, "metoda": {"klic": z.metoda.klic, "nazev": z.metoda.nazev},
        "parametry": z.parametry, "pocet": z.pocet, "okno": z.okno, "kroky": z.kroky, "cas_tahu": z.cas_tahu,
        "tahu": len(seqs[hra.hlavni_osudi.name]),
        "posledni_tah": posledni.drawn_at.isoformat(timespec="minutes") if posledni else None,
        "osudi": osudi, "upozorneni": UPOZORNENI,
    }
    with _ZAMEK:
        _PAMET[klic] = out
        while len(_PAMET) > VELIKOST_PAMETI:
            _PAMET.popitem(last=False)
    return out
