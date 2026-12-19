"""Sdílené mezivýsledky karet: model po číslech, audit, finální desítka, pokročilé analýzy.

Každý mezivýsledek se ukládá do paměti kontextu pod klíčem, který obsahuje jeho parametry.
Karty se stejnými parametry (výchozí stav) tak sdílejí jeden výpočet.
"""
from collections.abc import Sequence

from app.games import Hra, vychozi_pocet_vyberu
from app.karty.zaklad import KontextHry, KontextVyrezu, Parametr
from app.models import Draw
from app.stats.audit import audit_modelu
from app.stats.daily import denni_analyza, tabulka_posledniho_tahu
from app.stats.hypothesis import testuj_rovnomernost
from app.stats.original import MAX_MODEL_WORK, aktualni_vybery
from app.stats.report import finalni_desitka, pokrocile_analyzy
from app.stats.seasonal import kalendarni_statistiky
from app.stats.wave import ParametryModelu, model_vlny, ortogonalni_rozpis


def pocet_vyberu(hra: Hra) -> int:
    """Výchozí počet vybíraných čísel hlavního osudí (8 ze 49 jako v původní aplikaci)."""
    return vychozi_pocet_vyberu(hra.hlavni_osudi)


def ma_model(hra: Hra) -> bool:
    """Model po číslech dává smysl, když tah nevylosuje celé hlavní osudí."""
    return hra.hlavni_osudi.drawn < hra.hlavni_osudi.size


def top(vychozi: int, popisek: str = "Kolik čísel karta ukazuje", lo: int = 1, hi: int = 20) -> Parametr:
    """Parametr počtu zobrazených položek."""
    return Parametr("top", "int", vychozi, popisek, lo, hi)


PARAMETRY_MODELU = (
    Parametr("pocet", "int", pocet_vyberu, "Kolik čísel vybírají pravidla modelu (TOP N)", 1, 20),
    Parametr("ema", "int", 150, "Délka EMA v tazích", 2, 2000),
    Parametr("okno_kratke", "int", 20, "Krátké okno (tahů): režimy, momentum, zmrzlá čísla", 2, 1000),
    Parametr("okno_stredni", "int", 50, "Střední okno (tahů)", 2, 2000),
    Parametr("okno_dlouhe", "int", 100, "Dlouhé okno (tahů)", 2, 5000),
    Parametr("okno_momentum", "int", 500, "Okno momenta (tahů)", 10, 20000),
    Parametr("zmrzle_mezera", "float", 18.0,
             "Mezera pro „zmrzlé“ číslo (hodnota pro 6 ze 49; u jiných her se přepočítá)", 1, 500),
    Parametr("hazard_vyhlazeni", "float", 1.0, "Vyhlazení empirického hazardu (pseudopočet)", 0.01, 100),
)
PARAMETRY_AUDITU = (
    Parametr("zobrazit_audit", "bool", True, "Zobrazit řádek zpětného testu"),
    Parametr("audit_okno", "int", 500, "Zpětný test: kolik předchozích tahů vidí pravidlo", 50, 5000),
    Parametr("audit_kroky", "int", 500, "Zpětný test: kolik posledních tahů se testuje", 10, 5000),
)


def parametry_modelu(p: dict) -> ParametryModelu:
    """Parametry modelu z hodnot parametrů karty."""
    return ParametryModelu(pick=p["pocet"], ema=p["ema"], okno_kratke=p["okno_kratke"],
                           okno_stredni=p["okno_stredni"], okno_dlouhe=p["okno_dlouhe"],
                           okno_momentum=p["okno_momentum"], zmrzle_mezera=p["zmrzle_mezera"],
                           hazard_vyhlazeni=p["hazard_vyhlazeni"])


def _datovane(ctx: KontextVyrezu) -> list[Draw]:
    pool = ctx.game.hlavni_osudi
    return [d for d in ctx.draws if pool.name in d.numbers]


def limit_modelu(hra: Hra) -> int:
    """Kolik posledních tahů model zpracuje (omezení výpočetní náročnosti)."""
    drawn = hra.hlavni_osudi.drawn
    return max(500, MAX_MODEL_WORK // (drawn * drawn))


def orezane(ctx: KontextVyrezu) -> tuple[list[list[int]], list] | None:
    """Seřazené tahy hlavního osudí a jejich data, oříznuté na limit modelu; None při malém počtu tahů."""
    def spocitej():
        pool = ctx.game.hlavni_osudi
        seqs = ctx.posloupnosti(pool)
        if len(seqs) < 30 or pool.drawn >= pool.size:
            return None
        limit = limit_modelu(ctx.game)
        return [sorted(d) for d in seqs[-limit:]], [d.drawn_at for d in _datovane(ctx)][-limit:]
    return ctx.pamet(("orezane",), spocitej)


def model(ctx: KontextVyrezu, pm: ParametryModelu) -> dict | None:
    """Model po číslech (karty 1–15, 19, 26, 28) včetně ortogonálního rozpisu."""
    def spocitej():
        data = orezane(ctx)
        if data is None:
            return None
        pool = ctx.game.hlavni_osudi
        m, _ = model_vlny(data[0], pool.size, pool.drawn, pm.pick, pm)
        m["orthogonal"] = ortogonalni_rozpis(m)
        return m
    return ctx.pamet(("model", pm), spocitej)


def audit(ctx: KontextVyrezu, pm: ParametryModelu, okno: int, kroky: int) -> dict | None:
    """Zpětný audit pravidel (karta 27) se současným výběrem každého pravidla."""
    def spocitej():
        m = model(ctx, pm)
        if m is None:
            return None
        pool = ctx.game.hlavni_osudi
        au = audit_modelu(orezane(ctx)[0], pool.size, pool.drawn, pm.pick, pm, okno, kroky)
        if au:
            current = aktualni_vybery(m)
            for row in au["rows"]:
                row["current"] = current[row["key"]]
        return au
    return ctx.pamet(("audit", pm, okno, kroky), spocitej)


def radek_auditu(ctx: KontextVyrezu, p: dict, pm: ParametryModelu, key: str) -> dict | None:
    """Jeden řádek auditu pro kartu, která ho ukazuje (nebo None, když je vypnutý)."""
    if not p.get("zobrazit_audit"):
        return None
    au = audit(ctx, pm, p["audit_okno"], p["audit_kroky"])
    row = next((r for r in au["rows"] if r["key"] == key), None) if au else None
    return {"steps": au["steps"], "row": row} if row else None


def dalsi_cas_tahu(ctx: KontextVyrezu) -> str | None:
    """Čas příštího tahu: u výřezu jeho čas, jinak čas následující po posledním tahu."""
    game, dated = ctx.game, _datovane(ctx)
    if ctx.slot or not game.slots or not dated:
        return ctx.slot
    last = dated[-1].slot
    if last in game.slots and game.slots.index(last) < len(game.slots) - 1:
        return game.slots[game.slots.index(last) + 1]
    return game.slots[0]


def denni(ctx: KontextVyrezu, pm: ParametryModelu, okno: int) -> dict | None:
    """Denní rozbor (karta 28)."""
    def spocitej():
        m = model(ctx, pm)
        if m is None:
            return None
        seqs, dates = orezane(ctx)
        pool = ctx.game.hlavni_osudi
        return denni_analyza(m, seqs, dates, pool.size, pool.drawn, ctx.hra.target_day,
                             dalsi_cas_tahu(ctx) or "", pm, okno)
    return ctx.pamet(("denni", pm, okno), spocitej)


def tabulka_posledniho(ctx: KontextVyrezu, pm: ParametryModelu) -> dict | None:
    """Rozbor posledního tahu (karta 16): přechody přes všechny tahy a přes stejný čas tahu."""
    m = model(ctx, pm)
    if m is None:
        return None
    game, pool = ctx.game, ctx.game.hlavni_osudi
    limit = limit_modelu(game)
    dated = _datovane(ctx)
    last_slot = dated[-1].slot if dated else None
    all_draws: Sequence[Draw] = ctx.hra.draws
    same = None
    if game.slots and last_slot:
        same = [sorted(d.numbers[pool.name]) for d in all_draws
                if d.slot == last_slot and pool.name in d.numbers][-limit:]
    all_seqs = [sorted(s) for s in ctx.hra.posloupnosti(pool)[-limit:]]
    seqs = orezane(ctx)[0]
    return tabulka_posledniho_tahu(m["rows"], seqs[-1], all_seqs, same, pool.size, pool.drawn)


def finalni(ctx: KontextVyrezu, pick: int, kratky: int, dlouhy: int, krok: int) -> dict | None:
    """Finální desítka a bod konvergence (karty 4 a 18)."""
    def spocitej():
        data = orezane(ctx)
        if data is None:
            return None
        pool = ctx.game.hlavni_osudi
        return finalni_desitka(data[0], pool.size, pool.drawn, pick, kratky, dlouhy, krok)
    return ctx.pamet(("finalni", pick, kratky, dlouhy, krok), spocitej)


def pokrocile(ctx: KontextVyrezu, okno: int, top_n: int = 8) -> dict | None:
    """Poziční maxima, přechody po posledním tahu a Kombi trojice (karty 20–22)."""
    def spocitej():
        data = orezane(ctx)
        if data is None:
            return None
        pool = ctx.game.hlavni_osudi
        return pokrocile_analyzy(data[0], pool.size, pool.drawn, ctx.slot is None, okno, top_n)
    return ctx.pamet(("pokrocile", okno, top_n), spocitej)


def cetnosti(ctx: KontextVyrezu, pool) -> list[int]:
    """Kolikrát padlo každé číslo osudí ve výřezu (index = číslo)."""
    def spocitej():
        counts = [0] * (pool.size + 1)
        for d in ctx.posloupnosti(pool):
            for x in d:
                counts[x] += 1
        return counts
    return ctx.pamet(("cetnosti", pool.name), spocitej)


def rovnomernost(ctx: KontextVyrezu, pool) -> dict:
    """Chí² test rovnoměrnosti četností osudí ve výřezu."""
    return ctx.pamet(("rovnomernost", pool.name), lambda: testuj_rovnomernost(
        cetnosti(ctx, pool)[1:], len(ctx.posloupnosti(pool)), pool.size, pool.drawn))


def posloupnosti_casu_tahu(hra: KontextHry) -> dict[str, list[list[int]]]:
    """Tahy hlavního osudí rozdělené podle času tahu (v pořadí prvního výskytu)."""
    def spocitej():
        pool = hra.game.hlavni_osudi
        out: dict[str, list[list[int]]] = {}
        for d in hra.draws:
            if d.slot:
                out.setdefault(d.slot, [])
                if pool.name in d.numbers:
                    out[d.slot].append(d.numbers[pool.name])
        return out
    return hra.pamet(("casy_tahu",), spocitej)


def kalendar(hra: KontextHry, top_n: int = 4) -> dict:
    """Kalendářní testy hlavního osudí přes všechny tahy."""
    def spocitej():
        pool = hra.game.hlavni_osudi
        dated = [d for d in hra.draws if pool.name in d.numbers]
        return kalendarni_statistiky([d.numbers[pool.name] for d in dated], [d.drawn_at for d in dated],
                                     pool.size, pool.drawn, top_n)
    return hra.pamet(("kalendar", top_n), spocitej)
