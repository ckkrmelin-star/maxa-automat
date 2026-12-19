import math

from app.stats.backtest import walk_forward
from app.stats.descriptive import number_table, ordered_positions, sum_stats, theoretical_gap
from app.stats.hypothesis import bh_adjust, chi2_sf, poisson_two_sided, uniformity_test
from app.stats.relations import compare_slots, top_combinations, transitions_from_last
from tests.conftest import random_draws


def test_chi2_sf_reference_values():
    assert math.isclose(chi2_sf(3.841, 1), 0.05, abs_tol=1e-3)
    assert math.isclose(chi2_sf(48, 48), 0.4734, abs_tol=2e-3)
    assert chi2_sf(0, 5) == 1.0


def test_poisson_two_sided_bounds():
    assert math.isclose(poisson_two_sided(10, 10), 1.0, abs_tol=0.15) or poisson_two_sided(10, 10) > 0.8
    assert poisson_two_sided(40, 10) < 1e-6


def test_bh_adjust_keeps_order_and_is_monotone():
    q = bh_adjust([0.01, 0.04, 0.03, 0.5])
    assert q[0] == 0.04 and q[3] == 0.5
    assert all(0 <= v <= 1 for v in q)


def test_uniformity_corrected_for_draws_without_replacement():
    # Under H0 the corrected statistic should average around N-1 = 48.
    stats = [uniformity_test(_counts(random_draws(2000, seed=s)), 2000, 49, 6)["stat"] for s in range(30)]
    assert 40 < sum(stats) / len(stats) < 56


def _counts(draws):
    c = [0] * 49
    for d in draws:
        for x in d:
            c[x - 1] += 1
    return c


def test_number_table_gaps():
    draws = [[1, 2], [3, 4], [1, 3], [5, 6]]
    rows = {r["n"]: r for r in number_table(draws, 6, 2, windows=(2, 4))}
    assert rows[1]["count"] == 2 and rows[1]["gap"] == 1 and rows[1]["mean_gap"] == 1
    assert rows[2]["gap"] == 3 and rows[6]["gap"] == 0
    assert rows[1]["windows"] == {"2": 1, "4": 2}


def test_theoretical_gap_maxa():
    assert math.isclose(theoretical_gap(49, 6), 43 / 6)


def test_sum_stats_expected_moments():
    s = sum_stats(random_draws(3000), 49, 6)
    assert s["sum_mean_expected"] == 150.0
    assert abs(s["sum_z"]) < 4


def test_ordered_positions_shape():
    out = ordered_positions(random_draws(200, size=26, drawn=22), 26, 22)
    assert len(out) == 22 and out[0]["position"] == 1


def test_transitions_and_combinations_find_nothing_in_fair_data():
    draws = random_draws(3000)
    tr = transitions_from_last(draws, 49, 6)
    assert tr["tests"] == 6 * 49 and tr["significant"] <= 2
    pairs = top_combinations(draws, 49, 6, 2)
    assert pairs["tuples"] == math.comb(49, 2)
    assert pairs["top"][0]["ratio"] > 1  # the winner's curse...
    assert pairs["top"][0]["q"] > 0.01  # ...which the correction exposes


def test_combinations_skip_when_too_expensive():
    assert top_combinations(random_draws(100000, size=80, drawn=20), 80, 20, 3) is None


def test_backtest_rules_are_indistinguishable_from_chance():
    result = walk_forward(random_draws(3000), 49, 6, pick=8, max_steps=1500)
    assert result["expected_hits"] == round(8 * 6 / 49, 4)
    for rule in result["rules"]:
        lo, hi = rule["ci95"]
        assert lo < result["expected_hits"] + 0.12 and hi > result["expected_hits"] - 0.12


def test_compare_slots():
    out = compare_slots({"a": random_draws(500, seed=1), "b": random_draws(500, seed=2)}, 49, 6)
    assert out["df"] == 48 and 0 <= out["p"] <= 1
