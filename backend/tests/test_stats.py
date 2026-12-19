import math

from app.stats.backtest import postupny_zpetny_test
from app.stats.descriptive import poradi_na_pozicich, statistiky_souctu, tabulka_cisel, teoreticka_mezera
from app.stats.hypothesis import bh_korekce, chi2_p_hodnota, poissonova_p_dvoustranna, testuj_rovnomernost
from app.stats.relations import nejcastejsi_kombinace, porovnej_casy_tahu, prechody_z_posledniho
from tests.conftest import nahodne_tahy


def test_chi2_p_hodnota_referencni_hodnoty():
    assert math.isclose(chi2_p_hodnota(3.841, 1), 0.05, abs_tol=1e-3)
    assert math.isclose(chi2_p_hodnota(48, 48), 0.4734, abs_tol=2e-3)
    assert chi2_p_hodnota(0, 5) == 1.0


def test_meze_dvoustranne_poissonovy_p():
    assert math.isclose(poissonova_p_dvoustranna(10, 10), 1.0, abs_tol=0.15) or poissonova_p_dvoustranna(10, 10) > 0.8
    assert poissonova_p_dvoustranna(40, 10) < 1e-6


def test_bh_korekce_drzi_poradi_a_je_monotonni():
    q = bh_korekce([0.01, 0.04, 0.03, 0.5])
    assert q[0] == 0.04 and q[3] == 0.5
    assert all(0 <= v <= 1 for v in q)


def test_rovnomernost_korigovana_na_tahy_bez_vraceni():
    # Při H0 by korigovaná statistika měla mít průměr kolem N-1 = 48.
    stats = [testuj_rovnomernost(_cetnosti(nahodne_tahy(2000, seed=s)), 2000, 49, 6)["stat"] for s in range(30)]
    assert 40 < sum(stats) / len(stats) < 56


def _cetnosti(draws):
    c = [0] * 49
    for d in draws:
        for x in d:
            c[x - 1] += 1
    return c


def test_mezery_v_tabulce_cisel():
    draws = [[1, 2], [3, 4], [1, 3], [5, 6]]
    rows = {r["n"]: r for r in tabulka_cisel(draws, 6, 2, windows=(2, 4))}
    assert rows[1]["count"] == 2 and rows[1]["gap"] == 1 and rows[1]["mean_gap"] == 1
    assert rows[2]["gap"] == 3 and rows[6]["gap"] == 0
    assert rows[1]["windows"] == {"2": 1, "4": 2}


def test_teoreticka_mezera_maxa():
    assert math.isclose(teoreticka_mezera(49, 6), 43 / 6)


def test_statistiky_souctu_ocekavane_momenty():
    s = statistiky_souctu(nahodne_tahy(3000), 49, 6)
    assert s["sum_mean_expected"] == 150.0
    assert abs(s["sum_z"]) < 4


def test_tvar_poradi_na_pozicich():
    out = poradi_na_pozicich(nahodne_tahy(200, size=26, drawn=22), 26, 22)
    assert len(out) == 22 and out[0]["position"] == 1


def test_prechody_a_kombinace_ve_ferovych_datech_nic_nenajdou():
    draws = nahodne_tahy(3000)
    tr = prechody_z_posledniho(draws, 49, 6)
    assert tr["tests"] == 6 * 49 and tr["significant"] <= 2
    pairs = nejcastejsi_kombinace(draws, 49, 6, 2)
    assert pairs["tuples"] == math.comb(49, 2)
    assert pairs["top"][0]["ratio"] > 1  # prokletí vítěze...
    assert pairs["top"][0]["q"] > 0.01  # ...které korekce odhalí


def test_kombinace_se_preskoci_kdyz_jsou_moc_drahe():
    assert nejcastejsi_kombinace(nahodne_tahy(100000, size=80, drawn=20), 80, 20, 3) is None


def test_pravidla_zpetneho_testu_nelze_odlisit_od_nahody():
    result = postupny_zpetny_test(nahodne_tahy(3000), 49, 6, pick=8, max_steps=1500)
    assert result["expected_hits"] == round(8 * 6 / 49, 4)
    for rule in result["rules"]:
        lo, hi = rule["ci95"]
        assert lo < result["expected_hits"] + 0.12 and hi > result["expected_hits"] - 0.12


def test_porovnani_casu_tahu():
    out = porovnej_casy_tahu({"a": nahodne_tahy(500, seed=1), "b": nahodne_tahy(500, seed=2)}, 49, 6)
    assert out["df"] == 48 and 0 <= out["p"] <= 1
