"""Regression tests for exact, operational, and textual semantics."""

import unittest
from collections import Counter
from collections.abc import Hashable
from fractions import Fraction as F
from itertools import product

from gfna import (
    Attempt,
    Binary,
    Constant,
    Deck,
    DicePool,
    Die,
    ExactLimitError,
    Expr,
    NotationError,
    Spinner,
    Urn,
    concat10,
    parse,
    vector,
)


class ExactTests(unittest.TestCase):
    """Exercise mathematical properties of finite distributions."""

    def test_triangular(self) -> None:
        """Verify the exact triangular distribution and its moments."""
        d = Die(6).repeat(2).sum().distribution()
        self.assertEqual(d.mean(), 7)
        self.assertEqual(d.variance(), F(35, 6))
        self.assertEqual(d[7], F(1, 6))
        self.assertEqual(d.probability(lambda x: x >= 10), F(1, 6))
        self.assertEqual(d.cdf(12), 1)
        self.assertEqual(d[1], 0)

    def test_sicherman(self) -> None:
        """Test Sicherman sum equivalence.

        Verify equal sum laws despite different face multiplicities.
        """
        d = Die(6)
        a = Die(faces=[1, 2, 2, 3, 3, 4])
        b = Die(faces=[1, 3, 4, 5, 6, 8])
        self.assertEqual((d + d).distribution(), (a + b).distribution())
        self.assertEqual(
            d.repeat(2).map(lambda v: v[0] == v[1]).distribution()[True],
            F(1, 6),
        )
        self.assertEqual(
            vector(a, b).map(lambda v: v[0] == v[1]).distribution()[True],
            F(1, 9),
        )

    def test_advantage(self) -> None:
        """Check maximum and minimum order-statistic probabilities."""
        d20 = Die(20)
        d = d20.repeat(2).max().distribution()
        self.assertEqual(d[20], F(39, 400))
        self.assertEqual(d.cdf(10), F(1, 4))
        self.assertEqual(d20.repeat(2).min().distribution()[1], F(39, 400))

    def test_custom(self) -> None:
        """Test custom weighted sources.

        Check repeated faces, weights, and immutable face replacement.
        """
        d = Die(faces=[1, 1, 2, 2, 2, 6])
        self.assertEqual(
            d.distribution().pmf, {1: F(1, 3), 2: F(1, 2), 6: F(1, 6)}
        )
        self.assertEqual(d.replace_face(0, 9).distribution()[9], F(1, 6))
        self.assertEqual(d.distribution()[9], 0)
        self.assertEqual(
            Die(faces=[-1, -1, 0, 0, 1, 1]).distribution().mean(), 0
        )
        self.assertEqual(
            Spinner([1, 2, 3], weights=[1, 2, 3]).distribution()[3], F(1, 2)
        )
        self.assertEqual(Binary(F(1, 4)).distribution()[1], F(1, 4))

    def test_keep_highest_exhaustive(self) -> None:
        """Compare selection against exhaustive ordered enumeration."""
        counts = Counter(
            sum(sorted(v)[-3:]) for v in product(range(1, 7), repeat=4)
        )
        d = Die(6).repeat(4).keep_highest(3).sum().distribution()
        self.assertEqual(d.pmf, {k: F(v, 6**4) for k, v in counts.items()})
        self.assertEqual(
            Die(faces=[3]).repeat(4).keep_lowest(2).sum().distribution()[6], 1
        )

    def test_independent_vs_bound(self) -> None:
        """Distinguish independent occurrences from shared readings."""
        d = Die(6)
        self.assertEqual((d - d).distribution()[0], F(1, 6))
        self.assertEqual(d.map(lambda v: v - v).distribution()[0], 1)
        # Second die depends on first reading.
        dist = Die(2).bind(lambda n: Die(n)).distribution()
        self.assertEqual(dist.pmf, {1: F(3, 4), 2: F(1, 4)})

    def test_reroll(self) -> None:
        """Check bounded conditional replacement probabilities."""
        d = Die(6).reroll_if(lambda x: x == 1).distribution()
        self.assertEqual(d[1], F(1, 36))
        self.assertEqual(d[6], F(7, 36))
        self.assertEqual(
            Die(2).reroll_if(lambda x: x == 1, times=2).distribution()[1],
            F(1, 8),
        )

    def test_repeat_until_failure(self) -> None:
        """Preserve both successful and exhausted attempts."""
        d = Die(2).repeat_until(lambda x: x == 2, limit=3).distribution()
        self.assertEqual(d[Attempt(1, False, 3)], F(1, 8))
        self.assertEqual(d[Attempt(2, True, 1)], F(1, 2))
        self.assertEqual(d[Attempt(2, True, 3)], F(1, 8))
        self.assertEqual(sum(d.pmf.values()), 1)

    def test_explosion(self) -> None:
        """Verify bounded explosive sums and their expectation."""
        d = Die(6).explode(lambda x: x == 6, limit=4).distribution()
        self.assertEqual(
            d.mean(), F(7, 2) * sum(F(1, 6) ** j for j in range(5))
        )
        self.assertEqual(d[30], F(1, 6) ** 5)
        self.assertEqual(
            Die(6).explode(lambda x: True, limit=0).distribution(),
            Die(6).distribution(),
        )

    def test_group_explosion(self) -> None:
        """Check accumulation of correlated pairs and termination."""
        pair = Die(6).repeat(2)
        expr = pair.accumulate_while(lambda v: v[0] == v[1], limit=2)
        dist = expr.distribution()
        self.assertEqual(dist.mean(), 7 * sum(F(1, 6) ** j for j in range(3)))
        self.assertEqual(dist[36], F(1, 36) ** 3)
        self.assertEqual(sum(dist.pmf.values()), 1)

    def test_exact_budget(self) -> None:
        """Test exact evaluation limits.

        Reject partial exact results and verify efficient convolution.
        """
        with self.assertRaises(ExactLimitError):
            Die(6).repeat(20).distribution(max_work=100)
        self.assertEqual(Die(6).repeat(100).sum().distribution().mean(), 350)

    def test_sample_reproducible(self) -> None:
        """Test reproducible sampling.

        Check reproducibility and a deterministic simulation bound.
        """
        expr = Die(6).repeat(2).sum()
        self.assertEqual(expr.sample(seed=42), expr.sample(seed=42))
        self.assertEqual(
            expr.simulate(1000, seed=10), expr.simulate(1000, seed=10)
        )
        self.assertLess(
            abs(float(expr.simulate(10000, seed=10).mean()) - 7), 0.1
        )

    def test_empty_repeats(self) -> None:
        """Check the empty tuple and additive identity distributions."""
        self.assertEqual(Die(6).repeat(0).distribution().pmf, {(): F(1)})
        self.assertEqual(Die(6).repeat(0).sum().distribution()[0], 1)

    def test_invalid_generators(self) -> None:
        """Reject invalid generator definitions and weights."""
        for f in (
            lambda: Die(0),
            lambda: Die(faces=[]),
            lambda: Die(faces=[1, 2], weights=[1]),
            lambda: Binary(2),
            lambda: Spinner([1], weights=[0]),
        ):
            with self.assertRaises(ValueError):
                f()

    def test_vector_operations(self) -> None:
        """Check vector reduction, ordering, and numeric transforms."""
        d: Constant[tuple[int, ...]] = Constant((4, 2, 5, 3))
        self.assertEqual(d.sort().kth(2).sample(), 3)
        self.assertEqual(d.product().sample(), 120)
        self.assertEqual(d.map_each(lambda x: x - 1).sample(), (3, 1, 4, 2))
        self.assertEqual(d.count(lambda x: x >= 4).sample(), 2)
        self.assertEqual(Constant(-5).clamp(0, 10).sample(), 0)
        self.assertEqual(concat10(0, 2, 3).sample(), 23)


class StateTests(unittest.TestCase):
    """Exercise state transitions and component identity."""

    def test_freeze_no_reroll(self) -> None:
        """Keep frozen observations unchanged during active rerolls."""
        p = DicePool(5, sides=6, seed=42)
        p.roll()
        original = p.readings[0].value
        p.freeze([0])
        p.reroll_active()
        self.assertEqual(p.readings[0].value, original)
        self.assertEqual(p.readings[0].status, "frozen")
        self.assertEqual(len(p.values()), 5)
        with self.assertRaises(ValueError):
            p.roll([0, 1])
        p.unfreeze([0])
        p.roll([0])
        self.assertEqual(p.readings[0].status, "active")

    def test_drop_and_reservation(self) -> None:
        """Keep reservations across restarts and exclude drops."""
        p = DicePool(3, seed=4)
        p.roll()
        p.reserve([0], until=2, keep="item")
        p.drop([1])
        self.assertEqual(len(p.values()), 1)
        p.restart()
        self.assertEqual(p.readings[0].status, "reserved")
        p.release([0])
        p.roll()
        self.assertEqual(len(p.values()), 3)

    def test_pool_invalid_action_atomic(self) -> None:
        """Ensure invalid batches do not partially mutate the pool."""
        p = DicePool(2, seed=42)
        p.roll()
        old = p.readings
        with self.assertRaises(ValueError):
            p.freeze([0, 9])
        self.assertEqual(old, p.readings)
        p.stop()
        with self.assertRaises(RuntimeError):
            p.roll()
        p.continue_()
        p.roll()

    def test_pool_face_change(self) -> None:
        """Ensure a face change affects future observations only."""
        p = DicePool(dice=[Die(faces=[1])], seed=0)
        p.roll()
        p.replace_face(0, 0, 9)
        self.assertEqual(p.values(), (1,))
        p.reroll_active()
        self.assertEqual(p.values(), (9,))

    def test_pool_choose(self) -> None:
        """Accept eligible IDs and reject invalid policy choices."""
        p = DicePool(3, seed=4)
        p.roll()
        selected = p.choose(
            1,
            policy=lambda rs, k: [
                max(
                    rs, key=lambda r: r.value if r.value is not None else -1
                ).id
            ],
        )
        self.assertEqual(len(selected), 1)
        with self.assertRaises(ValueError):
            p.choose(1, policy=lambda rs, k: [99])

    def test_pool_reroll_condition(self) -> None:
        """Preserve frozen dice during repeated conditional rolls."""
        p = DicePool(dice=[Die(faces=[1]), Die(faces=[6])])
        p.roll()
        p.freeze([1])
        p.reroll_if(lambda x: x == 1, times=3)
        self.assertEqual(p.values(), (1, 6))

    def test_deck_order_and_return(self) -> None:
        """Check order, lifecycle transitions, and duplicate returns."""
        d = Deck([1, 2, 3], seed=42)
        a = d.draw()
        b = d.draw()
        self.assertEqual((a.value, b.value), (1, 2))
        d.reserve(a, keep="item")
        d.discard(b)
        self.assertEqual(len(d.available), 1)
        d.release(a)
        d.return_item(a, position="bottom")
        self.assertEqual([x.value for x in d.available], [3, 1])
        d.return_item(b, position="bottom")
        self.assertEqual(len(d.available), 3)
        with self.assertRaises(ValueError):
            d.return_item(b, position="bottom")
        self.assertEqual(len(d.available), 3)

    def test_deck_unshuffled_known_state(self) -> None:
        """Separate known order from randomized snapshot analysis."""
        d = Deck([1, 2, 3])
        self.assertEqual(
            d.experiment(2, randomize=False).distribution()[(1, 2)], 1
        )
        self.assertEqual(d.experiment(2).distribution()[(1, 2)], F(1, 6))
        self.assertEqual(len(d.available), 3)

    def test_urn_without_and_with_replacement(self) -> None:
        """Check replacement laws and available inventory."""
        u = Urn([1, 2], seed=5)
        self.assertEqual(u.experiment(2).sum().distribution().pmf, {3: F(1)})
        self.assertEqual(
            u.experiment(2, replace=True).sum().distribution().pmf,
            {2: F(1, 4), 3: F(1, 2), 4: F(1, 4)},
        )
        self.assertEqual(len(u.draw(5, replace=True)), 5)
        self.assertEqual(len(u.available), 2)
        self.assertEqual({item.value for item in u.draw(2)}, {1, 2})
        self.assertEqual(len(u.available), 0)

    def test_urn_cannot_request_deterministic_order(self) -> None:
        """Reject deterministic ordering for an urn."""
        u = Urn([1, 2])
        with self.assertRaises(ValueError):
            u.experiment(1, randomize=False)

    def test_urn_duplicates(self) -> None:
        """Count distinct identities with identical numeric readings."""
        u = Urn([1, 1, 2])
        d = u.experiment(2).distribution()
        self.assertEqual(d[(1, 1)], F(1, 3))
        self.assertEqual(d[(1, 2)], F(1, 3))
        self.assertEqual(d[(2, 1)], F(1, 3))

    def test_invalid_population_actions(self) -> None:
        """Reject foreign items and invalid inventory transitions."""
        d = Deck([1, 2])
        d2 = Deck([1, 2])
        with self.assertRaises(ValueError):
            d.draw(3)
        self.assertEqual(len(d.available), 2)
        with self.assertRaises(ValueError):
            d.return_item(d2.draw(), position="top")
        a = d.draw()
        d.remove(a)
        with self.assertRaises(ValueError):
            d.return_item(a, position="top")
        d.return_item(a, position="top", from_removed=True)
        self.assertEqual(len(d.available), 2)


class NotationTests(unittest.TestCase):
    """Exercise the safe textual grammar."""

    def check[T: Hashable](self, s: str, e: Expr[T]) -> None:
        """Compare textual and composed expressions.

        Compare a textual expression with its equivalent composed API.
        """
        self.assertEqual(parse(s).distribution(), e.distribution())

    def test_basic(self) -> None:
        """Test the basic parser grammar.

        Compare generator syntax and operations to direct API calls.
        """
        self.check("2D6+3", Die(6).repeat(2).sum() + 3)
        self.check("MAX(V(2D20))", Die(20).repeat(2).max())
        self.check("SUM(KH(3,V(4D6)))", Die(6).repeat(4).keep_highest(3).sum())
        self.check("1D[1,1,2,2,2,6]", Die(faces=[1, 1, 2, 2, 2, 6]))
        self.check("1R[1:1,2:2,3:3]", Spinner([1, 2, 3], weights=[1, 2, 3]))
        self.check(
            "COUNT(x>=5,V(6D6))", Die(6).repeat(6).count(lambda x: x >= 5)
        )

    def test_precedence_and_vectors(self) -> None:
        """Verify precedence, grouping, and vector shape."""
        self.assertEqual(parse("2+3*4").sample(), 14)
        self.assertEqual(parse("(2+3)*4").sample(), 20)
        self.assertEqual(parse("CONCAT10(0,2,3)").sample(), 23)
        self.assertEqual(parse("V(2D[6])").sample(), (6, 6))
        self.assertEqual(parse("CLAMP(-4,0,10)").sample(), 0)
        self.assertEqual(parse("KTH(2,SORT(V(3D[4])))").sample(), 4)

    def test_invalid(self) -> None:
        """Reject malformed and unsupported textual operations."""
        for s in (
            "__import__('os')",
            "V(2D6+3)",
            "2D6 rubbish",
            "D[1:1,2]",
            "2D6+",
        ):
            with (
                self.subTest(s=s),
                self.assertRaises((NotationError, ValueError)),
            ):
                parse(s)


if __name__ == "__main__":
    unittest.main()
