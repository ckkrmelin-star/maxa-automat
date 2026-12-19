"""Registr metod výběru čísel pro generátor.

Každá metoda odpovídá kartě, která vybírá čísla (registr `app.karty`), a používá její parametry:
schéma, rozsahy i výchozí hodnoty (z konfigurace karty pro danou loterii). Metoda je čistá funkce
historie tahů → seřazený výběr čísel, takže ji lze stejně spustit na aktuální data i v každém
kroku zpětného testu (vidí vždy jen tahy před testovaným tahem).
"""
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from app.games import Hra
from app.karty.registr import KARTY
from app.karty.zaklad import ChybaParametru, Parametr
from app.stats.report import horka_a_opozdena, spocitej_dvojice_a_trojice, vyber_z_vazeb
from app.stats.wave import ParametryModelu, radky_cisel, turnaj

# Parametry modelu po číslech, které ovlivňují pořadí (počet vybíraných čísel určuje generátor sám).
MODEL = ("ema", "okno_kratke", "okno_stredni", "okno_dlouhe", "okno_momentum", "zmrzle_mezera", "hazard_vyhlazeni")
# Metriky modelu, které se ukazují v rozboru „proč“ u každého vybraného čísla.
POLE_ROZBORU = ("rezim", "skore", "repScore", "hlasy", "ema", "mom", "gap", "avgGap", "hazard", "mkvHits", "c20",
                "c100", "cAll")
ZMRZLE = "ZMRZLÉ"

Vyber = tuple[list[int], dict[int, dict]]  # (čísla v pořadí síly, rozbor čísla -> metriky)


@dataclass(frozen=True)
class Metoda:
    """Jedna metoda výběru: karta (zdroj parametrů), použité parametry karty a funkce pořadí."""

    klic: str
    nazev: str
    popis: str
    karta: str
    parametry: tuple[str, ...]
    poradi: Callable[[Sequence[Sequence[int]], int, int, int, dict], Vyber]
    vlastni: tuple[Parametr, ...] = ()  # parametry jen generátoru (např. strategie turnaje)
    min_tazenych: int = 1  # nejmenší počet tažených čísel osudí, pro které metoda dává smysl
    min_pocet: int = 1

    def schema(self, hra: Hra) -> list[Parametr]:
        """Parametry metody: vybrané parametry karty a vlastní parametry generátoru."""
        karta = KARTY[self.karta]
        return [p for p in karta.parametry if p.nazev in self.parametry] + list(self.vlastni)

    def vychozi(self, hra: Hra, ulozene: dict | None = None) -> dict:
        """Výchozí hodnoty: z konfigurace karty pro hru (`ulozene`), jinak z registru."""
        ulozene = ulozene or {}
        return {p.nazev: ulozene.get(p.nazev, p.vychozi_pro(hra)) for p in self.schema(hra)}

    def over(self, hra: Hra, hodnoty: dict | None, ulozene: dict | None = None) -> dict:
        """Ověří zadané parametry (neznámé odmítne) a doplní výchozí; chyba -> ChybaParametru."""
        hodnoty = hodnoty or {}
        known = {p.nazev: p for p in self.schema(hra)}
        unknown = sorted(set(hodnoty) - set(known))
        if unknown:
            raise ChybaParametru(f"Neznámé parametry: {', '.join(unknown)}.")
        out = self.vychozi(hra, ulozene)
        for name, value in hodnoty.items():
            out[name] = known[name].over(value)
        return out


def _radky(seqs: Sequence[Sequence[int]], size: int, drawn: int, pocet: int, p: dict) -> tuple[list[dict], dict]:
    pm = ParametryModelu(pick=pocet, **{k: p[k] for k in MODEL})
    return radky_cisel(seqs, size, drawn, pocet, pm)


def _mapa(rows: list[dict]) -> dict[int, dict]:
    return {r["c"]: r for r in rows}


def _aktivni_napred(serazene: list[dict]) -> list[int]:
    """Čísla mimo režim ZMRZLÉ v daném pořadí, zmrzlá až za nimi (jako výběr z `active` v modelu vlny)."""
    return [r["c"] for r in serazene if r["rezim"] != ZMRZLE] + [r["c"] for r in serazene if r["rezim"] == ZMRZLE]


def _ziva_vlna(seqs, size, drawn, pocet, p) -> Vyber:
    rows, _ = _radky(seqs, size, drawn, pocet, p)
    return _aktivni_napred(sorted(rows, key=lambda r: -r["skore"])), _mapa(rows)


def _krizovy(seqs, size, drawn, pocet, p) -> Vyber:
    rows, _ = _radky(seqs, size, drawn, pocet, p)
    return [r["c"] for r in sorted(rows, key=lambda r: (-r["hlasy"], -r["repScore"]))], _mapa(rows)


def _spojeny(seqs, size, drawn, pocet, p) -> Vyber:
    rows, _ = _radky(seqs, size, drawn, pocet, p)
    order = sorted(rows, key=lambda r: -(r["skore"] + r["repScore"] * 0.65 + r["hlasy"] * 2.2))
    return _aktivni_napred(order), _mapa(rows)


def _ortogonalni(seqs, size, drawn, pocet, p) -> Vyber:
    """Třetina podle EMA, třetina podle Markovových zásahů, zbytek podle nejdelší mezery (pro 9 čísel 3+3+3)."""
    rows, _ = _radky(seqs, size, drawn, pocet, p)
    n1 = (pocet + 2) // 3
    n2 = (pocet - n1 + 1) // 2
    t1 = [r["c"] for r in sorted(rows, key=lambda r: (-r["ema"], -r["skore"]))[:n1]]
    t2 = [r["c"] for r in sorted((r for r in rows if r["c"] not in t1),
                                 key=lambda r: (-r["mkvHits"], -r["repScore"]))[:n2]]
    used = set(t1) | set(t2)
    t3 = [r["c"] for r in sorted((r for r in rows if r["c"] not in used), key=lambda r: (-r["gap"], -r["hazard"]))]
    return (t1 + t2 + t3)[:pocet], _mapa(rows)


def _turnaj(seqs, size, drawn, pocet, p) -> Vyber:
    rows, mats = _radky(seqs, size, drawn, pocet, p)
    strategie = next(t for t in turnaj(rows, mats["cooc"], pocet) if t["kod"] == p["strategie"])
    return list(strategie["osmicka"]), _mapa(rows)


def _podle(klic: str):
    """Pořadí podle jednoho sloupce modelu (sestupně, při shodě menší číslo)."""
    def poradi(seqs, size, drawn, pocet, p) -> Vyber:
        rows, _ = _radky(seqs, size, drawn, pocet, p)
        return [r["c"] for r in sorted(rows, key=lambda r: (-r[klic], r["c"]))], _mapa(rows)
    return poradi


def _finalni(seqs, size, drawn, pocet, p) -> Vyber:
    """Finální desítka: vážené sjednocení dvojic a trojic krátkého, dlouhého horizontu a celé historie."""
    recent = [sorted(d) for d in reversed(seqs)]
    hot, delayed = horka_a_opozdena(recent, size)
    sums_p: dict[tuple, int] = {}
    sums_t: dict[tuple, int] = {}
    for sample in (recent[:p["horizont_kratky"]], recent[:p["horizont_dlouhy"]], recent):
        p_d, t_d = spocitej_dvojice_a_trojice(sample)
        for k, v in t_d.items():
            sums_t[k] = sums_t.get(k, 0) + v
        for k, v in p_d.items():
            sums_p[k] = sums_p.get(k, 0) + v
    vysl = vyber_z_vazeb(sums_p, sums_t, hot, delayed, pocet)
    role: dict[int, dict] = {}
    for c in vysl["trojice"]:
        role[c] = {"role": "trojice", "spolecne": sums_t.get(tuple(sorted(vysl["trojice"])), 0)}
    for d in vysl["dvojice"]:
        for c in d:
            role[c] = {"role": "dvojice", "spolecne": sums_p.get(tuple(sorted(d)), 0)}
    for c in vysl["solo"]:
        role[c] = {"role": "sólo (nejdelší mezera)"}
    for c in vysl["cisla"]:
        role.setdefault(c, {"role": "doplnění (nejčastější)"})
    return vysl["cisla"][:pocet], role


STRATEGIE = Parametr("strategie", "vyber", "T1", "Strategie turnaje (T1 vazby, T2 HOT, T3 COLD, T4 hybrid, "
                     "T5 kitchen sink)", moznosti=("T1", "T2", "T3", "T4", "T5"))

METODY: dict[str, Metoda] = {m.klic: m for m in (
    Metoda("ziva_vlna", "Živá Vlna & Momentum", "Nejvyšší skóre vlny (EMA, momentum, přechody, hazard), "
           "zmrzlá čísla až nakonec.", "ziva_vlna", MODEL, _ziva_vlna),
    Metoda("krizovy_prunik", "Křížový průnik (hlasování 8 metrik)", "Nejvíc hlasů z 8 dílčích metrik, při shodě "
           "vyšší skóre reportu.", "krizovy_prunik", MODEL, _krizovy),
    Metoda("spojeny_prunik", "Spojený průnik (Vlna + Report)", "Součet skóre vlny, reportu a hlasů bez zmrzlých "
           "čísel.", "spojeny_prunik", MODEL, _spojeny),
    Metoda("ortogonalni_rozpis", "Ortogonální rozpis", "Třetina čísel podle EMA, třetina podle přechodů po "
           "posledním tahu, zbytek podle nejdelší mezery.", "ortogonalni_rozpis", MODEL, _ortogonalni),
    Metoda("turnaj", "Turnaj strategií (T1–T5)", "Jedna ze strategií turnaje.", "turnaj", MODEL, _turnaj,
           vlastni=(STRATEGIE,)),
    Metoda("finalni_desitka", "Finální desítka (vazby dvojic a trojic)", "Nejsilnější trojice a dvojice "
           "ze tří horizontů, sólo s nejdelší mezerou, doplněno nejčastějšími čísly.", "finalni_desitka",
           ("horizont_kratky", "horizont_dlouhy"), _finalni, min_tazenych=3, min_pocet=4),
    Metoda("hazard", "Nejvyšší hazard", "Empirická míra ukončení aktuální mezery.", "hazard", MODEL,
           _podle("hazard")),
    Metoda("ema_momentum", "Nejsilnější EMA", "Exponenciální klouzavý průměr výskytu.", "ema_momentum", MODEL,
           _podle("ema")),
    Metoda("nejdelsi_mezery", "Nejdelší aktuální mezery", "Čísla, která nejdéle nepadla.", "nejdelsi_mezery",
           MODEL, _podle("gap")),
    Metoda("prechody_markov", "Přechody po posledním tahu", "Nejčastější následníci čísel posledního tahu "
           "(Markov 1. řádu).", "prechody_markov", MODEL, _podle("mkvHits")),
    Metoda("cetnosti_retezce", "Nejčastější čísla", "Nejvyšší četnost v historii okna.", "cetnosti_retezce",
           MODEL, _podle("cAll")),
)}
ZALOZNI = "cetnosti_retezce"  # pro doplňková osudí, kde zvolená metoda nedává smysl


def metoda_pro_osudi(metoda: Metoda, drawn: int, pocet: int) -> Metoda:
    """Metoda použitá na osudí: zvolená, nebo záložní, když pro osudí nedává smysl."""
    if drawn < metoda.min_tazenych or pocet < metoda.min_pocet:
        return METODY[ZALOZNI]
    return metoda


def rozbor_cisla(metoda: Metoda, c: int, poradi: int, info: dict | None) -> dict:
    """Řádek rozboru jednoho vybraného čísla: pořadí a metriky, ze kterých metoda vycházela."""
    info = info or {}
    out = {"c": c, "poradi": poradi}
    if "role" in info:
        return out | {k: info[k] for k in ("role", "spolecne") if k in info}
    return out | {k: info[k] for k in POLE_ROZBORU if k in info}
