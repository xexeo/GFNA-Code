"""Mechanism-level illustrations, not implementations of full games."""

from fractions import Fraction

from gfna import Deck, DicePool, Die, Urn, parse, vector


def main() -> None:
    """Demonstrate representative mechanisms using the public API."""
    d6 = Die(6)
    pair = d6.repeat(2)
    # One realization supplies both movement and the doubles predicate.
    print(
        "Soma e dupla:",
        pair.map(lambda v: (sum(v), v[0] == v[1])).sample(seed=42),
    )
    # Backgammon-like separate readings, with the same value repeated on
    # doubles.
    print(
        "Leituras e multiplicidade:",
        pair.map(lambda v: v * 2 if v[0] == v[1] else v).sample(seed=42),
    )
    # Two ordered dice, independently generated and then compared.
    comparison = vector(d6.repeat(3).sort(), d6.repeat(2).sort()).map(
        lambda vs: tuple(
            a > b for a, b in zip(reversed(vs[0]), reversed(vs[1]))
        )
    )
    print("Comparações:", comparison.distribution().pmf)
    pool = DicePool(5, sides=6, seed=42)
    pool.roll()
    pool.freeze(pool.select(lambda r: r.value == 6))
    pool.reroll_active()
    print(
        "Dados preservados:",
        [(r.id, r.value, r.status) for r in pool.readings],
    )
    deck = Deck([1, 2, 3], seed=42)
    deck.shuffle()
    item = deck.draw()
    deck.discard(item)
    deck.return_item(item, position="bottom")
    assert len(deck.available) == 3
    urn = Urn([1, 2])
    print("Sem reposição:", urn.experiment(2).sum().distribution().pmf)
    print(
        "Explosão conjunta:",
        pair.accumulate_while(lambda v: v[0] == v[1], limit=4)
        .distribution()
        .mean(),
    )
    assert parse("MAX(V(2D20))").distribution()[20] == Fraction(39, 400)
    print("OK")


if __name__ == "__main__":
    main()
