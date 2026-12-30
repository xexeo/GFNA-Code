"""Reproduce the rounded cube, sticker and nested dice examples."""

from decimal import Decimal
from fractions import Fraction
from math import ceil, sqrt


def cost(count: int) -> Decimal:
    """Buy whole 270-label sheets and six usable labels per cube."""
    tiers = {1: "0.4990", 10: "0.3814", 100: "0.3051", 1000: "0.2087"}
    unit = Decimal(tiers[max(q for q in tiers if q <= count)])
    return unit + Decimal("4.82") * ceil(count / 45) / count


def rise(side: float, radius: float) -> float:
    """Quasi-static rise to 45 degrees around a cylindrical edge."""
    if not 0 <= radius < side / 2:
        raise ValueError("Radius must leave a flat face.")
    return (sqrt(2) - 1) * (side / 2 - radius)


def joint(i: int, j: int, coupling: Fraction) -> Fraction:
    """Mix independent D6 rolls with an exact copy of the outer face."""
    return (1 - coupling) / 36 + coupling * (i == j) / 6


def main() -> None:
    """Check the illustrative examples without simulating physical rolls."""
    for count in (1, 10, 45, 46, 90, 100):
        print(f"stickers,{count},{cost(count):.4f}")
    for radius in (0, 1, 2):
        print(f"rise_mm,{radius},{rise(16, radius):.4f}")
    faces = range(1, 7)
    for alpha in (Fraction(0), Fraction(1, 5), Fraction(1)):
        for i in faces:
            assert sum(joint(i, j, alpha) for j in faces) == Fraction(1, 6)
            assert sum(joint(j, i, alpha) for j in faces) == Fraction(1, 6)
        doubles = sum(joint(i, i, alpha) for i in faces)
        assert doubles == (1 + 5 * alpha) / 6
        print(f"doubles,{alpha},{doubles}")


if __name__ == "__main__":
    main()
