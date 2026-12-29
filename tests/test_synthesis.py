"""Check finite synthesis, admissible sizes and counterexamples."""

import unittest
from fractions import Fraction

from gfna import Die, Distribution
from gfna.synthesis import dice_pairs, difference, uniform_counts


class SynthesisTests(unittest.TestCase):
    """Exercise the two physical families and their limits."""

    def test_uniform(self) -> None:
        """Require integer multiplicities and exact normalization."""
        law = Distribution({1: Fraction(1, 3), 2: Fraction(2, 3)})
        self.assertEqual(uniform_counts(law), {1: 1, 2: 2})
        self.assertEqual(uniform_counts(law, 6), {1: 2, 2: 4})
        for size in (0, 2, -3):
            with self.assertRaises(ValueError):
                uniform_counts(law, size)

    def test_difference(self) -> None:
        """Detect an observation absent from one distribution."""
        a = Distribution({1: 1})
        b = Distribution({2: 1})
        self.assertIsNone(difference(a, a))
        self.assertEqual(difference(a, b), (1, 1, 0))

    def test_movement(self) -> None:
        """Check the exact designs and the extra bonus constraint."""
        weights = (2, 4, 4, 8, 8, 4, 4, 2)
        law = Distribution(
            {s: Fraction(n, 36) for s, n in enumerate(weights, 2)}
        )
        self.assertEqual(sum(uniform_counts(law).values()), 18)
        pairs = list(dice_pairs(law, max_label=6))
        self.assertEqual(len(pairs), 2)
        bonuses = [sum(x == y for x in a for y in b) for a, b in pairs]
        self.assertEqual(sorted(bonuses), [6, 8])

    def test_standard(self) -> None:
        """Distinguish Sicherman dice by a joint observation."""
        roll = Die(6).repeat(2)
        law = roll.sum().distribution()
        joint = roll.map(lambda x: (sum(x), x[0] == x[1])).distribution()
        self.assertEqual(len(list(dice_pairs(law, max_label=8))), 2)
        faces = tuple(range(1, 7))
        self.assertEqual(
            list(dice_pairs(law, max_label=8, joint=joint)),
            [(faces, faces)],
        )

    def test_impossible(self) -> None:
        """Reject impossible denominators and out-of-range targets."""
        self.assertFalse(list(dice_pairs(Die(7).distribution(), max_label=6)))
        self.assertFalse(list(dice_pairs(Distribution({13: 1}), max_label=6)))
        with self.assertRaises(ValueError):
            list(dice_pairs(Distribution({2: 1}), max_label=0))
