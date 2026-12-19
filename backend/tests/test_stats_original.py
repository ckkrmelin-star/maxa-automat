"""Tests of the port of the original app's model (wave, report, audit, daily analysis)."""
import math
from datetime import datetime, timedelta

from app.stats.audit import WINDOW, model_audit, predictions, window_rows
from app.stats.daily import daily_analysis, last_draw_table, poisson_upper
from app.stats.original import original_cards
from app.stats.report import advanced, final_ten, markov_top, pick_from_links
from app.stats.wave import Thresholds, kombi_split, number_rows, orthogonal_split, wave_model
from tests.conftest import random_draws


def test_number_rows_hand_checked():
    draws = [[1, 2, 3], [1, 4, 5], [2, 3, 6], [1, 2, 7]]
    rows, mats = number_rows(draws, 10, 3, 3)
    r1 = rows[0]
    assert (r1["cAll"], r1["gap"], r1["avgGap"], r1["maxGap"]) == (3, 0, 0.5, 1)
    # hazard: gaps [0, 1], current gap 0 -> 1 ended, 2 reached, prior 1/p = 3.33
    assert r1["hazard"] == round((1 + 1) / (2 + 3.33) * 100, 2)
    assert mats["trans"][2][3] == 0 and mats["trans"][3][1] == 2 and mats["cooc"][1][2] == 2
    assert rows[9]["gap"] == 4 and rows[9]["avgGap"] == round(7 / 3, 2)  # never drawn: default (1-p)/p
    assert sum(r["hlasy"] for r in rows) == 8 * 3


def test_thresholds_equal_original_for_maxa():
    th = Thresholds(49, 6)
    assert (th.c100_wave, th.gap_frozen, th.gap_cap) == (15, 18, 35)
    assert th.regime(3, 15, 70, 2, 13.0, 1.0) == "ROZJETÁ VLNA"
    assert th.regime(0, 5, 50, 20, 8.0, -5.0) == "ZMRZLÉ"
    assert th.regime(2, 10, 60, 13, 10.0, 0.0) == "ÚTLUM"


def test_kombi_split_prefers_cooccurring_numbers():
    cooc = [[0] * 10 for _ in range(10)]
    for a, b in ((1, 2), (1, 3), (2, 3)):
        cooc[a][b] = cooc[b][a] = 5
    cooc[4][5] = cooc[5][4] = 3
    out = kombi_split([5, 4, 3, 2, 1, 6, 7, 8], cooc)
    assert out["T"] == [1, 2, 3] and out["D1"] == [4, 5] and out["D2"] == [6, 7] and out["S"] == [8]


def test_pick_from_links_structure():
    pairs = {(1, 2): 9, (3, 4): 8, (5, 6): 7}
    triples = {(1, 2, 3): 4, (2, 3, 4): 4}
    res = pick_from_links(pairs, triples, hot=[9, 8, 7], delayed=[20, 1], target=8)
    # (1, 2) may share the triple; (3, 4) is still allowed because no number repeats between pairs
    assert res["trojice"] == [1, 2, 3] and res["dvojice"] == [[1, 2], [3, 4]] and res["solo"] == [20]
    assert res["cisla"] == [1, 2, 3, 4, 7, 8, 9, 20]  # topped up with hot numbers


def test_final_ten_and_advanced_shapes():
    draws = random_draws(400, seed=21)
    ft = final_ten(draws, 49, 6, 8)
    assert len(ft["final_ten"]["cisla"]) == 10 and 10 <= ft["convergence_point"] <= 400
    adv = advanced(draws, 49, 6, cloud=True)
    assert len(adv["pozicni_top"]) == 6 and len(adv["sousedni_prechody"]) == 6 and len(adv["doporucene_prechody"]) == 8
    assert markov_top([[1, 2], [3, 4], [1, 2]])["top"][0]["count"] == 1


def test_incremental_audit_equals_direct_window_scoring():
    size, drawn, pick = 15, 3, 4
    draws = random_draws(620, size=size, drawn=drawn, seed=5)
    res = model_audit(draws, size, drawn, pick)
    steps = min(WINDOW, len(draws) - 60)
    hits = {k: 0 for k in ("vlna", "rep", "combo", "orto9", "cold", "ksink")}
    for step in range(len(draws) - steps, len(draws)):
        preds = predictions(window_rows(draws[max(0, step - WINDOW):step], size, drawn), pick)
        for k, chosen in preds.items():
            hits[k] += sum(1 for x in chosen if x in draws[step])
    for row in res["rows"]:
        assert math.isclose(row["avg"], round(hits[row["key"]] / steps, 3))
    assert all(r["p"] > 0.001 for r in res["rows"])


def test_daily_analysis_and_last_draw_table():
    draws = random_draws(300, seed=8)
    dates = [datetime(2025, 1, 1) + timedelta(hours=12 * i) for i in range(300)]
    model, _ = wave_model(draws, 49, 6, 8)
    daily = daily_analysis(model, draws, dates, 49, 6, 2, "vecer")
    assert len(daily["core"]) == 8 and len(daily["groups"]["A"]) == 3 and len(daily["evaluation"]) == 6
    table = last_draw_table(model["rows"], draws[-1], draws, None, 49, 6)
    assert len(table["rows"]) == 6 and all("same" not in r for r in table["rows"])
    assert poisson_upper(5, 10) == 1.0 and 0 < poisson_upper(20, 10) < 0.01
    orto = orthogonal_split(model)
    assert len(set(orto["t1"] + orto["t2"] + orto["d1"] + orto["s1"])) == 9


def test_original_cards_bundle():
    draws = random_draws(200, size=50, drawn=5, seed=2)
    dates = [datetime(2025, 1, 1) + timedelta(days=i) for i in range(200)]
    m = original_cards(draws, dates, 50, 5, 8, all_seqs=draws, same_seqs=None, cloud=True, target_day=0,
                       target_slot=None)
    assert m["random_hit_pct"] == 10.0 and len(m["tournament"]) == 5
    assert all(len(r["current"]) in (8, 9) for r in m["audit"]["rows"])
