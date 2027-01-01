"""Reproduce the three extensions in chapters 21–23. Python 3.12+, stdlib."""
import csv
import json
import platform
import sys
import tracemalloc
from collections import Counter, defaultdict
from fractions import Fraction as F
from functools import cache
from itertools import combinations_with_replacement as pairs, product
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from examples.inversa import Index

type Die = tuple[int, ...]
type Law = tuple[int, ...]
type Pair = tuple[Die, Die]

ROOT = Path(__file__).resolve().parent
A = ((1, 1, 3, 3, 3, 4), (3, 3, 3, 3, 5, 6))
B = ((2, 2, 2, 2, 4, 5), (2, 2, 4, 4, 4, 5))


def dice(n: int, m: int) -> list[Die]:
    """Generate sorted labels once per multiset."""
    return list(pairs(range(1, m + 1), n))


def law(a: Die, b: Die, m: int) -> tuple[Law, Law]:
    """Count faces directly, including repeated labels."""
    sums, diag = [0] * (2 * m - 1), [0] * m
    for x in a:
        for y in b:
            sums[x + y - 2] += 1
            if x == y:
                diag[x - 1] += 1
    return tuple(sums), tuple(diag)


def census(n: int, k: int, m: int) -> list[int]:
    """A mixed pair is identified by face counts, equal sizes are unordered."""
    counts = [Counter() for _ in range(3)]
    items = dice(n, m)
    for a, b in (pairs(items, 2) if n == k else product(items, dice(k, m))):
        s, d = law(a, b, m)
        for tab, key in zip(counts, (s, (s, sum(d)), (s, d)), strict=True):
            tab[key] += 1
    return [counts[0].total()] + [
        sum(x * (x - 1) // 2 for x in tab.values()) for tab in counts
    ]


def race(e: Pair, goal: int) -> list[str]:
    """Return first-player win probability and expected rolls by two recursions."""
    events = Counter((x + y, x == y) for x in e[0] for y in e[1])

    @cache
    def play(i: int, j: int) -> tuple[F, F]:
        win, more = F(0), F(0)
        for (s, bonus), count in events.items():
            if s >= i:
                win += count
            else:
                p, r = play(i - s, j) if bonus else play(j, i - s)
                win += count * (p if bonus else 1 - p)
                more += count * r
        return win / 36, 1 + more / 36

    # Independent forward propagation over absolute positions and player IDs.
    states = {(0, 0, 0): F(1)}
    wins, rolls, mass = F(0), F(0), F(0)
    while states:
        nxt = defaultdict(F)
        for (i, j, turn), prob in states.items():
            rolls += prob
            for x, y in product(*e):
                u, v = (i, j + x + y) if turn else (i + x + y, j)
                if max(u, v) >= goal:
                    mass += prob / 36
                    wins += prob / 36 if turn == 0 else 0
                else:
                    nxt[u, v, turn if x == y else 1 - turn] += prob / 36
        states = nxt
    assert mass == 1 and (wins, rolls) == play(goal, goal)
    return [str(wins), str(rolls), f"{float(wins):.8f}", f"{float(rolls):.8f}"]


def polynomial(a: Die, s: Law, m: int) -> Die | None:
    """Exact long division from the lowest nonzero coefficient."""
    rem = list(s)
    start = a[0] - 1
    coeff = [a.count(i) for i in range(1, m + 1)]
    out = []
    for i in range(m):
        q, r = divmod(rem[start + i], coeff[start])
        if r or q < 0 or len(out) + q > len(a):
            return None
        out.extend([i + 1] * q)
        for j, c in enumerate(coeff):
            rem[i + j] -= q * c
    return tuple(out) if not any(rem) and len(out) == len(a) else None


def benchmark(n: int, m: int) -> dict:
    """One deterministic batch. Measure allocation separately from elapsed time."""
    ds = dice(n, m)
    targets = [law(ds[i], ds[-1-i], m)[0] for i in range(0, len(ds), len(ds)//5)][:5]
    targets += [(n*n - 1, 0, 1) + (0,) * (2*m - 4)]

    def table() -> dict:
        idx = defaultdict(set)
        for a, b in pairs(ds, 2):
            idx[law(a, b, m)[0]].add((a, b))
        return idx

    def scan(s: Law, prune: bool) -> set:
        lo = next(i for i, v in enumerate(s) if v) + 2
        hi = max(i for i, v in enumerate(s) if v) + 2
        return {(a, b) for a, b in pairs(ds, 2)
                if (not prune or (a[0]+b[0] == lo and a[-1]+b[-1] == hi))
                and law(a, b, m)[0] == s}

    def divide(s: Law) -> set:
        return {(a, b) for a in ds if (b := polynomial(a, s, m)) and a <= b}

    def measure(fn, times: int = 3) -> tuple:
        durations = []
        for _ in range(times):
            start = perf_counter_ns()
            result = fn()
            durations.append(perf_counter_ns() - start)
        return result, durations

    report = {"targets": targets, "methods": {}}
    expected = None
    for name, build in (("scan", lambda: None), ("bounds", lambda: None),
                        ("polynomial", lambda: None), ("integer", lambda: Index(n, m)),
                        ("table", table)):
        obj, setup = measure(build)
        query = {"scan": lambda s: scan(s, False), "bounds": lambda s: scan(s, True),
                 "polynomial": divide, "integer": lambda s: obj.solve(s),
                 "table": lambda s: obj.get(s, set())}[name]
        result, runs = measure(lambda: [query(s) for s in targets])
        if expected is None:
            expected = result
        assert result == expected and not result[-1]
        tracemalloc.start()
        held = build()
        peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        del held
        report["methods"][name] = dict(setup_ns=setup, batch_ns=runs, peak=peak,
                                       median_ms=median(runs)/1e6)
    report["solutions"] = list(map(len, expected))
    return report

def costs() -> dict:
    """Optimize six readings by exact integer distances in units of 1/36."""
    stock = tuple(range(1, 7))
    ds = dice(6, 6)
    readings = {
        "sum": lambda x, y: x+y,
        "joint": lambda x, y: (x+y, x == y),
        "threshold": lambda x, y: int(x+y >= 8),
        "combat": lambda x, y: (x > y) - (x < y),
        "max": max,
        "pool": lambda x, y: int(x >= 5) + int(y >= 5),
    }
    # Vary both the target and the observation. Roles matter in combat.
    targets = [A, B, ((1, 1, 2, 2, 3, 6), (1, 3, 4, 4, 5, 6))]
    rows = {}
    for name, read in readings.items():
        def hist(a: Die, b: Die) -> Counter:
            return Counter(read(x, y) for x, y in product(a, b))

        goals = [hist(*e) for e in targets]
        best = {}
        checks = Counter()
        for a, b in (product(ds, repeat=2) if name == "combat" else pairs(ds, 2)):
            tier = int(a != stock) + int(b != stock)
            h = hist(a, b)
            for i, t in enumerate(goals):
                # For equal total mass, TV equals total positive excess.
                error = sum(max(0, v - t[k]) for k, v in h.items())
                for strict in (False, True):
                    if strict and not h.keys() <= t.keys():
                        continue
                    key = (i, strict, tier)
                    checks[key] += 1
                    if key not in best or error < best[key][0]:
                        best[key] = error, a, b
        for key, (error, a, b) in best.items():
            i, strict, tier = key
            # Recount the witness using products of multiplicities.
            law2 = Counter()
            for x in set(a):
                for y in set(b):
                    law2[read(x, y)] += a.count(x)*b.count(y)
            t = goals[i]
            assert 2*error == sum(abs(law2[z]-t[z]) for z in law2.keys() | t.keys())
            assert not strict or law2.keys() <= t.keys()
            rows[f"{name}-{i}-{int(strict)}-{tier}"] = [error, a, b, checks[key]]
    with (ROOT / "tgc-stock.csv").open() as f:
        stock_row = next(r for r in csv.DictReader(f) if r["id"] == "D6")
    with (ROOT / "tgc-printed.csv").open() as f:
        printed = next(r for r in csv.DictReader(f) if r["id"] == "CustomColorD6")
    prices = {}
    for q, alt in [(100, "2.50"), (500, "1.75"), (1000, "1.30")]:
        p = F(stock_row["usd_1000" if q == 1000 else "usd_100"])
        for vendor, c in [("TGC", F(printed[f"usd_{q}"])), ("BGM", F(alt))]:
            assert c > p
            prices[f"{vendor}-{q}"] = [f"{float((2-k)*p+k*c):.4f}" for k in range(3)]
    return dict(rows=rows, prices=prices)


if __name__ == "__main__":
    data = {"python": sys.version, "platform": platform.platform(),
            "cpu": platform.processor(), "bench": {}, "census": {}, "race": {}}
    for n, m in [(4, 4), (6, 5), (6, 6)]:
        data["bench"][f"{n}-{m}"] = benchmark(n, m)
    for n, k in pairs((4, 6, 8), 2):
        data["census"][f"{n}-{k}"] = census(n, k, 5)
    assert census(6, 6, 6) == [106953, 29034, 4101, 1671]
    for goal in [6, 10, 12, 20, 30, 40]:
        data["race"][goal] = [race(e, goal) for e in (A, B)]
    data["costs"] = costs()
    path = ROOT.parent / "results" / "extensoes.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
