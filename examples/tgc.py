"""Apply dated Game Crafter example prices to the race in the report."""

import csv
from fractions import Fraction
from pathlib import Path

from examples.custos import read_target
from gfna.cost import Item, Result, catalogue, evaluate, frontier

ROOT = Path(__file__).parent
RUNS = (1, 10, 100, 500, 1000)
type Prices = dict[str, dict[int, Fraction]]


def read_prices(filename: str) -> Prices:
    """Keep exact USD prices including the fourth decimal place."""
    with (ROOT / filename).open(encoding="utf-8", newline="") as stream:
        return {
            row["id"]: {
                int(k[4:]): Fraction(v)
                for k, v in row.items()
                if k.startswith("usd_")
            }
            for row in csv.DictReader(stream)
        }


def stock_price(prices: Prices, name: str, quantity: int) -> Fraction:
    """Apply the largest applicable physical-part quantity break."""
    row = prices[name]
    return row[max(n for n in row if n <= quantity)]


def price_pair(
    row: Result, copies: int, stock: Prices, printed: Prices
) -> Result:
    """Combine independent part and printed-product price assumptions."""
    quantity = copies * (2 if row.left == row.right else 1)
    cost = Fraction()
    for name in (row.left, row.right):
        if name in stock:
            cost += stock_price(stock, name, quantity)
        else:
            cost += printed["CustomColorD6"][copies]
    return Result(cost, row.error, row.left, row.right)


def main() -> None:
    """Compute the two frontiers for seven stock and four custom dice."""
    stock = read_prices("tgc-stock.csv")
    printed = read_prices("tgc-printed.csv")
    items = [
        Item(f"D{n}", 0, 0, tuple(range(1, n + 1)))
        for n in (3, 4, 6, 8, 10, 12, 20)
    ]
    custom = {"A1", "A2", "B1", "B2"}
    items.extend(
        Item(i.name, 0, 0, i.faces)
        for i in catalogue(ROOT / "custos.csv")
        if i.name in custom
    )
    joint = read_target(ROOT / "alvo.csv")
    sums = {s: joint[s, False] + joint[s, True] for s, d in joint if d}
    simple = evaluate(items, 1, lambda x, y: x + y, sums)
    full = evaluate(items, 1, lambda x, y: (x + y, x == y), joint)
    lines = ["games rule left right usd tv"]
    for n in RUNS:
        for rule, rows in (("S", simple), ("SD", full)):
            offers = [price_pair(r, n, stock, printed) for r in rows]
            for r in frontier(offers):
                lines.append(
                    f"{n} {rule} {r.left} {r.right} "
                    f"{float(r.cost):.4f} {r.error}"
                )
    content = "\n".join(lines) + "\n"
    print(content)
    Path("tgc.dat").write_text(content, encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
