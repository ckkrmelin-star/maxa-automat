"""Karty původní aplikace #16–#27 a srovnávací matice #19."""
from app.karty.model import PARAMETRY_FINALNI
from app.karty.spolecne import (
    PARAMETRY_AUDITU,
    PARAMETRY_MODELU,
    audit,
    finalni,
    ma_model,
    model,
    parametry_modelu,
    pokrocile,
    radek_auditu,
    rovnomernost,
    tabulka_posledniho,
    top,
)
from app.karty.zaklad import Karta, KontextVyrezu, Parametr

OKNO_POKROCILE = Parametr("okno", "int", 1000, "Okno posledních tahů pro poziční a následné analýzy", 50, 20000)


def rozbor_posledniho_tahu(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#16: pořadí, mezera a nejsilnější přechod každého čísla posledního tahu."""
    return tabulka_posledniho(ctx, parametry_modelu(p))


def ortogonalni_rozpis(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#17: jeden blok na čas tahu (u her bez časů tahů jediný blok)."""
    pm = parametry_modelu(p)
    if model(ctx, pm) is None:
        return None
    vyrezy = ctx.hra.vyrezy
    names = [n for n in vyrezy if n != "all"] or ["all"]
    bloky = {}
    for name in names:
        m = model(vyrezy[name], pm)
        if m:
            bloky[name] = m["orthogonal"]
    return {"bloky": bloky, "audit": radek_auditu(ctx, p, pm, "orto9")}


def bod_zlomu(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#18: chí² test rovnoměrnosti a bod zlomu pravidla vazeb."""
    m = model(ctx, parametry_modelu(p))
    if m is None:
        return None
    fin = finalni(ctx, m["pick"], p["horizont_kratky"], p["horizont_dlouhy"], p["krok_konvergence"])
    return {"uniformity": rovnomernost(ctx, ctx.game.hlavni_osudi),
            "convergence_point": fin["convergence_point"] if fin else None}


def pozicni_maxima(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#20: nejčastější čísla na každé pozici seřazeného tahu."""
    adv = pokrocile(ctx, p["okno"])
    return {"pozicni_top": adv["pozicni_top"], "okno": adv["okno"],
            "serazeno": ctx.game.hlavni_osudi.ordered} if adv else None


def nasledne_prechody(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#21: nejsilnější následníci čísel posledního tahu (z-skóre)."""
    adv = pokrocile(ctx, p["okno"], p["top"])
    return {"doporucene_prechody": adv["doporucene_prechody"],
            "sousedni_prechody": adv["sousedni_prechody"]} if adv else None


def kombi_trojice(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#22: nejčastější trojice a dvojice vůči očekávání."""
    adv = pokrocile(ctx, p["okno"])
    return {"kombi_trojice": adv["kombi_trojice"], "kombi_dvojice": adv["kombi_dvojice"]} if adv else None


def turnaj(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#26: turnaj strategií T1–T5 s rozkladem Kombi Plus."""
    pm = parametry_modelu(p)
    m = model(ctx, pm)
    if m is None:
        return None
    return {"tournament": m["tournament"], "pick": m["pick"],
            "audit": {"T3": radek_auditu(ctx, p, pm, "cold"), "T5": radek_auditu(ctx, p, pm, "ksink")}}


def zpetny_audit(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#27: zpětný audit úspěšnosti pravidel proti náhodnému výběru."""
    pm = parametry_modelu(p)
    m = model(ctx, pm)
    if m is None:
        return None
    au = audit(ctx, pm, p["audit_okno"], p["audit_kroky"])
    return {"audit": au, "random_hit_pct": m["random_hit_pct"]} if au else None


def srovnavaci_tabulka(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#19: všechny metriky modelu pro každé číslo (seřazeno podle skóre vlny)."""
    pm = parametry_modelu(p)
    m = model(ctx, pm)
    if m is None:
        return None
    return {"rows": [m["rows"][c - 1] for c in m["byVlna"]], "size": ctx.game.hlavni_osudi.size,
            "okna": list(pm.okna), "ema": pm.ema}


PARAMETRY_AUDITU_POVINNE = tuple(p for p in PARAMETRY_AUDITU if p.nazev != "zobrazit_audit")

KARTY = (
    Karta("rozbor_posledniho_tahu", "Rozbor posledního tahu (Pořadí, Gap & Přechody)", rozbor_posledniho_tahu,
          PARAMETRY_MODELU, plati=ma_model),
    Karta("ortogonalni_rozpis", "Ortogonální rozpis Kombi Plus (9 unikátních čísel)", ortogonalni_rozpis,
          PARAMETRY_MODELU + PARAMETRY_AUDITU, plati=ma_model),
    Karta("bod_zlomu", "Bod zlomu & Chi² test rovnoměrnosti", bod_zlomu, PARAMETRY_MODELU + PARAMETRY_FINALNI,
          plati=ma_model),
    Karta("pozicni_maxima", "Pokročilé: Poziční maxima", pozicni_maxima, (OKNO_POKROCILE,), plati=ma_model),
    Karta("nasledne_prechody", "Pokročilé: Následné přechody po posledním tahu", nasledne_prechody,
          (OKNO_POKROCILE, top(8, "Kolik následníků a přechodů karta ukazuje")), plati=ma_model),
    Karta("kombi_trojice", "Pokročilé: Kombi & Kombi Plus trojice / dvojice", kombi_trojice, (OKNO_POKROCILE,),
          plati=ma_model),
    Karta("turnaj", "Turnaj strategií (T1–T5)", turnaj, PARAMETRY_MODELU + PARAMETRY_AUDITU, plati=ma_model),
    Karta("zpetny_audit", "Audit úspěšnosti modelů", zpetny_audit, PARAMETRY_MODELU + PARAMETRY_AUDITU_POVINNE,
          plati=ma_model),
    Karta("srovnavaci_tabulka", "Kompletní srovnávací tabulka (Vlna vs. Report)", srovnavaci_tabulka,
          PARAMETRY_MODELU, plati=ma_model),
)
