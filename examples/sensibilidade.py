"""Exact sensitivity to labels, constant dice and observation choices."""

from collections import Counter, defaultdict
from itertools import combinations, combinations_with_replacement as pairs
from fractions import Fraction


def audit(m: int, minimum: int) -> None:
    """Condition on sum collisions and quantify the change in game outcomes."""
    dice = [d for d in pairs(range(1, m + 1), 6) if len(set(d)) >= minimum]
    groups = defaultdict(list)
    for a, b in pairs(dice, 2):
        sums = [0] * (2 * m + 1)
        doubles = [0] * (m + 1)
        for x in a:
            for y in b:
                sums[x + y] += 1
                if x == y:
                    doubles[x] += 1
        groups[tuple(sums)].append(tuple(doubles))
    tv = Counter()
    marginal = changed = ambiguous = 0
    for group in groups.values():
        if len(group) > 1:
            ambiguous += len(group)
            if len(set(group)) > 1:
                changed += len(group)
        for left, right in combinations(group, 2):
            # At each even sum the mass lost by one flag goes to the other.
            delta = sum(abs(x - y) for x, y in zip(left, right))
            tv[delta] += 1
            marginal += sum(left) == sum(right)
    print(m, minimum, sum(map(len, groups.values())), tv.total(), marginal,
          tv[0], ambiguous, changed, sum(v for k, v in tv.items() if k >= 4),
          Fraction(sum(k * v for k, v in tv.items()), 36 * tv.total())
          if tv else None, max(tv, default=0))


if __name__ == "__main__":
    print("m min N pairs marginal joint ambiguous changed tv>=4/36 mean max36")
    for size in range(3, 7):
        audit(size, 1)
    for support in range(2, 6):
        audit(6, support)
