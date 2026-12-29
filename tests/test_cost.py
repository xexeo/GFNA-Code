"""Validate cost, admissibility and efficient-frontier calculations."""

import unittest
from fractions import Fraction as F

from gfna.cost import Item, Result, best, evaluate, frontier


class CostTests(unittest.TestCase):
    """Use small instances admitting independent calculations."""

    def test_setup(self) -> None:
        """Count two copies but one tool for a repeated item."""
        a = Item("a", 2, 10, (1, 2))
        b = Item("b", 4, 20, (1,))
        rows = evaluate([a, b], 5, lambda x, y: x + y, {2: F(1)})
        self.assertEqual([r.cost for r in rows], [6, 12, 12])
        self.assertEqual(rows[0].error, F(3, 4))
        self.assertEqual(len(frontier(rows)), 2)
        self.assertEqual(best(rows, F(5)), [])
        self.assertEqual(best(rows, F(12))[0].error, 0)

    def test_catalogue(self) -> None:
        """Compare the overlap formula to half the absolute deviations."""
        a = Item("a", 1, 0, (1, 1, 3))
        b = Item("b", 2, 0, (1, 2))
        target = {2: F(1, 2), 3: F(1, 2)}
        rows = evaluate([a, b], 1, lambda x, y: x + y, target)
        self.assertEqual(rows[1].error, F(1, 3))
        self.assertEqual(best(rows, F(3)), [rows[1]])

    def test_support(self) -> None:
        """Do not normalize away forbidden events."""
        a = Item("a", 2, 10, (1, 2))
        rows = evaluate(
            [a], 1, lambda x, y: x + y, {2: F(1)}, support_only=True
        )
        self.assertFalse(rows)
        with self.assertRaises(ValueError):
            evaluate([a], 1, lambda x, y: x + y, {2: F(1, 2)})

    def test_frontier(self) -> None:
        """Compare the scan with the definition of strict dominance."""
        points = [
            Result(F(i), F(j, 4), str(k), "x")
            for i, j, k in [
                (2, 2, 1),
                (2, 2, 2),
                (3, 2, 3),
                (5, 0, 4),
                (4, 3, 5),
                (2, 4, 6),
            ]
        ]
        expected = sorted(
            p
            for p in points
            if not any(
                q.cost <= p.cost
                and q.error <= p.error
                and (q.cost < p.cost or q.error < p.error)
                for q in points
            )
        )
        self.assertEqual(frontier(points), expected)
        self.assertEqual(len(best(points, F(3))), 2)
