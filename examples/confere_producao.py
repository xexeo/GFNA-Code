"""Independent NumPy check of every design block, including impossible ones."""

import csv
from fractions import Fraction
from itertools import combinations_with_replacement
from math import comb

import numpy as np

from examples.producao import OUT, families, read


def audit() -> None:
    """Recompute full sum and joint histograms by matrix multiplication."""
    with (OUT / "production-blocks.csv").open(encoding="utf-8") as file:
        saved = {(r["space"], r["left"], r["right"], r["rule"], int(r["strict"])): r
                 for r in csv.DictReader(file)}
    for space in ("fixed", "free"):
        items = families(space == "free")
        if space == "free":
            for n in (4, 6, 8):
                assert len(set(items[f"C{n}"])) == comb(n+5, n)
        total = 0
        for a, b in combinations_with_replacement(items, 2):
            left, right = items[a], items[b]
            support = max(max(d) for d in left + right)
            labels = range(1, support+1)
            x = np.array([[d.count(i) for i in labels] for d in left], dtype=np.int32)
            y = np.array([[d.count(i) for i in labels] for d in right], dtype=np.int32)
            size = len(left[0]) * len(right[0])
            mask = np.ones((len(left), len(right)), dtype=bool)
            if a == b:
                mask = np.triu(mask)
            total += int(mask.sum())
            goals = {int(r["sum"]): (int(r["total"]), int(r["doubles"]))
                     for r in read("alvo.csv")}
            grid = np.add.outer(list(labels), list(labels))
            for rule in ("S", "SD"):
                error = np.zeros(mask.shape, dtype=np.int32)
                valid = mask.copy()
                for s in range(2, max(9, support*2)+1):
                    goal, bonus = goals.get(s, (0, 0))
                    cells = (grid == s).astype(np.int32)
                    diagonal = cells * np.eye(support, dtype=np.int32)
                    groups = [(cells, goal)] if rule == "S" else [
                        (cells-diagonal, goal-bonus), (diagonal, bonus)]
                    for select, weight in groups:
                        counts = (x @ select) @ y.T
                        error += abs(36 * counts - size * weight)
                        if not weight:
                            valid &= counts == 0
                for strict, region in enumerate((mask, valid)):
                    r = saved.pop((space, a, b, rule, strict))
                    assert int(r["tested"]) == mask.sum()
                    assert int(r["feasible"]) == region.sum()
                    if not region.any():
                        assert not r["tv"] and not r["faces"]
                        continue
                    minimum = int(error[region].min())
                    assert Fraction(r["tv"]) == Fraction(minimum, 72 * size)
                    assert int(r["ties"]) == ((error == minimum) & region).sum()
                    u, v = [tuple(map(int, d.split())) for d in r["faces"].split("/")]
                    i, j = left.index(u), right.index(v)
                    assert region[i, j] and error[i, j] == minimum
        print(space, total)
    assert not saved


def audit_prices() -> None:
    """Reprice blocks with Decimal and test pairwise Pareto dominance."""
    from decimal import Decimal

    stock = {r["id"]: r for r in read("tgc-stock.csv")}
    printouts = {r["id"]: r for r in read("tgc-printed.csv")}
    with (OUT / "production-blocks.csv").open(encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    with (OUT / "production-frontier.csv").open(encoding="utf-8") as file:
        frontier = list(csv.DictReader(file))
    checked = 0
    for copies in (1, 10, 100, 500, 1000):
        groups = {}
        for r in rows:
            if not r["tv"]:
                continue
            names = (r["left"], r["right"])
            cost = Decimal(0)
            for name in names:
                if name in stock:
                    count = copies * names.count(name)
                    step = next(v for v in (1000, 100, 10, 1) if count >= v)
                    cost += Decimal(stock[name][f"usd_{step}"])
                else:
                    product = printouts["CustomColorD" + name[1:]]
                    cost += Decimal(product[f"usd_{copies}"])
            key = r["space"], r["rule"], r["strict"]
            groups.setdefault(key, set()).add((cost, Fraction(r["tv"])))
        for key, points in groups.items():
            expected = {(c, e) for c, e in points if not any(
                x <= c and y <= e and (x < c or y < e) for x, y in points)}
            actual = {(Decimal(r["usd"]), Fraction(r["tv"])) for r in frontier
                      if int(r["copies"]) == copies and
                      (r["space"], r["rule"], r["strict"]) == key}
            assert expected == actual
            checked += len(actual)
    assert checked == len(frontier)
    print("frontier", checked)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Run without -O to enable checks")
    audit()
    audit_prices()
