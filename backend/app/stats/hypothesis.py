"""Small statistics toolbox without scipy: chi-square, normal, Poisson and BH."""
import math
from collections.abc import Sequence


def _gamma_series(a: float, x: float, itmax: int = 500, eps: float = 3e-12) -> float:
    term = total = 1.0 / a
    ap = a
    for _ in range(itmax):
        ap += 1
        term *= x / ap
        total += term
        if abs(term) < abs(total) * eps:
            break
    return total * math.exp(-x + a * math.log(x) - math.lgamma(a))


def _gamma_cf(a: float, x: float, itmax: int = 500, eps: float = 3e-12) -> float:
    tiny = 1e-300
    b = x + 1 - a
    c = 1 / tiny
    d = 1 / b
    h = d
    for i in range(1, itmax + 1):
        an = -i * (i - a)
        b += 2
        d = an * d + b
        d = tiny if abs(d) < tiny else d
        c = b + an / c
        c = tiny if abs(c) < tiny else c
        d = 1 / d
        delta = d * c
        h *= delta
        if abs(delta - 1) < eps:
            break
    return math.exp(-x + a * math.log(x) - math.lgamma(a)) * h


def chi2_sf(stat: float, df: int) -> float:
    """Survival function (p-value) of the chi-square distribution."""
    if stat <= 0:
        return 1.0
    a, x = df / 2.0, stat / 2.0
    if x < a + 1:
        return max(0.0, 1.0 - _gamma_series(a, x))
    return min(1.0, _gamma_cf(a, x))


def normal_sf(z: float) -> float:
    return 0.5 * math.erfc(z / math.sqrt(2))


def two_sided_normal_p(z: float) -> float:
    return min(1.0, 2 * normal_sf(abs(z)))


def uniformity_test(counts: Sequence[int], n_draws: int, size: int, drawn: int) -> dict:
    """Pearson chi-square for "every number equally likely" in a k-of-N lottery.

    Numbers within one draw are drawn without replacement, so under H0 the
    Pearson statistic has mean N-k instead of N-1; scaling by (N-1)/(N-k)
    restores the chi2(N-1) reference distribution.
    """
    if n_draws == 0:
        return {"stat": 0.0, "df": size - 1, "p": 1.0, "expected": 0.0}
    expected = n_draws * drawn / size
    raw = sum((c - expected) ** 2 / expected for c in counts)
    scale = (size - 1) / (size - drawn) if drawn < size else 1.0
    stat = raw * scale
    return {"stat": round(stat, 2), "df": size - 1, "p": chi2_sf(stat, size - 1),
            "expected": round(expected, 2)}


def _log_poisson_pmf(k: int, lam: float) -> float:
    return k * math.log(lam) - lam - math.lgamma(k + 1)


def poisson_two_sided(k: int, lam: float) -> float:
    """Exact two-sided Poisson p-value: total mass of outcomes no likelier than k."""
    if lam <= 0:
        return 1.0 if k == 0 else 0.0
    ref = _log_poisson_pmf(k, lam) + 1e-9
    hi = int(max(k, lam) + 12 * math.sqrt(lam) + 20)
    total = 0.0
    for i in range(hi + 1):
        lp = _log_poisson_pmf(i, lam)
        if lp <= ref:
            total += math.exp(lp)
    return min(1.0, total)


def bh_adjust(pvalues: Sequence[float]) -> list[float]:
    """Benjamini-Hochberg q-values, returned in the input order."""
    m = len(pvalues)
    if m == 0:
        return []
    order = sorted(range(m), key=lambda i: pvalues[i])
    q = [0.0] * m
    running = 1.0
    for rank in range(m, 0, -1):
        idx = order[rank - 1]
        running = min(running, pvalues[idx] * m / rank)
        q[idx] = running
    return q


def mean_ci(mean: float, sd: float, n: int, z: float = 1.96) -> tuple[float, float]:
    if n <= 0:
        return (mean, mean)
    half = z * sd / math.sqrt(n)
    return (mean - half, mean + half)


def hypergeom_pmf(total: int, good: int, sample: int, x: int) -> float:
    """P(X = x): x "good" items in a sample of `sample` drawn without replacement."""
    if x < 0 or x > good or sample - x > total - good or x > sample:
        return 0.0
    return math.comb(good, x) * math.comb(total - good, sample - x) / math.comb(total, sample)


def gof_test(observed: Sequence[int], probs: Sequence[float], min_expected: float = 5.0) -> dict:
    """Pearson goodness of fit against known cell probabilities.

    Neighbouring cells are merged until each has an expected count of at least
    `min_expected`, so sparse tails do not inflate the statistic.
    """
    n = sum(observed)
    if n == 0:
        return {"stat": 0.0, "df": 0, "p": 1.0}
    cells: list[list[float]] = []
    acc_o, acc_e = 0.0, 0.0
    for o, p in zip(observed, probs, strict=True):
        acc_o += o
        acc_e += n * p
        if acc_e >= min_expected:
            cells.append([acc_o, acc_e])
            acc_o, acc_e = 0.0, 0.0
    if acc_e > 0 or acc_o > 0:
        if cells:
            cells[-1][0] += acc_o
            cells[-1][1] += acc_e
        else:
            cells.append([acc_o, acc_e])
    df = len(cells) - 1
    if df < 1:
        return {"stat": 0.0, "df": 0, "p": 1.0}
    stat = sum((o - e) ** 2 / e for o, e in cells if e > 0)
    return {"stat": round(stat, 2), "df": df, "p": chi2_sf(stat, df)}


def contingency_test(table: Sequence[Sequence[float]], scale: float = 1.0) -> dict:
    """Chi-square test of independence of an r x c table (empty rows/columns dropped).

    `scale` corrects for cells that are not independent multinomial counts, e.g.
    (N-1)/(N-k) for number counts of a k-of-N lottery.
    """
    rows = [r for r in table if sum(r) > 0]
    if len(rows) < 2:
        return {"stat": 0.0, "df": 0, "p": 1.0}
    cols = [j for j in range(len(rows[0])) if sum(r[j] for r in rows) > 0]
    if len(cols) < 2:
        return {"stat": 0.0, "df": 0, "p": 1.0}
    col_tot = {j: sum(r[j] for r in rows) for j in cols}
    grand = sum(col_tot.values())
    stat = 0.0
    for r in rows:
        row_tot = sum(r[j] for j in cols)
        for j in cols:
            e = row_tot * col_tot[j] / grand
            if e > 0:
                stat += (r[j] - e) ** 2 / e
    stat *= scale
    df = (len(rows) - 1) * (len(cols) - 1)
    return {"stat": round(stat, 2), "df": df, "p": chi2_sf(stat, df)}


def runs_test(seq: Sequence[bool]) -> dict | None:
    """Wald-Wolfowitz runs test: do equal values cluster more or less than chance?"""
    n1 = sum(1 for x in seq if x)
    n2 = len(seq) - n1
    if n1 == 0 or n2 == 0 or len(seq) < 20:
        return None
    runs = 1 + sum(1 for a, b in zip(seq[:-1], seq[1:], strict=True) if a != b)
    n = n1 + n2
    mean = 2 * n1 * n2 / n + 1
    var = 2 * n1 * n2 * (2 * n1 * n2 - n) / (n * n * (n - 1))
    z = (runs - mean) / math.sqrt(var) if var > 0 else 0.0
    return {"runs": runs, "expected": round(mean, 1), "z": round(z, 2), "p": two_sided_normal_p(z)}


def mann_kendall(seq: Sequence[float]) -> dict | None:
    """Mann-Kendall monotonic trend test in O(n log n) (Fenwick tree), with tie correction."""
    n = len(seq)
    if n < 8:
        return None
    ranks = {v: i + 1 for i, v in enumerate(sorted(set(seq)))}
    m = len(ranks)
    tree = [0] * (m + 1)

    def prefix(j: int) -> int:
        total = 0
        while j > 0:
            total += tree[j]
            j -= j & -j
        return total

    s = 0
    for i, v in enumerate(seq):
        r = ranks[v]
        s += prefix(r - 1) - (i - prefix(r))  # earlier smaller values count +1, earlier larger -1
        j = r
        while j <= m:
            tree[j] += 1
            j += j & -j
    ties: dict[float, int] = {}
    for v in seq:
        ties[v] = ties.get(v, 0) + 1
    var = (n * (n - 1) * (2 * n + 5) - sum(t * (t - 1) * (2 * t + 5) for t in ties.values())) / 18
    z = 0.0 if var <= 0 or s == 0 else (s - 1 if s > 0 else s + 1) / math.sqrt(var)
    return {"s": s, "tau": round(s / (n * (n - 1) / 2), 4), "z": round(z, 2), "p": two_sided_normal_p(z)}


def pearson(xs: Sequence[float], ys: Sequence[float]) -> dict | None:
    """Pearson r with a large-sample two-sided p-value (Fisher z)."""
    n = len(xs)
    if n < 10:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    syy = sum((y - my) ** 2 for y in ys)
    if sxx == 0 or syy == 0:
        return None
    r = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / math.sqrt(sxx * syy)
    r = max(-0.999999, min(0.999999, r))
    z = math.atanh(r) * math.sqrt(n - 3)
    return {"r": round(r, 4), "n": n, "p": two_sided_normal_p(z)}
