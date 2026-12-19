"""Jednotkové testy popisných testů převzatých z původního reportu (malé, ručně ověřené vstupy)."""
import math
from datetime import datetime, timedelta
from itertools import combinations

from app.stats.hypothesis import (
    hypergeometricka_pravdepodobnost,
    mann_kendall_test,
    pearsonova_korelace,
    testuj_behy,
    testuj_dobrou_shodu,
    testuj_kontingenci,
)
from app.stats.lastdraw import profil_posledniho_tahu
from app.stats.positional import poradove_statistiky, rozdeleni_poradove_statistiky
from app.stats.relations import nejcastejsi_kombinace, testuj_markov
from app.stats.seasonal import kalendarni_statistiky, struktura_podle_casu_tahu, testuj_kategorie
from app.stats.structure import (
    kvantilove_tridy,
    profil_tahu,
    rozdeleni_rozpeti,
    rozdeleni_souctu,
    rozdeleni_sousedu,
    sance_na_shodu,
    sousedni_dvojice,
    statistiky_struktury,
)
from app.stats.temporal import haarova_vlnka, prekryv_se_zpozdenim, seriove_statistiky, statistiky_mezer
from tests.conftest import nahodne_tahy


def _hrubou_silou(size, drawn, fn):
    out: dict[int, float] = {}
    combos = list(combinations(range(1, size + 1), drawn))
    for c in combos:
        out[fn(c)] = out.get(fn(c), 0) + 1 / len(combos)
    return out


def test_rozdeleni_souctu_a_rozpeti_odpovida_vyctu():
    for size, drawn in ((5, 3), (10, 4)):
        brute_sum = _hrubou_silou(size, drawn, sum)
        for s, p in rozdeleni_souctu(size, drawn).items():
            assert math.isclose(p, brute_sum[s])
        brute_rng = _hrubou_silou(size, drawn, lambda c: max(c) - min(c))
        for r, p in rozdeleni_rozpeti(size, drawn).items():
            assert math.isclose(p, brute_rng.get(r, 0.0), abs_tol=1e-12)
    assert rozdeleni_souctu(5, 3)[6] == 1 / 10  # jen {1, 2, 3}


def test_rozdeleni_sousedu_odpovida_vyctu():
    brute = _hrubou_silou(10, 4, sousedni_dvojice)
    for c, p in enumerate(rozdeleni_sousedu(10, 4)):
        assert math.isclose(p, brute.get(c, 0.0), abs_tol=1e-12)
    assert sousedni_dvojice([3, 1, 2, 7]) == 2


def test_kvantilove_tridy_pokryji_pravdepodobnost():
    mapping, probs, labels = kvantilove_tridy({1: 0.2, 2: 0.2, 3: 0.2, 4: 0.2, 5: 0.2})
    assert mapping == {1: 0, 2: 1, 3: 2, 4: 3, 5: 4} and math.isclose(sum(probs), 1.0) and labels[0] == "1–1"


def test_dobra_shoda_slouci_ridke_bunky():
    res = testuj_dobrou_shodu([50, 50, 1, 0], [0.5, 0.49, 0.009, 0.001])
    assert res["df"] == 1  # dvě řídké koncové buňky se slijí do druhé
    assert testuj_dobrou_shodu([10, 10], [0.5, 0.5])["stat"] == 0.0


def test_kontingence_behy_a_trend():
    assert testuj_kontingenci([[10, 10], [10, 10]])["stat"] == 0.0
    assert testuj_kontingenci([[20, 0], [0, 20]])["p"] < 0.001
    assert testuj_behy([True, False] * 20)["z"] > 5  # střídání = příliš mnoho běhů
    assert testuj_behy([True] * 20 + [False] * 20)["z"] < -5
    up = mann_kendall_test(list(range(30)))
    assert up["s"] == 30 * 29 // 2 and up["tau"] == 1.0 and up["p"] < 1e-6
    seq = [3, 1, 2, 2, 5, 4, 1, 6]
    brute = sum((b > a) - (b < a) for i, a in enumerate(seq) for b in seq[i + 1:])
    assert mann_kendall_test(seq)["s"] == brute
    assert pearsonova_korelace(list(range(20)), [2 * x + 1 for x in range(20)])["r"] > 0.999


def test_statistiky_struktury_ferova_data_a_tvary():
    draws = nahodne_tahy(3000, seed=3)
    st = statistiky_struktury(draws, 49, 6)
    assert math.isclose(st["odd"]["mean_expected"], 6 * 25 / 49, abs_tol=1e-3)
    assert st["odd"]["p"] > 0.001 and st["low"]["p"] > 0.001 and st["sum_classes"]["p"] > 0.001
    assert sum(r["observed"] for r in st["consecutive"]["rows"]) == 3000
    assert len(st["groups"]["rows"]) == 5 and st["groups"]["rows"][-1]["label"] == "41–49"
    assert statistiky_struktury(draws, 6, 6) is None


def test_profil_tahu_a_sance_na_shodu():
    prof = profil_tahu([1, 2, 3, 4, 5, 6], 49, 6)
    assert prof["sum"] == 21 and prof["sum_percentile"] < 1 and prof["adjacent_pairs"] == 5
    odds = sance_na_shodu(49, 6, 6)
    assert odds[0]["matches"] == 6 and round(odds[0]["one_in"]) == 13983816
    assert math.isclose(sum(r["p"] for r in odds), 1.0)


def test_rozdeleni_poradove_statistiky_a_pozice():
    pmf = rozdeleni_poradove_statistiky(1, 49, 6)
    assert math.isclose(sum(pmf.values()), 1.0) and math.isclose(pmf[1], 6 / 49)
    res = poradove_statistiky(nahodne_tahy(2000, seed=5), 49, 6)
    assert [p["mean_expected"] for p in res["positions"]] == [round(i * 50 / 7, 2) for i in range(1, 7)]
    assert res["delta_expected"] == round(50 / 7, 2)


def test_prekryv_se_zpozdenim_odhali_opakovane_tahy():
    fair = prekryv_se_zpozdenim(nahodne_tahy(2000, seed=7), 49, 6)
    assert len(fair) == 10 and math.isclose(fair[0]["mean_expected"], 36 / 49, abs_tol=1e-3)
    sticky = [[1, 2, 3, 4, 5, 6]] * 200
    assert prekryv_se_zpozdenim(sticky, 49, 6)[0]["p"] < 1e-6


def test_hazard_mezer_je_u_ferovych_tahu_plochy():
    g = statistiky_mezer(nahodne_tahy(5000, seed=11), 49, 6)
    assert abs(g["mean"] - g["mean_expected"]) < 0.3
    assert all(abs(h["hazard"] - 6 / 49) < 0.03 for h in g["hazard"])
    assert hypergeometricka_pravdepodobnost(49, 6, 6, 6) == 1 / math.comb(49, 6)


def test_vlnka_bily_sum_a_seriovy_balik():
    w = haarova_vlnka([float(sum(d)) for d in nahodne_tahy(1024, seed=2)])
    assert w["draws"] == 1024 and all(lv["q"] > 0.01 for lv in w["levels"])
    assert seriove_statistiky(nahodne_tahy(800, seed=4), 49, 6)["sum_trend"] is not None


def test_kalendar_a_struktura_podle_casu_tahu():
    draws = nahodne_tahy(800, seed=9)
    dates = [datetime(2024, 1, 1) + timedelta(days=i) for i in range(800)]
    cal = kalendarni_statistiky(draws, dates, 49, 6)
    assert len(cal["weekday"]["categories"]) == 7 and cal["weekday"]["df"] == 6 * 48
    assert cal["holiday"] is None  # méně než 30 svátečních tahů
    assert testuj_kategorie({"a": draws[:20], "b": draws[20:]}, 49, 6) is None
    ss = struktura_podle_casu_tahu({"x": draws[:400], "y": draws[400:]}, 49, 6)
    assert ss["slots"] == ["x", "y"] and len(ss["rows"]) == 3


def test_markov_ctverice_a_posledni_tah():
    draws = nahodne_tahy(1500, seed=12)
    mk = testuj_markov(draws, 49, 6)
    assert mk["tested"] == 49 and mk["significant"] <= 3 and len(mk["epochs"]) == 4
    quads = nejcastejsi_kombinace(draws, 49, 6, 4)
    assert quads["tuples"] == math.comb(49, 4) and quads["significant"] == 0
    ld = profil_posledniho_tahu(draws, 49, 6)
    assert len(ld["numbers"]) == 6 and ld["analogues"]["need"] == 3
