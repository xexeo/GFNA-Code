"""Count feasible pairs by compatible supports, without scoring face pairs."""

import csv
from collections import Counter
from itertools import combinations, combinations_with_replacement
from math import comb

from examples.producao import OUT, read, write


def supports(model: str) -> Counter:
    """Positive compositions count multisets with exactly this support."""
    n = int(model[1:])
    if model.startswith("D"):
        return Counter({tuple(range(1, n + 1)): 1})
    return Counter({s: comb(n - 1, k - 1)
                    for k in range(1, min(6, n) + 1)
                    for s in combinations(range(1, 7), k)})


def count(a: str, b: str, joint: bool) -> tuple[int, int, int]:
    """Use the allowed bipartite graph; handle equal model symmetry."""
    allowed = set()
    for r in read("alvo.csv"):
        s, t, d = (int(r[k]) for k in ("sum", "total", "doubles"))
        if t > d:
            allowed.add((s, False))
        if d:
            allowed.add((s, joint))
    left, right = supports(a), supports(b)
    tested = accepted = designs = 0
    for x, nx in left.items():
        partners = {j for j in range(1, 21)
                    if all((i+j, joint and i == j) in allowed for i in x)}
        for y, ny in right.items():
            if a == b and x > y:
                continue
            tested += 1
            if not partners.issuperset(y):
                continue
            accepted += 1
            designs += comb(nx + 1, 2) if a == b and x == y else nx * ny
    return tested, accepted, designs


def main() -> None:
    """Compare each class with the full enumeration in production-blocks."""
    with (OUT / "production-blocks.csv").open(encoding="utf-8") as stream:
        expected = {(r["left"], r["right"], r["rule"]): int(r["feasible"])
                    for r in csv.DictReader(stream)
                    if r["space"] == "free" and r["strict"] == "1"}
    models = ["D3", "D4", "D6", "D8", "D10", "D12", "D20", "C4", "C6", "C8"]
    rows = []
    for rule in ("S", "SD"):
        totals = [0, 0, 0]
        for a, b in combinations_with_replacement(models, 2):
            result = count(a, b, rule == "SD")
            if expected.pop((a, b, rule)) != result[2]:
                raise AssertionError((a, b, rule))
            rows.append(dict(rule=rule, left=a, right=b, tested=result[0],
                             compatible=result[1], designs=result[2]))
            totals = [x + y for x, y in zip(totals, result)]
        print(rule, totals)
    if expected:
        raise AssertionError(expected)
    write("production-support.csv", rows)


if __name__ == "__main__":
    main()
