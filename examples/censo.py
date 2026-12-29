"""Censo de dados e verificação inversa por enumeração independente."""

from collections import Counter, defaultdict
from fractions import Fraction
from itertools import combinations_with_replacement as multisets
from math import comb

from gfna import Distribution
from gfna.synthesis import Pair, dice_pairs

type Histogram = tuple[int, ...]


def census(limit: int, *, recover: bool) -> None:
    """Group every pair by observations, without endpoint pruning."""
    sums: Counter[Histogram] = Counter()
    joint: Counter[Histogram] = Counter()
    inverse: dict[Histogram, set[Pair]] = defaultdict(set)
    both: dict[Histogram, set[Pair]] = defaultdict(set)
    dice = list(multisets(range(1, limit + 1), 6))
    for a, b in multisets(dice, 2):
        totals = [0] * (2 * limit - 1)
        doubles = [0] * limit
        for x in a:
            for y in b:
                totals[x + y - 2] += 1
                if x == y:
                    doubles[x - 1] += 1
        key = tuple(totals)
        full = key + tuple(doubles)
        sums[key] += 1
        joint[full] += 1
        if recover:
            inverse[key].add((a, b))
            both[full].add((a, b))
    print(limit, len(dice), sum(sums.values()))
    for hist in (sums, joint):
        print(
            len(hist),
            sum(n == 1 for n in hist.values()),
            max(hist.values()),
            sum(comb(n, 2) for n in hist.values()),
        )
    if not recover:
        return

    # Recover probabilities of non-doubles by subtraction at even sums.
    for table in (inverse, both):
        for key, expected in table.items():
            counts = key[: 2 * limit - 1]
            law = Distribution(
                {s: Fraction(n, 36) for s, n in enumerate(counts, 2)}
            )
            bonus = None
            if table is both:
                masses: dict[tuple[int, bool], Fraction] = {}
                for s, n in enumerate(counts, 2):
                    d = key[len(counts) + s // 2 - 1] if s % 2 == 0 else 0
                    masses[s, True] = Fraction(d, 36)
                    masses[s, False] = Fraction(n - d, 36)
                bonus = Distribution(masses)
            results = list(dice_pairs(law, max_label=limit, joint=bonus))
            if len(results) != len(expected) or set(results) != expected:
                raise AssertionError((key, results, expected))
        print("Alvos recuperados:", len(table))


if __name__ == "__main__":
    census(3, recover=True)
    census(6, recover=False)
