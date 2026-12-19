"""Rozpis vybraných čísel do sázek podle typu sázky (skupiny nebo sloupce) s omezením počtu sázek."""
import math
from dataclasses import dataclass
from itertools import combinations, product

from app.games import Hra
from app.generator.typy_sazek import NAZVY_SKUPIN, TypSazky, najdi_typ
from app.karty.zaklad import ChybaParametru

MAX_SAZEK = 5000
MAX_CISEL = 30
MAX_SKUPIN_VELIKOSTI = 20


@dataclass(frozen=True)
class NastaveniRozpisu:
    """Ověřené nastavení rozpisu (velikost = velikost skupiny/sloupce, zaruka = t u zkráceného rozpisu)."""

    typ: TypSazky
    rezim: str
    velikost: int | None = None
    struktura: tuple[tuple[int, int], ...] = ()  # (velikost skupiny, počet skupin)
    zaruka: int | None = None

    def data(self) -> dict:
        """Nastavení pro JSON (ukládá se u sady)."""
        return {"typ": self.typ.klic, "rezim": self.rezim, "velikost": self.velikost,
                "struktura": {str(k): v for k, v in self.struktura}, "zaruka": self.zaruka}


def over_nastaveni(hra: Hra, typ: str, rezim: str, velikost: int | None = None,
                   struktura: dict | None = None, zaruka: int | None = None) -> NastaveniRozpisu:
    """Ověří typ sázky, režim a jejich parametry; chyba -> ChybaParametru."""
    t = najdi_typ(hra.slug, typ)
    if t is None:
        raise ChybaParametru("Neznámý typ sázky pro tuto loterii.")
    if rezim not in t.rezimy:
        raise ChybaParametru("Tento režim rozpisu typ sázky nepodporuje.")
    if rezim == "struktura":
        try:
            skupiny = tuple(sorted(((int(k), int(v)) for k, v in (struktura or {}).items() if int(v)), reverse=True))
        except (TypeError, ValueError):
            raise ChybaParametru("Struktura: očekávány počty skupin podle velikosti.") from None
        if not skupiny:
            raise ChybaParametru("Struktura: zadejte aspoň jednu skupinu.")
        for k, v in skupiny:
            if k not in t.velikosti or not 0 < v <= MAX_SKUPIN_VELIKOSTI:
                raise ChybaParametru(f"Struktura: neplatná skupina {k} × {v}.")
        return NastaveniRozpisu(t, rezim, struktura=skupiny)
    velikost = velikost if velikost is not None else max(t.velikosti)
    if velikost not in t.velikosti:
        raise ChybaParametru(f"Velikost musí být jedna z hodnot {', '.join(map(str, t.velikosti))}.")
    if rezim == "zkraceny":
        if zaruka is None or not 2 <= zaruka < velikost:
            raise ChybaParametru(f"Záruka zkráceného rozpisu musí být 2–{velikost - 1}.")
        return NastaveniRozpisu(t, rezim, velikost, zaruka=zaruka)
    return NastaveniRozpisu(t, rezim, velikost)


def over_cisla(hra: Hra, cisla: dict, typ: TypSazky | None = None) -> dict[str, list[int]]:
    """Čísla osudí v pořadí výběru: v rozsahu osudí, bez opakování, nejvýše MAX_CISEL; jinak ChybaParametru."""
    pools = {p.name: p for p in hra.pools}
    out: dict[str, list[int]] = {}
    for name, values in (cisla or {}).items():
        pool = pools.get(name)
        if pool is None:
            raise ChybaParametru(f"Neznámé osudí: {name}.")
        if not isinstance(values, list) or len(values) > MAX_CISEL:
            raise ChybaParametru(f"{pool.label}: nejvýše {MAX_CISEL} čísel.")
        if any(isinstance(x, bool) or not isinstance(x, int) or not 1 <= x <= pool.size for x in values):
            raise ChybaParametru(f"{pool.label}: čísla musí být 1–{pool.size}.")
        if len(set(values)) != len(values):
            raise ChybaParametru(f"{pool.label}: čísla se nesmí opakovat.")
        out[name] = list(values)
    if not out.get(hra.hlavni_osudi.name):
        raise ChybaParametru("Chybí čísla hlavního osudí.")
    for name, k in (typ.doplnkova if typ else {}).items():
        if len(out.get(name, [])) < k:
            raise ChybaParametru(f"{pools[name].label}: vyberte aspoň {k}.")
    return out


def _over_pocet(pocet: int) -> None:
    if pocet > MAX_SAZEK:
        raise ChybaParametru(f"Rozpis by měl {pocet} sázek; nejvýše lze {MAX_SAZEK}. Zmenšete výběr.")


def _zisk(zaklad: list[tuple], x: int, nepokryte: set[tuple]) -> int:
    """Kolik nepokrytých t-tic přibude, když se k (t−1)-ticím sloupce přidá číslo x."""
    return sum(1 for c in zaklad if tuple(sorted((*c, x))) in nepokryte)


def zkraceny_rozpis(cisla: list[int], k: int, t: int, limit: int = MAX_SAZEK) -> list[list[int]]:
    """Hladový zkrácený rozpis: sloupce po k číslech, aby každá t-tice čísel ležela aspoň v jednom sloupci.

    Deterministický (nejmenší nepokrytá t-tice jako základ, při shodě menší číslo). Nad `limit` sloupců
    vyhodí ChybaParametru.
    """
    s = sorted(cisla)
    if len(s) <= k:
        return [s]
    nepokryte = set(combinations(s, t))
    sloupce: list[list[int]] = []
    while nepokryte:
        sloupec = set(min(nepokryte))
        while len(sloupec) < k:
            zaklad = list(combinations(sorted(sloupec), t - 1))
            sloupec.add(max((x for x in s if x not in sloupec),
                            key=lambda x, z=zaklad: (_zisk(z, x, nepokryte), -x)))
        hotovy = sorted(sloupec)
        sloupce.append(hotovy)
        nepokryte.difference_update(combinations(hotovy, t))
        if len(sloupce) > limit:
            _over_pocet(len(sloupce))
    return sloupce


def _doplnkove_kombinace(typ: TypSazky, cisla: dict[str, list[int]], jen_prvni: bool) -> list[dict[str, list[int]]]:
    """Kombinace čísel doplňkových osudí pro jeden sloupec (u jednoho tiketu jen první čísla)."""
    if not typ.doplnkova:
        return [{}]
    moznosti = []
    for name, k in (typ.doplnkova if typ else {}).items():
        vals = cisla[name]
        moznosti.append([(name, sorted(vals[:k]))] if jen_prvni
                        else [(name, list(c)) for c in combinations(sorted(vals), k)])
    return [dict(kombinace) for kombinace in product(*moznosti)]


def pocet_sazek(nast: NastaveniRozpisu, n: int, cisla: dict[str, list[int]]) -> int | None:
    """Počet sázek z `n` čísel hlavního osudí bez sestavení rozpisu (u zkráceného rozpisu None)."""
    extra = math.prod(math.comb(len(cisla[name]), k) for name, k in nast.typ.doplnkova.items())
    match nast.rezim:
        case "struktura":
            return sum(v for _, v in nast.struktura)
        case "vsechny":
            return math.comb(n, nast.velikost)
        case "plny":
            return math.comb(n, nast.velikost) * extra
        case "jeden":
            return 1
    return None


def rozepis(hra: Hra, cisla: dict[str, list[int]], nast: NastaveniRozpisu) -> list[dict]:
    """Seznam sázek: {cisla (hlavní osudí, seřazená), doplnkova, velikost, druh}; chyba -> ChybaParametru."""
    hlavni = cisla[hra.hlavni_osudi.name]
    n = len(hlavni)
    typ = nast.typ
    if nast.rezim == "struktura":
        potreba = sum(k * v for k, v in nast.struktura)
        if potreba > n:
            raise ChybaParametru(f"Struktura potřebuje {potreba} různých čísel, vybráno je {n}.")
        out, i = [], 0
        for k, v in nast.struktura:
            for _ in range(v):
                out.append({"cisla": sorted(hlavni[i:i + k]), "doplnkova": {}, "velikost": k, "druh": NAZVY_SKUPIN[k]})
                i += k
        return out
    k = nast.velikost
    if n < k:
        raise ChybaParametru(f"Pro velikost {k} vyberte aspoň {k} čísel.")
    druh = NAZVY_SKUPIN.get(k, "") if typ.druh == "skupiny" else f"sloupec {k}"
    if nast.rezim == "vsechny":
        _over_pocet(pocet_sazek(nast, n, cisla))
        return [{"cisla": list(c), "doplnkova": {}, "velikost": k, "druh": druh}
                for c in combinations(sorted(hlavni), k)]
    pocet = pocet_sazek(nast, n, cisla)
    if pocet is not None:
        _over_pocet(pocet)
    extra = _doplnkove_kombinace(typ, cisla, nast.rezim == "jeden")
    if nast.rezim == "jeden":
        sloupce = [sorted(hlavni[:k])]
    elif nast.rezim == "plny":
        sloupce = [list(c) for c in combinations(sorted(hlavni), k)]
    else:
        sloupce = zkraceny_rozpis(hlavni, k, nast.zaruka, MAX_SAZEK // len(extra))
        _over_pocet(len(sloupce) * len(extra))
    return [{"cisla": s, "doplnkova": e, "velikost": k, "druh": druh} for s in sloupce for e in extra]
