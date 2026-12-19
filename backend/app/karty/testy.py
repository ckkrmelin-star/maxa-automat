"""Karty bloku „Statistické testy z původního reportu“ (rovnoměrnost, struktura, nezávislost).

Karty po osudích vrací `{"osudi": [{"name": …, …}]}` — jednu položku za každé osudí, pro které
test dává smysl.
"""
from app.games import Hra, Osudi
from app.karty.spolecne import ma_model, top
from app.karty.zaklad import Karta, KontextVyrezu, Parametr
from app.stats.descriptive import poradi_na_pozicich, statistiky_souctu
from app.stats.lastdraw import profil_posledniho_tahu
from app.stats.positional import poradove_statistiky
from app.stats.relations import nejcastejsi_kombinace, prechody_z_posledniho, testuj_markov
from app.stats.structure import statistiky_struktury
from app.stats.temporal import (
    nedavne_vs_historie,
    prekryv_se_zpozdenim,
    serie_souctu,
    seriova_struktura,
    statistiky_mezer,
    trendy_cisel,
)

MAX_TUPLE_DRAWN = 7  # čtveřice a pětice jen u her typu loto (k <= 7)
MIN_SERIOVE = 50  # sériové testy potřebují aspoň tolik tahů


def _struktura(ctx: KontextVyrezu, pool: Osudi) -> dict | None:
    return ctx.pamet(("struktura", pool.name), lambda: statistiky_struktury(
        ctx.posloupnosti(pool), pool.size, pool.drawn))


def _po_osudich(vyber, jen=lambda pool: True):
    """Karta po osudích: `vyber(ctx, pool, p)` vrací data jednoho osudí nebo None."""
    def vypocet(ctx: KontextVyrezu, p: dict) -> dict | None:
        out = []
        for pool in ctx.game.pools:
            if not jen(pool) or not ctx.posloupnosti(pool):
                continue
            data = vyber(ctx, pool, p)
            if data is not None:
                out.append({"name": pool.name, **data})
        return {"osudi": out} if out else None
    return vypocet


def _cast_struktury(klic: str):
    def vyber(ctx: KontextVyrezu, pool: Osudi, _p: dict) -> dict | None:
        s = _struktura(ctx, pool)
        if not s or klic not in s:
            return None
        out = {klic: s[klic]}
        if klic == "sum_classes":
            out["sums"] = statistiky_souctu(ctx.posloupnosti(pool), pool.size, pool.drawn)
        return out
    return vyber


def _seriove(fn):
    """Sériový test jen pro osudí s aspoň MIN_SERIOVE tahy."""
    def vyber(ctx: KontextVyrezu, pool: Osudi, p: dict) -> dict | None:
        seqs = ctx.posloupnosti(pool)
        return fn(seqs, pool, p) if len(seqs) >= MIN_SERIOVE else None
    return vyber


def _opakovani(seqs, pool, p):
    lags = prekryv_se_zpozdenim(seqs, pool.size, pool.drawn, p["max_odstup"]) if pool.drawn < pool.size else []
    return {"lags": lags, "max_odstup": p["max_odstup"]} if lags else None


def _trendy(seqs, pool, p):
    nt = trendy_cisel(seqs, pool.size, p["top"]) if pool.drawn < pool.size else None
    return {"number_trends": nt} if nt else None


def _mezery(seqs, pool, p):
    g = statistiky_mezer(seqs, pool.size, pool.drawn, p["tridy_hazardu"])
    return {"gaps": g} if g else None


def _navaznost(seqs, pool, _p):
    ss = seriova_struktura(seqs, pool.size, pool.drawn)
    w = nedavne_vs_historie(seqs, pool.size, pool.drawn) if pool.drawn < pool.size else []
    return {"structure_serial": ss, "windows": w} if ss or w else None


def _hlavni(fn):
    """Test jen pro hlavní osudí."""
    def vypocet(ctx: KontextVyrezu, p: dict):
        pool = ctx.game.hlavni_osudi
        return fn(ctx.posloupnosti(pool), pool, p)
    return vypocet


def _neusporadane(hra: Hra) -> bool:
    return any(not p.ordered for p in hra.pools)


def _s_poradim(hra: Hra) -> bool:
    return any(p.ordered for p in hra.pools)


def _ntice(hra: Hra) -> bool:
    return ma_model(hra) and hra.hlavni_osudi.drawn <= MAX_TUPLE_DRAWN


def _loto(hra: Hra) -> bool:
    return ma_model(hra) and not hra.hlavni_osudi.ordered


def _karta(klic: str, nazev: str, fn, *params: Parametr, plati=_neusporadane) -> Karta:
    return Karta(klic, nazev, fn, params, plati=plati, sekce="testy")


def _kombinace(r: int):
    return lambda seqs, pool, p: nejcastejsi_kombinace(seqs, pool.size, pool.drawn, r, p["top"])


NEUSP = lambda pool: not pool.ordered  # noqa: E731

KARTY_ZACATEK = (
    _karta("poradi_na_pozicich", "Pořadí tažení: nejčastější čísla na pozici",
           _po_osudich(lambda ctx, pool, p: {"positions": poradi_na_pozicich(
               ctx.posloupnosti(pool), pool.size, pool.drawn, p["top"])}, lambda pool: pool.ordered),
           top(3, "Kolik čísel na pozici"), plati=_s_poradim),
    _karta("prechody_z_posledniho", "Přechody z posledního tahu",
           _hlavni(lambda seqs, pool, p: prechody_z_posledniho(seqs, pool.size, pool.drawn, p["top"])),
           top(5, "Kolik následníků každého čísla"), plati=ma_model),
    _karta("nejcastejsi_dvojice", "Nejčastější dvojice (Poisson + BH)", _hlavni(_kombinace(2)),
           top(10, "Kolik dvojic", hi=50), plati=ma_model),
    _karta("nejcastejsi_trojice", "Nejčastější trojice (Poisson + BH)", _hlavni(_kombinace(3)),
           top(10, "Kolik trojic", hi=50), plati=ma_model),
)

KARTY_STRUKTURY = (
    _karta("suda_licha", "Sudá a lichá čísla", _po_osudich(_cast_struktury("odd"), NEUSP)),
    _karta("nizka_vysoka", "Nízká a vysoká čísla", _po_osudich(_cast_struktury("low"), NEUSP)),
    _karta("soucet_tahu", "Součet tahu", _po_osudich(_cast_struktury("sum_classes"), NEUSP)),
    _karta("rozpeti", "Rozpětí (největší − nejmenší)", _po_osudich(_cast_struktury("range_classes"), NEUSP)),
    _karta("sousedni_cisla", "Sousední čísla", _po_osudich(_cast_struktury("consecutive"), NEUSP)),
    _karta("desitky", "Desítky čísel", _po_osudich(_cast_struktury("groups"), NEUSP)),
    _karta("poradove_statistiky", "Pořádkové statistiky a delta systém",
           _po_osudich(lambda ctx, pool, p: (lambda os: {"order_stats": os} if os else None)(poradove_statistiky(
               ctx.posloupnosti(pool), pool.size, pool.drawn, p["top"])), NEUSP),
           top(3, "Kolik nejčastějších čísel na pozici")),
    _karta("opakovani_cisel", "Opakování čísel z dřívějších tahů", _po_osudich(_seriove(_opakovani)),
           Parametr("max_odstup", "int", 10, "Největší testovaný odstup tahů", 1, 50), plati=lambda h: True),
    _karta("serie_a_trend", "Série a trend součtů",
           _po_osudich(_seriove(lambda seqs, pool, p: serie_souctu(seqs))), plati=lambda h: True),
    _karta("trend_cisel", "Trend výskytu jednotlivých čísel", _po_osudich(_seriove(_trendy)),
           top(5, "Kolik rostoucích a klesajících čísel"), plati=lambda h: True),
    _karta("mezery_a_hazard", "Rozdělení mezer a hazard", _po_osudich(_seriove(_mezery)),
           Parametr("tridy_hazardu", "int", 8, "Počet tříd délky mezery v tabulce hazardu", 2, 30),
           plati=lambda h: True),
    _karta("navaznost_struktury", "Návaznost struktury a nedávné okno", _po_osudich(_seriove(_navaznost)),
           plati=lambda h: True),
)

KARTY_HLAVNI_OSUDI = (
    _karta("markov_test", "Markovův řetězec 1. řádu: test pro každé číslo",
           _hlavni(lambda seqs, pool, p: testuj_markov(seqs, pool.size, pool.drawn, p["epochy"], p["top"])),
           Parametr("epochy", "int", 4, "Na kolik období se historie dělí", 1, 20),
           top(5, "Kolik nejsilnějších čísel karta ukazuje"), plati=ma_model),
    _karta("nejcastejsi_ctverice", "Nejčastější čtveřice", _hlavni(_kombinace(4)), top(10, "Kolik čtveřic", hi=50),
           plati=_ntice),
    _karta("nejcastejsi_petice", "Nejčastější pětice", _hlavni(_kombinace(5)), top(10, "Kolik pětic", hi=50),
           plati=_ntice),
    _karta("posledni_tah_teorie", "Poslední tah vs. teorie",
           _hlavni(lambda seqs, pool, p: profil_posledniho_tahu(seqs, pool.size, pool.drawn)), plati=_loto),
)
