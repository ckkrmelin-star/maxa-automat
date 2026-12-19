"""Karty zdarma (výchozí veřejné), další osudí a souhrny přes celou hru."""
from app.config import nacti_nastaveni
from app.games import Hra
from app.karty.spolecne import cetnosti, kalendar, ma_model, pocet_vyberu, posloupnosti_casu_tahu, rovnomernost, top
from app.karty.zaklad import Karta, KontextHry, KontextVyrezu, Parametr
from app.stats.backtest import postupny_zpetny_test
from app.stats.relations import porovnej_casy_tahu
from app.stats.report import nejcastejsi_markovovy_prechody
from app.stats.seasonal import struktura_podle_casu_tahu
from app.stats.structure import sance_na_shodu


def _serazene_cetnosti(ctx: KontextVyrezu, pool) -> list[tuple[int, int]]:
    counts = cetnosti(ctx, pool)
    return sorted(((n, counts[n]) for n in range(1, pool.size + 1)), key=lambda r: (-r[1], r[0]))


def nejcastejsi_cisla(ctx: KontextVyrezu, p: dict) -> dict | None:
    """Nejčastější a nejméně tažená čísla hlavního osudí ve výřezu."""
    pool = ctx.game.hlavni_osudi
    ranked = _serazene_cetnosti(ctx, pool)
    k = p["top"]
    return {"draws": len(ctx.posloupnosti(pool)),
            "most": [{"n": n, "count": c} for n, c in ranked[:k]],
            "least": [{"n": n, "count": c} for n, c in ranked[-k:][::-1]]}


def markovuv_retezec(hra: KontextHry, p: dict) -> dict | None:
    """Nejčastější přechody a -> b mezi tahy; u her s časy tahů zvlášť pro každý čas."""
    slot_seqs = posloupnosti_casu_tahu(hra)
    if len(slot_seqs) > 1:
        return {s: nejcastejsi_markovovy_prechody(slot_seqs[s], p["top"])
                for s in hra.game.slots if len(slot_seqs.get(s, [])) > 1}
    return {"all": nejcastejsi_markovovy_prechody(hra.posloupnosti(hra.game.hlavni_osudi), p["top"])}


def dny_v_tydnu(hra: KontextHry, p: dict) -> dict | None:
    """Nejčastější čísla podle dne v týdnu (kontingenční test)."""
    return kalendar(hra, p["top"]).get("weekday")


def dalsi_osudi(ctx: KontextVyrezu, p: dict) -> dict | None:
    """Nejčastější a nejméně tažená čísla dalších osudí (euro čísla apod.) s testem rovnoměrnosti."""
    out = []
    for pool in ctx.game.pools[1:]:
        if not ctx.posloupnosti(pool):
            continue
        ranked = [n for n, _ in _serazene_cetnosti(ctx, pool)]
        out.append({"name": pool.name, "draws": len(ctx.posloupnosti(pool)), "most": ranked[:p["top"]],
                    "least": ranked[-p["top"]:][::-1], "uniformity": rovnomernost(ctx, pool)})
    return {"osudi": out} if out else None


def zpetny_test(ctx: KontextVyrezu, p: dict) -> dict | None:
    """Postupný zpětný test jednoduchých pravidel proti náhodě."""
    pool = ctx.game.hlavni_osudi
    return postupny_zpetny_test(ctx.posloupnosti(pool), pool.size, pool.drawn, p["pocet"],
                                max_steps=p["max_kroku"], ema_span=p["ema"], okno_horka=p["okno_horka"],
                                max_warmup=p["zahrivani"])


def casy_tahu(hra: KontextHry, _p: dict) -> dict | None:
    """Chí² homogenity četností mezi časy tahu."""
    slot_seqs = posloupnosti_casu_tahu(hra)
    main = hra.game.hlavni_osudi
    return porovnej_casy_tahu(slot_seqs, main.size, main.drawn) if len(slot_seqs) > 1 else None


def struktura_casu_tahu(hra: KontextHry, _p: dict) -> dict | None:
    """Součet, lichá a nízká čísla: liší se mezi časy tahu?"""
    slot_seqs = posloupnosti_casu_tahu(hra)
    main = hra.game.hlavni_osudi
    return struktura_podle_casu_tahu(slot_seqs, main.size, main.drawn) if len(slot_seqs) > 1 else None


def kalendar_testy(hra: KontextHry, _p: dict) -> dict | None:
    """Kontingenční testy den v týdnu / měsíc / rok / svátek."""
    return kalendar(hra)


def pravdepodobnost_shody(hra: KontextHry, p: dict) -> dict | None:
    """Přesná pravděpodobnost počtu shod pro tiket (neuspořádaná osudí)."""
    out = {}
    for pool in hra.game.pools:
        if not pool.ordered:
            ticket = min(pool.drawn, p["max_tiket"])
            out[pool.name] = {"ticket": ticket, "rows": sance_na_shodu(pool.size, pool.drawn, ticket)}
    return out or None


def _vice_casu(hra: Hra) -> bool:
    return len(hra.slots) > 1 and not hra.quick


def _vice_osudi(hra: Hra) -> bool:
    return len(hra.pools) > 1


def _neusporadane(hra: Hra) -> bool:
    return any(not p.ordered for p in hra.pools)


def _max_kroku(_hra: Hra) -> int:
    return nacti_nastaveni().backtest_max_steps


KARTY_VEREJNE = (
    Karta("nejcastejsi_cisla", "Nejčastější čísla (celý řetězec) – přehled zdarma", nejcastejsi_cisla,
          (top(5),), verejna=True),
    Karta("markovuv_retezec", "Markovův řetězec: nejčastější přechody", markovuv_retezec,
          (top(5, "Kolik přechodů karta ukazuje"),), verejna=True, rozsah="hra"),
    Karta("dny_v_tydnu", "Nejčastější čísla podle dne v týdnu", dny_v_tydnu,
          (top(4, "Kolik čísel karta ukazuje pro každý den"),), verejna=True, rozsah="hra"),
)
KARTA_DALSI_OSUDI = Karta("dalsi_osudi", "Další osudí: nejčastější a nejméně tažená", dalsi_osudi, (top(5),),
                          plati=_vice_osudi)
KARTY_TESTU_ZACATEK = (
    Karta("zpetny_test", "Zpětný test jednoduchých pravidel proti náhodě", zpetny_test, (
        Parametr("pocet", "int", pocet_vyberu, "Kolik čísel vybírá každé pravidlo", 1, 20),
        Parametr("ema", "int", 150, "Délka EMA pravidla „Nejvyšší EMA“ (tahů)", 2, 2000),
        Parametr("okno_horka", "int", 100, "Okno pravidla „nejčastější v posledních tazích“", 5, 5000),
        Parametr("zahrivani", "int", 500, "Nejvýše tahů na zahřátí (nejvýše čtvrtina historie)", 10, 5000),
        Parametr("max_kroku", "int", _max_kroku, "Nejvýše testovaných tahů", 30, 20000),
    ), plati=ma_model, sekce="testy"),
    Karta("casy_tahu", "Liší se časy tahů?", casy_tahu, plati=_vice_casu, rozsah="hra", jen_vse=True, sekce="testy"),
)
KARTY_TESTU_KONEC = (
    Karta("kalendar", "Kalendář: závisí čísla na dni, měsíci, roce?", kalendar_testy, rozsah="hra", jen_vse=True,
          sekce="testy"),
    Karta("struktura_casu_tahu", "Časy tahu: struktura tahů", struktura_casu_tahu, plati=_vice_casu, rozsah="hra",
          jen_vse=True, sekce="testy"),
    Karta("pravdepodobnost_shody", "Pravděpodobnost shody (přesná kombinatorika)", pravdepodobnost_shody,
          (Parametr("max_tiket", "int", 10, "Největší tiket (počet čísel)", 1, 30),), plati=_neusporadane,
          rozsah="hra", sekce="testy"),
)
