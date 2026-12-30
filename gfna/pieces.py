"""Separate the piece, the throw and the reading rule.

A Die creates the piece, its marks and the way of reading them in one
step. This module keeps the three apart, so that one resting piece can
be read by several rules without being thrown again. Every reading
carries its origin: the throw and the piece it came from.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from fractions import Fraction

from .core import (
    Die,
    Expr,
    RandomSource,
    Seed,
    Source,
    Weight,
    _conditions,
    _int,
    _normalize,
    _rng,
    _weighted_index,
)


def _token() -> str:
    """Name a throw, piece or session without using the seeded source.

    Two sessions with the same seed must still have distinct origins.
    """
    return uuid.uuid4().hex


@dataclass(frozen=True)
class Origin:
    """Identify the throw and the piece a reading came from."""

    throw: str
    piece: str


@dataclass(frozen=True, init=False)
class ReadingRule:
    """Assign an integer to each face, by zero-based position."""

    values: tuple[int, ...]

    def __init__(self, values: Iterable[int]) -> None:
        """Validate and store one integer per face."""
        readings = tuple(_int(v) for v in values)
        if not readings:
            raise ValueError("a reading rule needs at least one face")
        object.__setattr__(self, "values", readings)


@dataclass(frozen=True)
class Observation:
    """A number read from a resting piece, with its origin and rule."""

    value: int
    origin: Origin
    rule: ReadingRule

    def same_reading(self, other: Observation) -> bool:
        """Tell whether the difference to another reading must be zero.

        This takes the same origin and the same rule. Equal values are
        not enough, and neither is a shared throw read by two rules.
        """
        return self.origin == other.origin and self.rule == other.rule


@dataclass(frozen=True)
class Rest:
    """The outcome of one throw, before anyone reads it."""

    face: int
    piece: Piece
    origin: Origin

    def read(self, rule: ReadingRule) -> Observation:
        """Apply a rule to this outcome without throwing again."""
        self.piece._check(rule)
        return Observation(rule.values[self.face], self.origin, rule)


@dataclass(frozen=True, init=False)
class Piece:
    """A physical piece with faces and chances, but no numbers.

    The weights hold only under the stated launch conditions. Each piece
    has its own identity, even when another has the same description.
    """

    probabilities: tuple[Fraction, ...]
    conditions: str | None
    id: str

    def __init__(
        self,
        faces: int,
        *,
        weights: Iterable[Weight] | None = None,
        conditions: str | None = None,
    ) -> None:
        """Create a piece with equal or explicitly weighted faces."""
        if type(faces) is not int or faces <= 0:
            raise ValueError("faces must be a positive integer")
        chances = _normalize((1,) * faces if weights is None else weights)
        if len(chances) != faces:
            raise ValueError("a piece needs one weight per face")
        object.__setattr__(self, "probabilities", chances)
        object.__setattr__(self, "conditions", _conditions(conditions))
        object.__setattr__(self, "id", _token())

    @property
    def faces(self) -> int:
        """Return the number of faces."""
        return len(self.probabilities)

    def _check(self, rule: ReadingRule) -> None:
        """Reject a rule written for another number of faces."""
        if len(rule.values) != self.faces:
            raise ValueError(
                f"rule reads {len(rule.values)} faces, piece has {self.faces}"
            )

    def throw(
        self,
        *,
        seed: Seed = None,
        rng: RandomSource | None = None,
    ) -> Rest:
        """Throw the piece once and return the resting outcome."""
        face = _weighted_index(self.probabilities, _rng(seed, rng))
        return Rest(face, self, Origin(_token(), self.id))

    def with_rule(self, rule: ReadingRule) -> Die:
        """Return the equivalent die, whose reading is already fixed."""
        self._check(rule)
        return Die(
            faces=rule.values,
            weights=self.probabilities,
            conditions=self.conditions,
        )

    def joint(self, *rules: ReadingRule) -> Expr[tuple[int, ...]]:
        """Describe one throw read by several rules, in order.

        Readings with a common origin are functions of the same face, so
        their joint law is not the product of the marginal laws.
        """
        for rule in rules:
            self._check(rule)
        return Source(tuple(range(self.faces)), self.probabilities).map(
            lambda face: tuple(rule.values[face] for rule in rules)
        )
