"""Exact SD recoding and product-level sensitivity. No external packages."""

from collections import Counter
from fractions import Fraction as F
from itertools import product

from examples.producao import OUT, RUNS, price, read, write


def lookup() -> None:
    """Find all exact maps of (sum, doubles) to (movement, same doubles)."""
    target = Counter()
    for row in read("alvo.csv"):
        s, n, d = (int(row[key]) for key in ("sum", "total", "doubles"))
        target[s, False] = n - d
        target[s, True] = d
    rolls = list(product(range(1, 7), repeat=2))
    counts = Counter((x+y, x == y) for x, y in rolls)
    keys = sorted(counts, key=lambda k: (-counts[k], k))
    mapping = {}
    best = (99, 37, 37)
    comparisons = [(a, b) for a in keys for b in keys
                   if a[1] == b[1] and a[0] < b[0]]
    fewest_changes = 37
    found = ties = 0
    winner = {}

    def visit(i: int) -> None:
        """Subtract entire source cells; backtracking never splits a sum."""
        nonlocal best, found, ties, winner, fewest_changes
        if i == len(keys):
            found += 1
            changed = sum(counts[k] for k in keys if mapping[k] != k[0])
            fewest_changes = min(fewest_changes, changed)
            score = (sum(mapping[a] > mapping[b] for a, b in comparisons),
                     changed,
                     sum(mapping[k] != k[0] for k in keys))
            if score < best:
                best, winner, ties = score, mapping.copy(), 0
            ties += score == best
            return
        key = keys[i]
        for s, flag in target:
            if key[1] != flag or target[s, flag] < counts[key]:
                continue
            target[s, flag] -= counts[key]
            mapping[key] = s
            visit(i+1)
            target[s, flag] += counts[key]

    visit(0)
    actual = Counter((winner[x+y, x == y], x == y) for x, y in rolls)
    if actual != target:
        raise AssertionError(actual)
    print(found, best, ties, fewest_changes, sorted(winner.items()))
    write("conversion.csv", [dict(total=s, double=int(d), rolls=counts[s, d],
                                  move=winner[s, d]) for s, d in sorted(keys)])
    rows = []
    for d, label in [(False, "Sem dupla"), (True, "Com dupla")]:
        entries = [str(winner.get((s, d), "--")) for s in range(2, 13)]
        rows.append(label + " & " + " & ".join(entries) + r"\\")
    (OUT / "conversion.tex").write_text("\n".join(rows)+"\n", encoding="utf-8")


def money(cents: int) -> str:
    """Exact decimal text in units of 0.0001 USD."""
    return f"{cents / 10000:.4f}"


def pct(n: int, d: int) -> str:
    """Round only presentation percentages."""
    return f"{float(F(100*n, d)):.4f}"


def bgm(pieces: int) -> int:
    """16 mm standard dice, archived BoardGamesMaker price, USD x 10000."""
    tiers = {1: 3500, 10: 2500, 50: 2000, 500: 1500, 1000: 1500}
    return tiers[max(t for t in tiers if t <= pieces)]


def economics() -> None:
    """Compare two custom dice, two stock dice and one die rolled twice."""
    rows, table = [], []
    for q in RUNS:
        direct = 2 * price("C6", q, True)
        local = 2 * price("D6", q, True)
        pair, one = 2 * bgm(2*q), bgm(q)
        for other in (20000, 50000, 100000, 200000):
            for name, base, alt in (("TGC", direct, local),
                                    ("BGM", direct, pair),
                                    ("reuse", pair, one)):
                for setup, extra in ((0, 0), (5000000, 1000)):
                    gross = q * (base-alt)
                    saved = gross - setup - q*extra
                    rows.append(dict(copies=q, other=money(other), case=name,
                                     fixed=money(setup), extra=money(extra),
                                     original=money(base), alternative=money(alt),
                                     share_before=pct(base, other+base),
                                     share_after=pct(alt*q, (other+alt+extra)*q+setup),
                                     reduction=pct(saved, (other+base)*q),
                                     net_batch=money(saved)))
        values = [money(v).replace(".", "{,}") for v in
                  (direct, local, pair, one, q*(direct-pair))]
        table.append(str(q)+" & "+" & ".join(values)+r"\\")
    write("economics.csv", rows)
    (OUT / "prices.tex").write_text("\n".join(table)+"\n", encoding="utf-8")
    # Cost of remaining components is varied, not estimated from a quote.
    q = 1000
    original, pair = 2*price("C6", q, True), 2*bgm(2*q)
    plot = ["other custom stock gross net reuse"]
    for other in range(10000, 200001, 2500):
        values = [money(other), pct(original, other+original),
                  pct(pair, other+pair), pct(original-pair, other+original),
                  pct(original-pair-6000, other+original),
                  pct(pair-bgm(q), other+pair)]
        plot.append(" ".join(values))
    (OUT / "economics.dat").write_text("\n".join(plot)+"\n", encoding="ascii")
    print(len(rows), "scenarios")


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    lookup()
    economics()
