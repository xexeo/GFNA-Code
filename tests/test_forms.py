"""Tests for origins, general repetition and explicit destinations."""

import unittest
import warnings
from collections import Counter
from collections.abc import Callable
from fractions import Fraction as F
from itertools import product
from typing import Literal, assert_type, cast

from gfna import (
    Binary,
    Deck,
    DicePool,
    Die,
    Effect,
    Expr,
    Item,
    NotationError,
    Note,
    Piece,
    Position,
    ReadingRule,
    Spinner,
    Urn,
    parse,
)

EFFECTS: dict[Effect, Callable[[list[int]], int]] = {
    "replace": lambda xs: xs[-1],
    "add": sum,
    "keep_highest": max,
    "keep_lowest": min,
}


def again(expr: Expr[int], cut: int, limit: int, effect: Effect) -> Expr[int]:
    """Repeat a scalar while it is at most cut, with any effect."""
    return expr.roll_again(lambda x: x <= cut, limit=limit, effect=effect)


def enumerate_law(
    die: Die, cut: int, limit: int, effect: Effect
) -> dict[int, F]:
    """Follow every sequence of throws, without the library's node.

    All limit + 1 throws are made, and those after the stop ignored.
    """
    law: Counter[int] = Counter()
    for throws in product(die.faces, repeat=limit + 1):
        seen: list[int] = []
        for x in throws:
            seen.append(x)
            if x > cut:
                break
        law[EFFECTS[effect](seen)] += 1
    total = len(die.faces) ** (limit + 1)
    return {x: F(n, total) for x, n in law.items()}


class PieceTests(unittest.TestCase):
    """Separate the piece, the throw and the reading rule."""

    number = ReadingRule([1, 2, 3, 4])
    marks = ReadingRule([1, 1, 0, 0])

    def test_two_readings_of_one_throw(self) -> None:
        """Read twice without throwing twice."""
        tetra = Piece(faces=4, conditions="cup, felt")
        for seed in range(20):
            rest = tetra.throw(seed=seed)
            a, b = rest.read(self.number), rest.read(self.marks)
            self.assertEqual(a.value, rest.face + 1)
            self.assertEqual(b.value, int(rest.face < 2))
            self.assertEqual(a.origin, b.origin)
            self.assertFalse(a.same_reading(b))
            self.assertTrue(a.same_reading(rest.read(self.number)))

    def test_equal_values_need_not_be_one_reading(self) -> None:
        """Tell throws and pieces apart, even with a shared seed."""
        tetra, twin = Piece(4), Piece(4)
        a = tetra.throw(seed=1).read(self.number)
        b = tetra.throw(seed=1).read(self.number)
        c = twin.throw(seed=1).read(self.number)
        self.assertEqual({a.value}, {b.value, c.value})
        self.assertFalse(a.same_reading(b))
        self.assertEqual(a.origin.piece, b.origin.piece)
        self.assertNotEqual(a.origin.piece, c.origin.piece)

    def test_joint_law(self) -> None:
        """Contrast a shared origin with two independent throws."""
        tetra = Piece(4)
        shared = tetra.joint(self.number, self.marks)
        self.assertEqual(
            shared.map(lambda v: v[0] - v[1]).distribution().pmf,
            {0: F(1, 4), 1: F(1, 4), 3: F(1, 4), 4: F(1, 4)},
        )
        apart = tetra.with_rule(self.number) - tetra.with_rule(self.marks)
        self.assertEqual(
            apart.distribution().pmf,
            {0: F(1, 8), 1: F(1, 4), 2: F(1, 4), 3: F(1, 4), 4: F(1, 8)},
        )
        same = tetra.joint(self.number, self.number)
        self.assertEqual(
            same.map(lambda v: v[0] - v[1]).distribution().pmf, {0: F(1)}
        )

    def test_piece_and_die_agree(self) -> None:
        """Give a piece with a fixed rule the law of the short form."""
        piece = Piece(6, weights=[1, 1, 1, 1, 1, 5], conditions="glass")
        die = piece.with_rule(ReadingRule([1, 1, 2, 2, 2, 6]))
        self.assertEqual(
            die,
            Die(
                faces=[1, 1, 2, 2, 2, 6],
                weights=[1, 1, 1, 1, 1, 5],
                conditions="glass",
            ),
        )

    def test_invalid(self) -> None:
        """Reject rules and weights for another number of faces."""
        tetra = Piece(4)
        cube = ReadingRule(range(1, 7))
        for f in (
            lambda: tetra.throw(seed=0).read(cube),
            lambda: tetra.with_rule(cube),
            lambda: tetra.joint(self.number, cube),
            lambda: ReadingRule([]),
            lambda: Piece(0),
            lambda: Piece(4, weights=[1, 1]),
        ):
            with self.assertRaises(ValueError):
                f()


class ConditionTests(unittest.TestCase):
    """Record the launch conditions without using them in the maths."""

    def test_conditions(self) -> None:
        """Keep one law, but two different sources."""
        felt = Die(6, conditions="felt")
        self.assertEqual(felt.distribution(), Die(6).distribution())
        self.assertNotEqual(felt, Die(6, conditions="glass"))
        self.assertEqual(felt.replace_face(0, 6).conditions, "felt")
        self.assertIsNone(Die(6).conditions)
        self.assertEqual(Binary(conditions="caught").conditions, "caught")
        self.assertEqual(Spinner([1, 2], conditions="flat").conditions, "flat")


class RepetitionTests(unittest.TestCase):
    """Check the general repetition against direct enumeration."""

    def test_published_table(self) -> None:
        """Reproduce the four effects on a D6 thrown again up to 3."""
        expected: dict[Effect, tuple[F, F]] = {
            "replace": (F(17, 4), F(3, 4)),
            "add": (F(21, 4), F(11, 12)),
            "keep_highest": (F(157, 36), F(3, 4)),
            "keep_lowest": (F(61, 18), F(1, 2)),
        }
        for effect, (mean, four) in expected.items():
            with self.subTest(effect=effect):
                law = again(Die(6), 3, 1, effect).distribution()
                self.assertEqual(law.mean(), mean)
                self.assertEqual(law.probability(lambda x: x >= 4), four)

    def test_enumeration(self) -> None:
        """Match every sequence, with repeated and negative faces."""
        for die in (Die(4), Die(faces=[-2, 0, 0, 1, 3])):
            for cut, limit, effect in product(
                (-3, 0, 1, 9), range(4), EFFECTS
            ):
                with self.subTest(die=die, cut=cut, limit=limit, e=effect):
                    self.assertEqual(
                        again(die, cut, limit, effect).distribution().pmf,
                        enumerate_law(die, cut, limit, effect),
                    )

    def test_sampling_follows_the_exact_law(self) -> None:
        """Compare simulated and exact means for every effect."""
        for effect in EFFECTS:
            with self.subTest(effect=effect):
                expr = again(Die(6), 3, 2, effect)
                gap = (
                    expr.simulate(20000, seed=7).mean()
                    - expr.distribution().mean()
                )
                self.assertLess(abs(float(gap)), 0.1)

    def test_short_forms(self) -> None:
        """Express the older methods by the general one."""
        d = Die(6)

        def low(x: int) -> bool:
            return x <= 2

        self.assertEqual(
            d.reroll_if(low, times=3).distribution(),
            again(d, 2, 3, "replace").distribution(),
        )
        self.assertEqual(
            d.explode(low, limit=3).distribution(),
            again(d, 2, 3, "add").distribution(),
        )
        # repeat_until counts every attempt, not only the extra ones.
        self.assertEqual(
            d.repeat_until(lambda x: x > 2, limit=4)
            .map(lambda a: a.value)
            .distribution(),
            again(d, 2, 3, "replace").distribution(),
        )

    def test_group(self) -> None:
        """Apply the condition to a whole group and keep its shape."""
        pair = Die(6).repeat(2)
        kept = assert_type(
            pair.roll_again(lambda v: v[0] == v[1], limit=1, effect="replace"),
            Expr[tuple[int, ...]],
        )
        self.assertEqual(
            kept.map(lambda v: v[0] == v[1]).distribution()[True], F(1, 36)
        )
        total = assert_type(
            pair.roll_again(lambda v: v[0] == v[1], limit=2, effect="add"),
            Expr[int],
        )
        self.assertEqual(
            total.distribution(),
            pair.accumulate_while(
                lambda v: v[0] == v[1], limit=2
            ).distribution(),
        )
        best = pair.roll_again(
            lambda v: True, limit=1, effect="keep_highest", score=max
        )
        self.assertEqual(
            best.distribution(), Die(6).repeat(4).max().distribution()
        )

    def test_invalid(self) -> None:
        """Reject unknown effects, negative limits and stray scores."""
        d = Die(6)
        with self.assertRaises(ValueError):
            again(d, 3, -1, "add")
        with self.assertRaises(ValueError):
            again(d, 3, 1, cast(Effect, "best"))
        # The overloads forbid this call, so hide its signature.
        call = cast(Callable[..., object], d.roll_again)
        with self.assertRaises(ValueError):
            call(lambda x: True, limit=1, effect="replace", score=abs)


class PoolTests(unittest.TestCase):
    """Drop, reserve and trace dice."""

    def pool(self) -> DicePool:
        """Return three rolled dice that always show 1, 5 and 6."""
        p = DicePool(dice=[Die(faces=[n]) for n in (1, 5, 6)])
        p.roll()
        return p

    def test_origins(self) -> None:
        """Share the throw among the dice of a roll, and only there."""
        p = self.pool()
        origins = [r.origin for r in p.readings]
        assert origins[0] and origins[1] and origins[2]
        self.assertEqual(len({o.throw for o in origins if o}), 1)
        self.assertEqual(len({o.piece for o in origins if o}), 3)
        p.freeze([0])
        p.roll([1])
        new = [r.origin for r in p.readings]
        assert new[1]
        self.assertEqual((new[0], new[2]), (origins[0], origins[2]))
        self.assertNotEqual(new[1].throw, origins[1].throw)
        self.assertEqual(new[1].piece, origins[1].piece)

    def test_drop(self) -> None:
        """Take a number out of the score until the next attempt."""
        p = self.pool()
        p.drop([0])
        self.assertEqual((p.sum(), p.readings[0].status), (11, "dropped"))
        with self.assertRaises(ValueError):
            p.roll([0])
        p.restart()
        self.assertEqual(p.readings[0].status, "active")
        self.assertIsNone(p.readings[0].origin)

    def test_reserve_item(self) -> None:
        """Set the die aside until it is released."""
        p = self.pool()
        assert_type(p.reserve([1], until="next turn", keep="item"), None)
        self.assertEqual(p.sum(), 7)
        with self.assertRaises(ValueError):
            p.roll([1])
        p.release([1])
        self.assertEqual(p.sum(), 12)

    def test_reserve_value(self) -> None:
        """Write the number down and leave the die free."""
        p = self.pool()
        before = p.readings[1].origin
        p.freeze([1])
        note = assert_type(p.reserve([1], "next turn", keep="value"), Note)
        self.assertEqual((note.values, note.origins), ((5,), (before,)))
        self.assertEqual(note.until, "next turn")
        self.assertEqual(p.readings[1].status, "active")
        with self.assertRaises(ValueError):
            p.sum()  # The die that lost its number was not rolled yet.
        p.roll([1])
        self.assertEqual(p.sum(), 12)
        p.restart()
        self.assertEqual(p.notes, (note,))
        self.assertEqual(assert_type(p.release(note), tuple[int, ...]), (5,))
        with self.assertRaises(ValueError):
            p.release(note)

    def test_invalid_value_reservation_is_atomic(self) -> None:
        """Leave the pool as it was when one die cannot be noted."""
        p = self.pool()
        p.drop([2])
        old = p.readings
        with self.assertRaises(ValueError):
            p.reserve([0, 2], keep="value")
        self.assertEqual((p.readings, p.notes), (old, ()))
        with self.assertRaises(ValueError):
            DicePool(1).reserve([0], keep="value")
        with self.assertRaises(ValueError):
            p.reserve([0], keep=cast(Literal["value"], "both"))


class PopulationTests(unittest.TestCase):
    """Return cards to a place and reserve cards or numbers."""

    def after_return(
        self, position: Position, shuffled: bool = False
    ) -> list[int]:
        """Draw the top of a known deck, return it and list the deck."""
        deck = Deck(range(1, 7), seed=3)
        card = deck.draw()
        deck.return_item(card, position=position)
        if shuffled:
            deck.shuffle()
        return [item.value for item in deck.available]

    def test_positions(self) -> None:
        """Place a card at the top, the bottom and a counted place."""
        self.assertEqual(self.after_return("top"), [1, 2, 3, 4, 5, 6])
        self.assertEqual(self.after_return("bottom"), [2, 3, 4, 5, 6, 1])
        self.assertEqual(self.after_return(1), self.after_return("top"))
        self.assertEqual(self.after_return(3), [2, 3, 1, 4, 5, 6])
        self.assertEqual(self.after_return(6), self.after_return("bottom"))
        for bad in (0, 7, -1, True, "middle"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.after_return(cast(Position, bad))

    def test_same_card_in_three_places(self) -> None:
        """Repeat the card always, never, or one time in six."""

        def repeats(position: Position, shuffled: bool, trials: int) -> int:
            """Count the draws that find the returned card again."""
            count = 0
            for seed in range(trials):
                deck = Deck(range(1, 7), seed=seed)
                deck.shuffle()
                card = deck.draw()
                deck.return_item(card, position=position)
                if shuffled:
                    deck.shuffle()
                count += deck.draw() == card
            return count

        self.assertEqual(repeats("top", False, 50), 50)
        self.assertEqual(repeats("bottom", False, 50), 0)
        ends: tuple[Position, ...] = ("top", "bottom")
        for position in ends:
            rate = repeats(position, True, 3000) / 3000
            self.assertAlmostEqual(rate, 1 / 6, delta=0.03)

    def test_block_keeps_order(self) -> None:
        """Insert a batch as one block, first item nearest the top."""
        cases: tuple[tuple[Position, list[int]], ...] = (
            ("top", [1, 2, 3, 4, 5]),
            ("bottom", [3, 4, 5, 1, 2]),
            (2, [3, 1, 2, 4, 5]),
        )
        for position, expected in cases:
            deck = Deck(range(1, 6))
            deck.return_items(deck.draw(2), position=position)
            self.assertEqual([i.value for i in deck.available], expected)

    def test_failed_batch_is_atomic(self) -> None:
        """Return nothing when one item of the batch is not eligible."""
        deck = Deck([1, 2, 3])
        a, b = deck.draw(2)
        deck.reserve(b, keep="item")
        for batch in ([a, b], [a, a]):
            with self.assertRaises(ValueError):
                deck.return_items(batch, position="top")
        self.assertEqual([i.value for i in deck.available], [3])

    def test_urn_has_no_positions(self) -> None:
        """Return without a position, and without a warning."""
        urn = Urn([1, 2], seed=1)
        ball = urn.draw()
        with self.assertRaises(ValueError):
            urn.return_item(ball, position="top")
        with warnings.catch_warnings():
            warnings.simplefilter("error")
            urn.return_item(ball)
        self.assertEqual(len(urn.available), 2)

    def test_reserve_item_or_value(self) -> None:
        """Hold the card itself, or only the number on it."""
        deck = Deck([7, 8, 9])
        a, b = deck.draw(2)
        self.assertEqual(deck.origin(a).throw, deck.origin(b).throw)
        self.assertNotEqual(deck.origin(a).piece, deck.origin(b).piece)
        deck.reserve(a, until="next turn", keep="item")
        with self.assertRaises(ValueError):
            deck.discard(a)
        note = assert_type(deck.reserve(b, keep="value"), Note)
        with self.assertRaises(ValueError):
            deck.reserve(b, keep="value")
        deck.discard(b)
        self.assertEqual(deck.release(note), (8,))
        with self.assertRaises(ValueError):
            deck.origin(deck.available[0])


class OlderCallTests(unittest.TestCase):
    """Keep the calls of version 0.2.0 working, with a warning."""

    def test_pool(self) -> None:
        """Discard a die and reserve one without saying what to keep."""
        p = DicePool(3, seed=4)
        p.roll()
        with self.assertWarns(DeprecationWarning):
            p.discard([0])
        with self.assertWarns(DeprecationWarning):
            p.reserve([1], until=2)
        self.assertEqual(
            [r.status for r in p.readings], ["dropped", "reserved", "active"]
        )

    def test_deck(self) -> None:
        """Reserve without a kind and return to the bottom."""
        deck = Deck([1, 2, 3])
        a, b = deck.draw(2)
        with self.assertWarns(DeprecationWarning):
            deck.reserve(a)
        self.assertEqual(deck.status(a), "reserved")
        with self.assertWarns(DeprecationWarning):
            deck.return_item(b)
        self.assertEqual([i.value for i in deck.available], [3, 2])
        with self.assertWarns(DeprecationWarning):
            deck.release(a)
            deck.return_items([a])
        items: tuple[Item, ...] = deck.available
        self.assertEqual([i.value for i in items], [3, 2, 1])


class RepeatNotationTests(unittest.TestCase):
    """Parse the general repetition."""

    def test_effects(self) -> None:
        """Read the condition, the limit and each effect."""
        names: dict[str, Effect] = {
            "REPLACE": "replace",
            "ADD": "add",
            "KH": "keep_highest",
            "KL": "keep_lowest",
        }
        for name, effect in names.items():
            with self.subTest(name=name):
                self.assertEqual(
                    parse(f"REPEAT(D6, x<=3, 1, {name})").distribution(),
                    again(Die(6), 3, 1, effect).distribution(),
                )
        self.assertEqual(
            parse("REPEAT(D20,TRUE,1,KH)").distribution(),
            Die(20).repeat(2).max().distribution(),
        )

    def test_each_die_on_its_own(self) -> None:
        """Repeat each die before the sum, not the sum itself."""
        one = again(Die(6), 1, 1, "replace")
        self.assertEqual(
            parse("REPEAT(2D6,x==1,1,REPLACE)+1").distribution(),
            (one.repeat(2).sum() + 1).distribution(),
        )
        self.assertEqual(
            parse("SUM(KH(2,V(REPEAT(3D6,x==1,1,REPLACE))))").distribution(),
            one.repeat(3).keep_highest(2).sum().distribution(),
        )

    def test_invalid(self) -> None:
        """Reject missing effects, bad limits and compound arguments."""
        for text in (
            "REPEAT(D6,x<=3,1)",
            "REPEAT(D6,x<=3,1,MAX)",
            "REPEAT(D6,x<=3,-1,ADD)",
            "REPEAT(D6,3,1,ADD)",
            "REPEAT(D6+1,x<=3,1,ADD)",
        ):
            with (
                self.subTest(text=text),
                self.assertRaises((NotationError, ValueError)),
            ):
                parse(text)


if __name__ == "__main__":
    unittest.main()
