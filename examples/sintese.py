"""Reproduza os exemplos de síntese do relatório técnico GFNA."""

from fractions import Fraction

from gfna import Die, Distribution, vector
from gfna.synthesis import dice_pairs, difference, uniform_counts


def main() -> None:
    """Derive dice from a movement law and independently check each pair."""
    weights = (2, 4, 4, 8, 8, 4, 4, 2)
    target = Distribution(
        {s: Fraction(n, 36) for s, n in enumerate(weights, 2)}
    )
    print("Cartas:", uniform_counts(target))
    for a, b in dice_pairs(target, max_label=6):
        roll = vector(Die(faces=a), Die(faces=b))
        actual = roll.sum().distribution()
        if difference(target, actual) is not None:
            raise ArithmeticError("invalid sum distribution")
        bonus = roll.map(lambda v: v[0] == v[1]).distribution()
        print(a, b, "P(dupla) =", bonus.pmf.get(True, Fraction()))
    ordinary = Die(6).repeat(2)
    joint = ordinary.map(lambda v: (sum(v), v[0] == v[1]))
    total = ordinary.sum().distribution()
    print("2D6:", list(dice_pairs(total, max_label=8)))
    print(
        "2D6 e duplas:",
        list(dice_pairs(total, max_label=8, joint=joint.distribution())),
    )


if __name__ == "__main__":
    main()
