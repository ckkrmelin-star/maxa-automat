"""Unit tests for the descriptive tests ported from the original report (small hand-checked inputs)."""
import math
from datetime import datetime, timedelta
from itertools import combinations

from app.stats.hypothesis import contingency_test, gof_test, hypergeom_pmf, mann_kendall, pearson, runs_test
from app.stats.lastdraw import last_draw_profile
from app.stats.positional import order_stat_pmf, order_stats
from app.stats.relations import markov_test, top_combinations
from app.stats.seasonal import calendar_stats, category_test, slot_structure
from app.stats.structure import (
    adjacent_pairs,
    consecutive_pmf,
    draw_profile,
    match_odds,
    quantile_classes,
    range_pmf,
    structure_stats,
    sum_pmf,
)
from app.stats.temporal import gap_stats, haar_wavelet, overlap_lags, serial_stats
from tests.conftest import random_draws


def _brute(size, drawn, fn):
    out: dict[int, float] = {}
    combos = list(combinations(range(1, size + 1), drawn))
    for c in combos:
        out[fn(c)] = out.get(fn(c), 0) + 1 / len(combos)
    return out


def test_sum_and_range_pmf_match_enumeration():
    for size, drawn in ((5, 3), (10, 4)):
        brute_sum = _brute(size, drawn, sum)
        for s, p in sum_pmf(size, drawn).items():
            assert math.isclose(p, brute_sum[s])
        brute_rng = _brute(size, drawn, lambda c: max(c) - min(c))
        for r, p in range_pmf(size, drawn).items():
            assert math.isclose(p, brute_rng.get(r, 0.0), abs_tol=1e-12)
    assert sum_pmf(5, 3)[6] == 1 / 10  # only {1, 2, 3}


def test_consecutive_pmf_matches_enumeration():
    brute = _brute(10, 4, adjacent_pairs)
    for c, p in enumerate(consecutive_pmf(10, 4)):
        assert math.isclose(p, brute.get(c, 0.0), abs_tol=1e-12)
    assert adjacent_pairs([3, 1, 2, 7]) == 2


def test_quantile_classes_cover_probability():
    mapping, probs, labels = quantile_classes({1: 0.2, 2: 0.2, 3: 0.2, 4: 0.2, 5: 0.2})
    assert mapping == {1: 0, 2: 1, 3: 2, 4: 3, 5: 4} and math.isclose(sum(probs), 1.0) and labels[0] == "1–1"


def test_gof_merges_sparse_cells():
    res = gof_test([50, 50, 1, 0], [0.5, 0.49, 0.009, 0.001])
    assert res["df"] == 1  # the two sparse tail cells are merged into the second one
    assert gof_test([10, 10], [0.5, 0.5])["stat"] == 0.0


def test_contingency_and_runs_and_trend():
    assert contingency_test([[10, 10], [10, 10]])["stat"] == 0.0
    assert contingency_test([[20, 0], [0, 20]])["p"] < 0.001
    assert runs_test([True, False] * 20)["z"] > 5  # alternating = too many runs
    assert runs_test([True] * 20 + [False] * 20)["z"] < -5
    up = mann_kendall(list(range(30)))
    assert up["s"] == 30 * 29 // 2 and up["tau"] == 1.0 and up["p"] < 1e-6
    seq = [3, 1, 2, 2, 5, 4, 1, 6]
    brute = sum((b > a) - (b < a) for i, a in enumerate(seq) for b in seq[i + 1:])
    assert mann_kendall(seq)["s"] == brute
    assert pearson(list(range(20)), [2 * x + 1 for x in range(20)])["r"] > 0.999


def test_structure_stats_fair_data_and_shapes():
    draws = random_draws(3000, seed=3)
    st = structure_stats(draws, 49, 6)
    assert math.isclose(st["odd"]["mean_expected"], 6 * 25 / 49, abs_tol=1e-3)
    assert st["odd"]["p"] > 0.001 and st["low"]["p"] > 0.001 and st["sum_classes"]["p"] > 0.001
    assert sum(r["observed"] for r in st["consecutive"]["rows"]) == 3000
    assert len(st["groups"]["rows"]) == 5 and st["groups"]["rows"][-1]["label"] == "41–49"
    assert structure_stats(draws, 6, 6) is None


def test_draw_profile_and_match_odds():
    prof = draw_profile([1, 2, 3, 4, 5, 6], 49, 6)
    assert prof["sum"] == 21 and prof["sum_percentile"] < 1 and prof["adjacent_pairs"] == 5
    odds = match_odds(49, 6, 6)
    assert odds[0]["matches"] == 6 and round(odds[0]["one_in"]) == 13983816
    assert math.isclose(sum(r["p"] for r in odds), 1.0)


def test_order_stat_pmf_and_positions():
    pmf = order_stat_pmf(1, 49, 6)
    assert math.isclose(sum(pmf.values()), 1.0) and math.isclose(pmf[1], 6 / 49)
    res = order_stats(random_draws(2000, seed=5), 49, 6)
    assert [p["mean_expected"] for p in res["positions"]] == [round(i * 50 / 7, 2) for i in range(1, 7)]
    assert res["delta_expected"] == round(50 / 7, 2)


def test_overlap_lags_detects_repeated_draws():
    fair = overlap_lags(random_draws(2000, seed=7), 49, 6)
    assert len(fair) == 10 and math.isclose(fair[0]["mean_expected"], 36 / 49, abs_tol=1e-3)
    sticky = [[1, 2, 3, 4, 5, 6]] * 200
    assert overlap_lags(sticky, 49, 6)[0]["p"] < 1e-6


def test_gap_stats_hazard_is_flat_for_fair_draws():
    g = gap_stats(random_draws(5000, seed=11), 49, 6)
    assert abs(g["mean"] - g["mean_expected"]) < 0.3
    assert all(abs(h["hazard"] - 6 / 49) < 0.03 for h in g["hazard"])
    assert hypergeom_pmf(49, 6, 6, 6) == 1 / math.comb(49, 6)


def test_wavelet_white_noise_and_serial_bundle():
    w = haar_wavelet([float(sum(d)) for d in random_draws(1024, seed=2)])
    assert w["draws"] == 1024 and all(lv["q"] > 0.01 for lv in w["levels"])
    assert serial_stats(random_draws(800, seed=4), 49, 6)["sum_trend"] is not None


def test_calendar_and_slot_structure():
    draws = random_draws(800, seed=9)
    dates = [datetime(2024, 1, 1) + timedelta(days=i) for i in range(800)]
    cal = calendar_stats(draws, dates, 49, 6)
    assert len(cal["weekday"]["categories"]) == 7 and cal["weekday"]["df"] == 6 * 48
    assert cal["holiday"] is None  # fewer than 30 holiday draws
    assert category_test({"a": draws[:20], "b": draws[20:]}, 49, 6) is None
    ss = slot_structure({"x": draws[:400], "y": draws[400:]}, 49, 6)
    assert ss["slots"] == ["x", "y"] and len(ss["rows"]) == 3


def test_markov_quads_and_last_draw():
    draws = random_draws(1500, seed=12)
    mk = markov_test(draws, 49, 6)
    assert mk["tested"] == 49 and mk["significant"] <= 3 and len(mk["epochs"]) == 4
    quads = top_combinations(draws, 49, 6, 4)
    assert quads["tuples"] == math.comb(49, 4) and quads["significant"] == 0
    ld = last_draw_profile(draws, 49, 6)
    assert len(ld["numbers"]) == 6 and ld["analogues"]["need"] == 3
