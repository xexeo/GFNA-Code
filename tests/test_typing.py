"""Check public typing contracts alongside their runtime behavior."""

import random
import unittest
from fractions import Fraction
from typing import assert_type

from gfna import (
    Attempt,
    Constant,
    Deck,
    Die,
    Distribution,
    Expr,
    Item,
    RandomSource,
    ReadingStatus,
    vector,
)


class TypingTests(unittest.TestCase):
    """Exercise generic, overloaded, and structural interfaces."""

    def test_expression_shapes(self) -> None:
        """Retain scalar, vector, and transformed result types."""
        die = Die(6)
        rolls = assert_type(die.repeat(2), Expr[tuple[int, ...]])
        total = assert_type(rolls.sum(), Expr[int])
        mass = assert_type(total.distribution(), Distribution[int])
        assert_type(mass[7], Fraction)

        # Infer the element type from both child expressions.
        pair = assert_type(vector(die, die), Expr[tuple[int, ...]])
        label = assert_type(pair.map(str), Expr[str])
        self.assertIsInstance(label.sample(seed=42), str)

    def test_bind_and_attempt(self) -> None:
        """Infer dependent results and typed bounded-attempt records."""
        experiment = assert_type(Die(2).bind(lambda n: Die(n)), Expr[int])
        self.assertEqual(experiment.distribution()[1], Fraction(3, 4))

        # An explicit annotation also works for fixed-length literals.
        constant: Constant[tuple[int, ...]] = Constant((1, 2))
        assert_type(constant.sum().sample(), int)
        attempts = assert_type(
            Die(2).repeat_until(lambda x: x == 2, limit=2),
            Expr[Attempt[int]],
        )
        self.assertIsInstance(attempts.sample(seed=1), Attempt)

    def test_draw_overloads(self) -> None:
        """Distinguish single-item draws from count-based tuples."""
        deck = Deck([1, 2, 3])
        item = assert_type(deck.draw(), Item)
        items = assert_type(deck.draw(1), tuple[Item, ...])
        self.assertEqual((item.value, items[0].value), (1, 2))

    def test_structural_rng(self) -> None:
        """Accept the standard generator through the RNG protocol."""
        rng: RandomSource = random.Random(42)
        self.assertEqual(Die(6).sample(rng=rng), Die(6).sample(seed=42))

    def test_status_alias(self) -> None:
        """Represent a lifecycle status with a closed literal union."""
        status: ReadingStatus = "frozen"
        self.assertEqual(status, "frozen")


if __name__ == "__main__":
    unittest.main()
