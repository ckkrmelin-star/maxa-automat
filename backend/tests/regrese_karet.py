"""Převod výstupu analýzy před zavedením registru karet na očekávaná data jednotlivých karet.

Kopíruje výběry, které dřív dělaly renderery v prohlížeči (TOP 5 podle sloupce apod.), takže test
může ověřit, že registr s výchozí konfigurací dává stejné výsledky jako původní pevná sada karet.
"""


def _serad(rows: list[dict], key: str) -> list[dict]:
    return sorted(rows, key=lambda r: -r[key])


def _audit(m: dict, key: str) -> dict | None:
    au = m.get("audit")
    row = next((r for r in au["rows"] if r["key"] == key), None) if au else None
    return {"steps": au["steps"], "row": row} if row else None


def _model_karty(m: dict, info: dict, old: dict, game: dict, ortho: dict) -> dict:
    rows = m["rows"]
    by_vlna = [rows[c - 1] for c in m["byVlna"]]
    by_rep = [rows[c - 1] for c in m["byRep"]]
    frozen = _serad([r for r in by_vlna if r["rezim"] == "ZMRZLÉ"], "gap")
    fin = m["final"]
    adv = m["advanced"]
    pick = m["pick"]
    cAll = _serad(by_vlna, "cAll")
    return {
        "zivy_rozbor": {"daily": m["daily"], "draws": m["draws"], "audit": _audit(m, "combo")},
        "ziva_vlna": {"skupiny": m["vlna"], "audit": _audit(m, "vlna")},
        "krizovy_prunik": {"skupiny": m["rep"], "audit": _audit(m, "rep")},
        "spojeny_prunik": {"skupiny": m["combo"], "audit": _audit(m, "combo"), "shoda_top": m["shodaTop"],
                           "top_n": pick + 2},
        "finalni_desitka": {"final_ten": fin["final_ten"] if fin else None, "top_n": pick + 2,
                            "zalozni": {"troj": m["combo"]["troj"], "dvoj": m["combo"]["dvoj"],
                                        "doplneni": m["fallbackDesitka"][:5]}},
        "vybrana_osmicka": {"troj": m["rep"]["troj"], "dvoj": m["rep"]["dvoj"], "sola": m["fallbackOsmicka"][:3],
                            "audit": _audit(m, "rep")},
        "hlasovani": {"top": [{"c": r["c"], "hlasy": r["hlasy"]} for r in by_rep[:pick]], "metrik": 8},
        "rezimy_vlny": {"vlna": [r["c"] for r in by_vlna if r["rezim"] == "ROZJETÁ VLNA"][:5],
                        "navrat": [r["c"] for r in by_vlna if r["rezim"] == "ZDRAVÝ NÁVRAT"][:5], "okno": 20},
        "zmrzla_cisla": {"zmrzla": [r["c"] for r in frozen[:5]],
                         "utlum": [r["c"] for r in by_vlna if r["rezim"] == "ÚTLUM"][:5],
                         "nejdelsi": {"c": frozen[0]["c"], "gap": frozen[0]["gap"]} if frozen else None, "okno": 20},
        "hazard": {"top": [{"c": r["c"], "hazard": r["hazard"]} for r in _serad(by_vlna, "hazard")[:5]],
                   "random_hit_pct": m["random_hit_pct"]},
        "ema_momentum": {"top": [{"c": r["c"], "ema": r["ema"]} for r in _serad(by_vlna, "ema")[:5]],
                         "momentum": [r["c"] for r in _serad(by_vlna, "mom")[:5]], "ema_okno": 150},
        "vyskyt_v_oknech": {"okna": [{"okno": w, "cisla": [r["c"] for r in _serad(by_vlna, k)[:5]]}
                                     for w, k in ((20, "c20"), (50, "c50"), (100, "c100"))],
                            "okno_momentum": 500},
        "nejdelsi_mezery": {"top": [{"c": r["c"], "gap": r["gap"], "gapRatio": r["gapRatio"]}
                                    for r in _serad(by_vlna, "gap")[:5]]},
        "prechody_markov": {"top": [{"c": r["c"], "mkvHits": r["mkvHits"]} for r in _serad(by_vlna, "mkvHits")[:5]]},
        "dvojice_souvyskyt": {"top": m["topPairs"]},
        "cetnosti_retezce": {"most": [{"c": r["c"], "cAll": r["cAll"]} for r in cAll[:5]],
                             "least": [r["c"] for r in cAll[-5:][::-1]]},
        "rozbor_posledniho_tahu": m["last_table"],
        "ortogonalni_rozpis": {"bloky": ortho, "audit": _audit(m, "orto9")},
        "bod_zlomu": {"uniformity": info["uniformity"], "convergence_point": fin["convergence_point"] if fin else None},
        "pozicni_maxima": {"pozicni_top": adv["pozicni_top"], "okno": adv["okno"],
                           "serazeno": game["pools"][0]["ordered"]},
        "nasledne_prechody": {"doporucene_prechody": adv["doporucene_prechody"],
                              "sousedni_prechody": adv["sousedni_prechody"]},
        "kombi_trojice": {"kombi_trojice": adv["kombi_trojice"], "kombi_dvojice": adv["kombi_dvojice"]},
        "turnaj": {"tournament": m["tournament"], "pick": pick,
                   "audit": {"T3": _audit(m, "cold"), "T5": _audit(m, "ksink")}},
        "zpetny_audit": {"audit": m["audit"], "random_hit_pct": m["random_hit_pct"]} if m.get("audit") else None,
        "srovnavaci_tabulka": {"rows": by_vlna, "size": game["pools"][0]["size"], "okna": [20, 50, 100, 500],
                               "ema": 150},
    }


def _po_osudich(pools: dict, fn) -> dict | None:
    out = []
    for name, info in pools.items():
        data = fn(info)
        if data is not None:
            out.append({"name": name, **data})
    return {"osudi": out} if out else None


def _cast(klic: str):
    def fn(info: dict):
        s = info.get("structure")
        if not s or klic not in s:
            return None
        return {klic: s[klic], "sums": info["sums"]} if klic == "sum_classes" else {klic: s[klic]}
    return fn


def _serial(klic: str):
    def fn(info: dict):
        sr = info.get("serial")
        if not sr:
            return None
        if klic == "lags":
            return {"lags": sr["lags"], "max_odstup": 10} if sr["lags"] else None
        if klic == "runs":
            return {"runs": sr["runs"], "sum_trend": sr["sum_trend"], "wavelet": sr["wavelet"]}
        if klic == "structure_serial":
            ss, w = sr["structure_serial"], sr["windows"]
            return {"structure_serial": ss, "windows": w} if ss or w else None
        return {klic: sr[klic]} if sr[klic] else None
    return fn


def ocekavane_karty(old: dict, game: dict, slice_name: str) -> dict:
    """{klic: data} všech karet výřezu tak, jak je dřív sestavil frontend z původní analýzy."""
    sl = old["slices"][slice_name]
    pools = {p["name"]: sl["pools"][p["name"]] for p in game["pools"] if p["name"] in sl["pools"]}
    main_name = game["pools"][0]["name"]
    info = pools[main_name]
    out: dict = {}
    ranked = sorted(info["numbers"], key=lambda r: (-r["count"], r["n"]))
    out["nejcastejsi_cisla"] = {"draws": info["draws"],
                                "most": [{"n": r["n"], "count": r["count"]} for r in ranked[:5]],
                                "least": [{"n": r["n"], "count": r["count"]} for r in ranked[-5:][::-1]]}
    out["markovuv_retezec"] = old["free_markov"]
    out["dny_v_tydnu"] = (old.get("calendar") or {}).get("weekday")
    if info.get("model"):
        names = [n for n in old["slices"] if n != "all"] or ["all"]
        ortho = {n: old["slices"][n]["pools"][main_name]["model"]["orthogonal"] for n in names
                 if old["slices"][n]["pools"][main_name].get("model")}
        out |= _model_karty(info["model"], info, old, game, ortho)
    extra = []
    for p in game["pools"][1:]:
        pi = pools.get(p["name"])
        if pi and pi["draws"]:
            r = [x["n"] for x in sorted(pi["numbers"], key=lambda x: (-x["count"], x["n"]))]
            extra.append({"name": p["name"], "draws": pi["draws"], "most": r[:5], "least": r[-5:][::-1],
                          "uniformity": pi["uniformity"]})
    out["dalsi_osudi"] = {"osudi": extra} if extra else None
    out["poradi_na_pozicich"] = _po_osudich(
        pools, lambda i: {"positions": i["positions"]} if "positions" in i else None)
    for klic, key in (("prechody_z_posledniho", "transitions"), ("nejcastejsi_dvojice", "pairs"),
                      ("nejcastejsi_trojice", "triples"), ("zpetny_test", "backtest"), ("markov_test", "markov"),
                      ("nejcastejsi_ctverice", "quads"), ("nejcastejsi_petice", "quints"),
                      ("posledni_tah_teorie", "last_draw")):
        out[klic] = info.get(key)
    if slice_name == "all":
        out["casy_tahu"] = old["slot_comparison"]
        out["kalendar"] = old["calendar"]
        out["struktura_casu_tahu"] = old["slot_structure"]
    out["pravdepodobnost_shody"] = old["match_odds"] or None
    for klic, part in (("suda_licha", "odd"), ("nizka_vysoka", "low"), ("soucet_tahu", "sum_classes"),
                       ("rozpeti", "range_classes"), ("sousedni_cisla", "consecutive"), ("desitky", "groups")):
        out[klic] = _po_osudich(pools, _cast(part))
    out["poradove_statistiky"] = _po_osudich(
        pools, lambda i: {"order_stats": i["order_stats"]} if i.get("order_stats") else None)
    for klic, part in (("opakovani_cisel", "lags"), ("serie_a_trend", "runs"), ("trend_cisel", "number_trends"),
                       ("mezery_a_hazard", "gaps"), ("navaznost_struktury", "structure_serial")):
        out[klic] = _po_osudich(pools, _serial(part))
    return {k: v for k, v in out.items() if v is not None}
