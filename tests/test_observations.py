"""Check recoverability and deletion of redundant observations."""

import unittest
from itertools import product

from gfna.observations import partition, reduce_columns, witness


class ObservationTests(unittest.TestCase):
    """Exercise both directions and counterexamples on a fixed domain."""

    def test_pairs(self) -> None:
        """Sum with an extreme or product recovers an unordered pair."""
        for m in (2, 4, 6, 10):
            v = list(product(range(1, m + 1), repeat=2))
            pairs = partition(tuple(sorted(t)) for t in v)
            self.assertEqual(pairs, partition((x + y, x * y) for x, y in v))
            self.assertEqual(
                pairs, partition((x + y, max(x, y)) for x, y in v)
            )
            self.assertEqual(
                pairs, partition((x + y, min(x, y)) for x, y in v)
            )

    def test_failure(self) -> None:
        """A failed reduction returns a pair of indices."""
        s = partition([6, 6, 7])
        d = partition([True, False, False])
        self.assertEqual(witness(s, d), (0, 1))
        self.assertEqual(witness(d, s), (1, 2))
        with self.assertRaises(ValueError):
            witness(s, (1,))

    def test_deletions(self) -> None:
        """Do not remove all mutually substitutable columns."""
        s = partition([1, 1, 2, 2])
        d = partition([True, False, True, False])
        r = partition(range(4))
        self.assertEqual(reduce_columns([s, d, r]), (0, 1))
        self.assertEqual(reduce_columns([r, s, d]), (0,))
        self.assertEqual(reduce_columns([s, s]), (0,))
        self.assertEqual(reduce_columns([(0, 0)]), ())
        self.assertEqual(reduce_columns([]), ())
        with self.assertRaises(ValueError):
            reduce_columns([s, (0,)])
