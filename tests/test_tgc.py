"""Test quantity discounts and distinct units for the TGC example."""

import unittest
from fractions import Fraction

from examples.tgc import price_pair, read_prices, stock_price
from gfna.cost import Result


class PriceTests(unittest.TestCase):
    """Check catalogue prices without relying on binary floating point."""

    def test_tiers(self) -> None:
        """Buy two equal parts per game across a volume threshold."""
        stock = read_prices("tgc-stock.csv")
        self.assertEqual(stock_price(stock, "D6", 999), Fraction("0.3776"))
        self.assertEqual(stock_price(stock, "D6", 1000), Fraction("0.2631"))
        row = Result(Fraction(), Fraction(), "D6", "D6")
        cost = price_pair(row, 500, stock, {}).cost
        self.assertEqual(cost, Fraction("0.5262"))

    def test_printed(self) -> None:
        """Apply game counts to printing, not physical die counts."""
        printed = read_prices("tgc-printed.csv")
        row = Result(Fraction(), Fraction(), "B1", "B2")
        self.assertEqual(price_pair(row, 100, {}, printed).cost, 4)
        self.assertEqual(
            price_pair(row, 500, {}, printed).cost, Fraction("2.84")
        )
