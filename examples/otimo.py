"""Budgeted face design. Exact integer losses, fixed-block relaxation, oracle."""

from itertools import combinations_with_replacement as dice
from time import perf_counter_ns

type Die = tuple[int, ...]
type Vector = tuple[int, ...]


def event(x: int, y: int, m: int, joint: bool) -> int:
    """Replace a sum by its own double cell if the flag is recorded."""
    return 2 * m - 1 + x if joint and x == y else x + y


def histogram(a: Die, b: Die, m: int, joint: bool) -> Vector:
    """Independent oracle using direct face pairs; labels are zero-based."""
    cells = [0] * (2 * m - 1 + m * joint)
    for x in a:
        for y in b:
            cells[event(x, y, m, joint)] += 1
    return tuple(cells)


def loss(h: Vector, target: Vector, q: int) -> int:
    """Excess mass equals half the absolute error for equal totals."""
    return sum(max(0, q * x - y) for x, y in zip(h, target))


def lower(rows: list[Vector], n: int, target: Vector, q: int) -> int:
    """Relax each cell separately but keep integer sums over n faces."""
    plus = minus = nearest = 0
    for w, values in zip(target, zip(*rows)):
        choices = set(values)
        possible = {0}
        for _ in range(n):
            possible = {a + b for a in possible for b in choices}
        nearest += min(abs(v * q - w) for v in possible)
        plus += max(0, min(possible) * q - w)
        minus += max(0, w - max(possible) * q)
    # Intervals alone discard internal gaps. Include their L1 contribution.
    return max(plus, minus, (nearest + 1) // 2)


def solve(n: int, m: int, joint: bool, weights: Vector, budget: int) -> dict:
    """Compare exhaustive, alternating, and bounded search on identical data."""
    start = perf_counter_ns()
    ds = list(dice(range(m), n))
    cost = [len(set(a)) for a in ds]
    q = sum(weights)
    mass = n * n
    target = tuple(x * mass for x in weights)
    den = mass * q
    residuals = sorted((x % q for x in target), reverse=True)
    floor = sum(residuals[sum(residuals) // q:])
    if budget < 2:
        raise ValueError("infeasible budget")
    oracle = {}
    for i, a in enumerate(ds):
        for j in range(i, len(ds)):
            if cost[i] + cost[j] <= budget:
                h = histogram(a, ds[j], m, joint)
                oracle[i, j] = sum(abs(q * z - t)
                                   for z, t in zip(h, target)) // 2
    opt = min(oracle.values())
    after = perf_counter_ns()

    # Independent cache contains only candidates the heuristic requests.
    from functools import cache

    @cache
    def score(i: int, j: int) -> int:
        return loss(histogram(ds[i], ds[j], m, joint), target, q)

    # Strict alternating descent with a deterministic tie rule.
    def descend(seed: int) -> tuple[int, int, int]:
        i = j = seed
        current = score(i, j)
        while True:
            trial, k = min((score(min(i, x), max(i, x)), x)
                           for x in range(len(ds))
                           if cost[i] + cost[x] <= budget)
            if trial >= current:
                return current, min(i, j), max(i, j)
            current, i, j = trial, k, i

    starts = [i for i, k in enumerate(cost) if k == 1]
    first = descend(starts[0])
    warm = min(map(descend, starts))
    before = perf_counter_ns()
    best, left, right = warm
    visited = 0
    bounds = []
    for i, a in enumerate(ds):
        if cost[i] >= budget:
            continue
        rows = []
        for y in range(m):
            row = [0] * len(weights)
            for x in a:
                row[event(x, y, m, joint)] += 1
            rows.append(tuple(row))
        bound = max(floor, lower(rows, n, target, q))
        bounds.append(bound)
        if bound >= best:
            continue
        for j in range(i, len(ds)):
            if cost[i] + cost[j] > budget:
                continue
            visited += 1
            h = tuple(map(sum, zip(*(rows[y] for y in ds[j]))))
            value = loss(h, target, q)
            if value < best:
                best, left, right = value, i, j
            if best == bound:
                break
    end = perf_counter_ns()
    # Check every individual block, including those skipped by pruning.
    by_i = {i: den for i in range(len(ds))}
    for (i, j), value in oracle.items():
        by_i[i] = min(by_i[i], value)
    if any(l > v for l, v in zip(bounds, (by_i[i] for i, k in
                                         enumerate(cost) if k < budget))):
        raise AssertionError("invalid block bound")
    if not (floor <= min(bounds) <= opt == best == oracle[left, right]):
        raise AssertionError((n, m, budget))
    return dict(n=n, m=m, joint=int(joint), budget=budget, denom=den,
                arithmetic=floor, relaxed=min(bounds), optimum=opt,
                single=first[0], multi=warm[0], feasible=len(oracle),
                visited=visited, warm_calls=score.cache_info().misses,
                 a="".join(str(x+1) for x in ds[left]),
                b="".join(str(x+1) for x in ds[right]),
                oracle_us=(after-start)//1000, warm_us=(before-after)//1000,
                bounded_us=(end-before)//1000)


def main() -> None:
    """Keep timings separate: alternating builds a private score cache."""
    import csv
    import sys

    trap = solve(3, 3, False, (0, 4, 4, 1, 0), 6)
    if trap["optimum"] != 0:
        raise AssertionError("trap oracle")
    try:
        solve(3, 3, False, (0, 4, 4, 1, 0), 1)
    except ValueError:
        pass
    else:
        raise AssertionError("infeasible budget")
    rows = []
    for n, m in [(3, 3), (4, 4), (6, 4), (4, 6), (6, 6)]:
        standard = tuple(range(m))
        for joint in (False, True):
            base = histogram(standard, standard, m, joint)
            shifted = list(base)
            shifted[0 if not joint else 2*m-1] -= 1
            shifted[1] += 1
            for kind, weights in [("uniform", base), ("shift", tuple(shifted))]:
                for cap in sorted({2, min(n, m)+1, 2*min(n, m)}):
                    rows.append(dict(kind=kind, **solve(n, m, joint, weights, cap)))
    writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)


if __name__ == "__main__":
    main()
