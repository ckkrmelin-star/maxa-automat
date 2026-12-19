"""Testy převodu modelu původní aplikace (vlna, report, audit, denní analýza)."""
import math
from datetime import datetime, timedelta

from app.stats.audit import WINDOW, audit_modelu, predikce, radky_okna
from app.stats.daily import denni_analyza, poisson_horni_p, tabulka_posledniho_tahu
from app.stats.original import puvodni_karty
from app.stats.report import finalni_desitka, nejcastejsi_markovovy_prechody, pokrocile_analyzy, vyber_z_vazeb
from app.stats.wave import Prahy, model_vlny, ortogonalni_rozpis, radky_cisel, rozloz_kombi_plus
from tests.conftest import nahodne_tahy


def test_radky_cisel_overene_rucne():
    draws = [[1, 2, 3], [1, 4, 5], [2, 3, 6], [1, 2, 7]]
    rows, mats = radky_cisel(draws, 10, 3, 3)
    r1 = rows[0]
    assert (r1["cAll"], r1["gap"], r1["avgGap"], r1["maxGap"]) == (3, 0, 0.5, 1)
    # hazard: mezery [0, 1], aktuální mezera 0 -> 1 skončila, 2 dosaženy, apriorně 1/p = 3,33
    assert r1["hazard"] == round((1 + 1) / (2 + 3.33) * 100, 2)
    assert mats["trans"][2][3] == 0 and mats["trans"][3][1] == 2 and mats["cooc"][1][2] == 2
    assert rows[9]["gap"] == 4 and rows[9]["avgGap"] == round(7 / 3, 2)  # nikdy netažené: výchozí (1-p)/p
    assert sum(r["hlasy"] for r in rows) == 8 * 3


def test_prahy_pro_maxu_odpovidaji_originalu():
    th = Prahy(49, 6)
    assert (th.c100_wave, th.gap_frozen, th.gap_cap) == (15, 18, 35)
    assert th.rezim(3, 15, 70, 2, 13.0, 1.0) == "ROZJETÁ VLNA"
    assert th.rezim(0, 5, 50, 20, 8.0, -5.0) == "ZMRZLÉ"
    assert th.rezim(2, 10, 60, 13, 10.0, 0.0) == "ÚTLUM"


def test_rozlozeni_kombi_plus_preferuje_spoluvyskyt():
    cooc = [[0] * 10 for _ in range(10)]
    for a, b in ((1, 2), (1, 3), (2, 3)):
        cooc[a][b] = cooc[b][a] = 5
    cooc[4][5] = cooc[5][4] = 3
    out = rozloz_kombi_plus([5, 4, 3, 2, 1, 6, 7, 8], cooc)
    assert out["T"] == [1, 2, 3] and out["D1"] == [4, 5] and out["D2"] == [6, 7] and out["S"] == [8]


def test_struktura_vyberu_z_vazeb():
    pairs = {(1, 2): 9, (3, 4): 8, (5, 6): 7}
    triples = {(1, 2, 3): 4, (2, 3, 4): 4}
    res = vyber_z_vazeb(pairs, triples, hot=[9, 8, 7], delayed=[20, 1], target=8)
    # (1, 2) smí sdílet čísla s trojicí; (3, 4) projde, protože se mezi dvojicemi žádné číslo neopakuje
    assert res["trojice"] == [1, 2, 3] and res["dvojice"] == [[1, 2], [3, 4]] and res["solo"] == [20]
    assert res["cisla"] == [1, 2, 3, 4, 7, 8, 9, 20]  # doplněno horkými čísly


def test_tvar_finalni_desitky_a_pokrocilych_analyz():
    draws = nahodne_tahy(400, seed=21)
    ft = finalni_desitka(draws, 49, 6, 8)
    assert len(ft["final_ten"]["cisla"]) == 10 and 10 <= ft["convergence_point"] <= 400
    adv = pokrocile_analyzy(draws, 49, 6, cloud=True)
    assert len(adv["pozicni_top"]) == 6 and len(adv["sousedni_prechody"]) == 6 and len(adv["doporucene_prechody"]) == 8
    assert nejcastejsi_markovovy_prechody([[1, 2], [3, 4], [1, 2]])["top"][0]["count"] == 1


def test_prirustkovy_audit_se_rovna_primemu_hodnoceni_okna():
    size, drawn, pick = 15, 3, 4
    draws = nahodne_tahy(620, size=size, drawn=drawn, seed=5)
    res = audit_modelu(draws, size, drawn, pick)
    steps = min(WINDOW, len(draws) - 60)
    hits = {k: 0 for k in ("vlna", "rep", "combo", "orto9", "cold", "ksink")}
    for step in range(len(draws) - steps, len(draws)):
        preds = predikce(radky_okna(draws[max(0, step - WINDOW):step], size, drawn), pick)
        for k, chosen in preds.items():
            hits[k] += sum(1 for x in chosen if x in draws[step])
    for row in res["rows"]:
        assert math.isclose(row["avg"], round(hits[row["key"]] / steps, 3))
    assert all(r["p"] > 0.001 for r in res["rows"])


def test_denni_analyza_a_tabulka_posledniho_tahu():
    draws = nahodne_tahy(300, seed=8)
    dates = [datetime(2025, 1, 1) + timedelta(hours=12 * i) for i in range(300)]
    model, _ = model_vlny(draws, 49, 6, 8)
    daily = denni_analyza(model, draws, dates, 49, 6, 2, "vecer")
    assert len(daily["core"]) == 8 and len(daily["groups"]["A"]) == 3 and len(daily["evaluation"]) == 6
    table = tabulka_posledniho_tahu(model["rows"], draws[-1], draws, None, 49, 6)
    assert len(table["rows"]) == 6 and all("same" not in r for r in table["rows"])
    assert poisson_horni_p(5, 10) == 1.0 and 0 < poisson_horni_p(20, 10) < 0.01
    orto = ortogonalni_rozpis(model)
    assert len(set(orto["t1"] + orto["t2"] + orto["d1"] + orto["s1"])) == 9


def test_balik_puvodnich_karet():
    draws = nahodne_tahy(200, size=50, drawn=5, seed=2)
    dates = [datetime(2025, 1, 1) + timedelta(days=i) for i in range(200)]
    m = puvodni_karty(draws, dates, 50, 5, 8, all_seqs=draws, same_seqs=None, cloud=True, target_day=0,
                      target_slot=None)
    assert m["random_hit_pct"] == 10.0 and len(m["tournament"]) == 5
    assert all(len(r["current"]) in (8, 9) for r in m["audit"]["rows"])
