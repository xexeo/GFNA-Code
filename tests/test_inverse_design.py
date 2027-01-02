"""Independent checks of inverse synthesis and repeated combat."""

import unittest
from collections import defaultdict
from fractions import Fraction as F
from itertools import combinations

from examples.inverse_design import (
    Counts,
    catalog,
    conquest,
    cost,
    discrepancy,
    fit,
    masses,
    prices,
    targets,
)


def dynamic(t: Counts, v: Counts) -> F:
    """Minimize the worst boundary error by prefix dynamic programming."""
    previous = [0] * len(v)
    impossible = sum(v) * sum(t) + 1
    for j in range(1, len(t)):
        current = [impossible] * len(v)
        best = impossible
        acc = 0
        for i in range(1, len(v)):
            best = min(best, previous[i - 1])
            acc += v[i - 1]
            current[i] = max(best, abs(acc * sum(t) - sum(t[:j]) * sum(v)))
        previous = current
    return F(min(previous), sum(t) * sum(v))


class TestDesign(unittest.TestCase):
    """Verify all distinct fits, extreme witnesses and battle values."""

    def test_dynamic(self) -> None:
        """Check even repeated products and contexts against another solver."""
        count = 0
        for profile in targets().values():
            for t in profile.values():
                for dev in catalog():
                    v = dev.bins
                    if len(v) >= len(t):
                        self.assertEqual(fit(t, v).error, dynamic(t, v))
                        count += 1
        self.assertEqual(count, 3587)

    def test_extreme(self) -> None:
        """Enumerate cut vectors directly on small nonuniform examples."""
        for v in ((1,) * 8, (1, 2, 3, 4, 3, 2, 1), (1, 4, 2, 5, 1)):
            for t in ((1, 1), (1, 5, 2), (9, 2, 1, 3), (1, 1, 2, 5, 9)):
                feasible = list(combinations(range(1, len(v)), len(t) - 1))
                errors = {c: discrepancy(t, masses(v, c)) for c in feasible}
                opt = [
                    c for c in feasible if errors[c] == min(errors.values())
                ]
                sol = fit(t, v)
                self.assertEqual((sol.early, sol.late), (min(opt), max(opt)))
        with self.assertRaises(ValueError):
            fit((1, 2, 3), (1, 1))

    def test_combat(self) -> None:
        """Propagate probabilities forward instead of valuing successors."""
        profile = targets()["Risk"]
        self.assertEqual(profile["3v2"], (2275, 2611, 2890))
        ref = conquest(profile, 20)
        for start in ((1, 1), (3, 5), (10, 10), (18, 20), (20, 20)):
            mass = {start: F(1)}
            won = F(0)
            while mass:
                nxt: defaultdict[tuple[int, int], F] = defaultdict(F)
                for (a, d), p in mass.items():
                    hist = profile[f"{min(a, 3)}v{min(d, 2)}"]
                    for i, n in enumerate(hist):
                        weight = p * F(n, sum(hist))
                        if i == d:
                            won += weight
                        elif a > len(hist) - 1 - i:
                            nxt[a - len(hist) + 1 + i, d - i] += weight
                mass = dict(nxt)
            self.assertEqual(won, ref[start])

    def test_prices(self) -> None:
        """Check both the quantity discount and whole-sheet pricing."""
        devices = {d.name: d for d in catalog()}
        self.assertEqual(len(devices), 181)
        self.assertEqual(cost(devices["I8x8"], prices(500)), 5858)
        self.assertEqual(cost(devices["PokerDeck17"], prices(100)), 16900)
