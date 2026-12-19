"""Karty původní aplikace postavené na modelu po číslech: #28 a #1–#15."""
from app.karty.spolecne import (
    PARAMETRY_AUDITU,
    PARAMETRY_MODELU,
    denni,
    finalni,
    ma_model,
    model,
    orezane,
    parametry_modelu,
    radek_auditu,
    top,
)
from app.karty.zaklad import Karta, KontextVyrezu, Parametr
from app.stats.wave import nejcastejsi_dvojice, serad_sestupne

PARAMETRY_FINALNI = (
    Parametr("horizont_kratky", "int", 200, "Krátký horizont vazeb (posledních tahů)", 10, 5000),
    Parametr("horizont_dlouhy", "int", 1000, "Dlouhý horizont vazeb (posledních tahů)", 10, 20000),
    Parametr("krok_konvergence", "int", 20, "Krok hledání bodu zlomu (tahů)", 1, 500),
)


def _model(ctx: KontextVyrezu, p: dict):
    """(model, parametry modelu) nebo (None, …) při nedostatku dat."""
    pm = parametry_modelu(p)
    return model(ctx, pm), pm


def _radky(m: dict, order: list[int]) -> list[dict]:
    rows = m["rows"]
    return [rows[c - 1] for c in order]


def zivy_rozbor(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#28: denní rozbor posledního tahu a sestava skupin A–F + skupina 7."""
    m, pm = _model(ctx, p)
    if m is None:
        return None
    return {"daily": denni(ctx, pm, p["audit_okno"]), "draws": m["draws"], "audit": radek_auditu(ctx, p, pm, "combo")}


def _skupiny_karta(klic_skupin: str, klic_auditu: str):
    def vypocet(ctx: KontextVyrezu, p: dict) -> dict | None:
        m, pm = _model(ctx, p)
        if m is None:
            return None
        out = {"skupiny": m[klic_skupin], "audit": radek_auditu(ctx, p, pm, klic_auditu)}
        if klic_skupin == "combo":
            out |= {"shoda_top": m["shodaTop"], "top_n": m["pick"] + 2}
        return out
    return vypocet


def finalni_desitka(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#4: finální desítka; bez dat pro vazby záložní výběr ze spojeného průniku."""
    m, _ = _model(ctx, p)
    if m is None:
        return None
    fin = finalni(ctx, m["pick"], p["horizont_kratky"], p["horizont_dlouhy"], p["krok_konvergence"])
    return {"final_ten": fin["final_ten"] if fin else None, "top_n": m["pick"] + 2,
            "zalozni": {"troj": m["combo"]["troj"], "dvoj": m["combo"]["dvoj"], "doplneni": m["fallbackDesitka"][:5]}}


def vybrana_osmicka(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#5: trojice a dvojice křížového průniku + 3 sóla."""
    m, pm = _model(ctx, p)
    if m is None:
        return None
    return {"troj": m["rep"]["troj"], "dvoj": m["rep"]["dvoj"], "sola": m["fallbackOsmicka"][:3],
            "audit": radek_auditu(ctx, p, pm, "rep")}


def hlasovani(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#6: čísla s nejvíce hlasy 8 dílčích metrik."""
    m, _ = _model(ctx, p)
    if m is None:
        return None
    return {"top": [{"c": r["c"], "hlasy": r["hlasy"]} for r in _radky(m, m["byRep"][:m["pick"]])], "metrik": 8}


def rezimy_vlny(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#7: čísla v režimu rozjeté vlny a zdravého návratu."""
    m, pm = _model(ctx, p)
    if m is None:
        return None
    by_vlna = _radky(m, m["byVlna"])
    return {"vlna": [r["c"] for r in by_vlna if r["rezim"] == "ROZJETÁ VLNA"][:p["top"]],
            "navrat": [r["c"] for r in by_vlna if r["rezim"] == "ZDRAVÝ NÁVRAT"][:p["top"]],
            "okno": pm.okno_kratke}


def zmrzla_cisla(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#8: zmrzlá čísla (0× v krátkém okně a dlouhá mezera) a útlum."""
    m, pm = _model(ctx, p)
    if m is None:
        return None
    by_vlna = _radky(m, m["byVlna"])
    frozen = serad_sestupne([r for r in by_vlna if r["rezim"] == "ZMRZLÉ"], "gap")
    return {"zmrzla": [r["c"] for r in frozen[:p["top"]]],
            "utlum": [r["c"] for r in by_vlna if r["rezim"] == "ÚTLUM"][:p["top"]],
            "nejdelsi": {"c": frozen[0]["c"], "gap": frozen[0]["gap"]} if frozen else None, "okno": pm.okno_kratke}


def _serazene(klic: str, pole: tuple[str, ...]):
    """Karta TOP N čísel podle jednoho sloupce modelu (pořadí vlny jako sekundární klíč)."""
    def vypocet(ctx: KontextVyrezu, p: dict) -> dict | None:
        m, pm = _model(ctx, p)
        if m is None:
            return None
        rows = serad_sestupne(_radky(m, m["byVlna"]), klic)[:p["top"]]
        out = {"top": [{k: r[k] for k in ("c", *pole)} for r in rows]}
        if klic == "hazard":
            out["random_hit_pct"] = m["random_hit_pct"]
        if klic == "ema":
            out |= {"momentum": [r["c"] for r in serad_sestupne(_radky(m, m["byVlna"]), "mom")[:p["top"]]],
                    "ema_okno": pm.ema}
        return out
    return vypocet


def vyskyt_v_oknech(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#11: nejčastější čísla v krátkém, středním a dlouhém okně."""
    m, pm = _model(ctx, p)
    if m is None:
        return None
    by_vlna = _radky(m, m["byVlna"])
    return {"okna": [{"okno": w, "cisla": [r["c"] for r in serad_sestupne(by_vlna, k)[:p["top"]]]}
                     for w, k in zip(pm.okna[:3], ("c20", "c50", "c100"), strict=True)],
            "okno_momentum": pm.okno_momentum}


def dvojice_souvyskyt(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#14: nejčastější dvojice v jednom tahu."""
    data = orezane(ctx)
    return {"top": nejcastejsi_dvojice(data[0], p["top"])} if data else None


def cetnosti_retezce(ctx: KontextVyrezu, p: dict) -> dict | None:
    """#15: nejčastější a nejméně tažená čísla celého řetězce."""
    m, _ = _model(ctx, p)
    if m is None:
        return None
    ranked = serad_sestupne(_radky(m, m["byVlna"]), "cAll")
    return {"most": [{"c": r["c"], "cAll": r["cAll"]} for r in ranked[:p["top"]]],
            "least": [r["c"] for r in ranked[-p["top"]:][::-1]]}


def _karta(klic: str, nazev: str, fn, *extra: Parametr, audit: bool = False) -> Karta:
    params = PARAMETRY_MODELU + extra + (PARAMETRY_AUDITU if audit else ())
    return Karta(klic, nazev, fn, params, plati=ma_model)


KARTY = (
    _karta("zivy_rozbor", "Denní analytický rozbor & Sestava skupin (A–F + Skupina 7)", zivy_rozbor, audit=True),
    _karta("ziva_vlna", "1. Model Živá Vlna & Momentum", _skupiny_karta("vlna", "vlna"), audit=True),
    _karta("krizovy_prunik", "2. Model Křížový průnik", _skupiny_karta("rep", "rep"), audit=True),
    _karta("spojeny_prunik", "3. Spojený průnik (Vlna + Report bez zmrzlých)", _skupiny_karta("combo", "combo"),
           audit=True),
    _karta("finalni_desitka", "Finální desítka (Komplexní výběr)", finalni_desitka, *PARAMETRY_FINALNI),
    _karta("vybrana_osmicka", "Vybraná osmička (celá historie)", vybrana_osmicka, audit=True),
    _karta("hlasovani", "Hlasování TOP čísel (8 dílčích metrik)", hlasovani),
    _karta("rezimy_vlny", "Rozjetá vlna & Zdravý návrat", rezimy_vlny, top(5)),
    _karta("zmrzla_cisla", "Zmrzlá čísla", zmrzla_cisla, top(5)),
    _karta("hazard", "Nejvyšší Hazard % (empirická míra ukončení mezery)", _serazene("hazard", ("hazard",)),
           top(5, lo=2)),
    _karta("ema_momentum", "Nejsilnější EMA (%) & Momentum", _serazene("ema", ("ema",)), top(5)),
    _karta("vyskyt_v_oknech", "Výskyt v oknech", vyskyt_v_oknech, top(5)),
    _karta("nejdelsi_mezery", "Nejdelší aktuální mezery (Gapy & Poměr)", _serazene("gap", ("gap", "gapRatio")),
           top(5, lo=2)),
    _karta("prechody_markov", "Přechody mezi tahy (Markov 1. řádu)", _serazene("mkvHits", ("mkvHits",)),
           top(5, lo=2)),
    Karta("dvojice_souvyskyt", "Nejčastější dvojice (Souvýskyt)", dvojice_souvyskyt,
          (top(3, "Kolik dvojic karta ukazuje"),), plati=ma_model),
    _karta("cetnosti_retezce", "Nejčastější čísla (celý řetězec)", cetnosti_retezce, top(5)),
)
