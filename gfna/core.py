"""Implement finite probability experiments.

Composable finite discrete experiments with exact rational
probabilities.

Expression nodes are immutable descriptions, not realized values. Each
source occurrence consumes a new draw. Use map or bind to share an
observation or condition the next experiment on it. The exact
interpreter never silently normalizes partial results when its work
budget is exhausted.
"""

from __future__ import annotations

import random
from collections import defaultdict
from collections.abc import Callable, Hashable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from math import lcm, prod
from typing import Literal, Protocol, Self, cast, overload

type Weight = int | float | str | Fraction | Decimal
type Seed = int | float | str | bytes | bytearray | None
type Masses[T: Hashable] = dict[T, Fraction]
type Predicate[T] = Callable[[T], bool]
type Effect = Literal["replace", "add", "keep_highest", "keep_lowest"]

F = Fraction


class RandomSource(Protocol):
    """Structural contract for an injectable random-number generator.

    Both random.Random and random.SystemRandom meet this interface. A
    custom generator must implement the same sampling semantics; its
    statistical quality and security are the caller's responsibility.
    """

    def randrange(self, stop: int, /) -> int:
        """Return a uniform integer in range(stop)."""
        ...

    def choice[T](self, seq: Sequence[T], /) -> T:
        """Choose one element uniformly from a nonempty sequence."""
        ...

    def sample[T](self, population: Sequence[T], k: int, /) -> list[T]:
        """Select k distinct positions uniformly, in selection order."""
        ...

    def shuffle[T](self, seq: list[T], /) -> None:
        """Permute the supplied list in place."""
        ...


class _Ordered(Protocol):
    """Describe optional ordering.

    Internal comparison contract used when sorting generic hashable
    keys.
    """

    def __lt__(self, other: Self, /) -> bool:
        """Compare two ordered values.

        Return whether this value precedes another comparable value.
        """
        ...


class ExactLimitError(RuntimeError):
    """Signal that an exact evaluation exhausted its work budget."""


def _nonneg(n: int, name: str = "n") -> int:
    """Validate a nonnegative integer.

    Validate a nonnegative integer, excluding bool despite its subclass.
    """
    if type(n) is not int or n < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return n


def _int(x: object) -> int:
    """Validate an integer reading.

    Validate an integer reading without coercing floats, strings or
    bool.
    """
    if type(x) is not int:
        raise TypeError("expected an integer reading")
    return x


def _vec[T: Hashable](x: tuple[T, ...]) -> tuple[T, ...]:
    """Validate a vector reading.

    Validate the tuple representation at dynamic API/parser boundaries.
    """
    if not isinstance(x, tuple):
        raise TypeError("expected a vector; use repeat(n) or V(...)")
    return x


def _rational(x: Weight) -> Fraction:
    """Convert a relative weight.

    Convert a weight exactly; interpret floats by their decimal
    spelling.
    """
    if isinstance(x, float):
        return F(str(x))
    return F(x)


def _normalize(weights: Iterable[Weight]) -> tuple[Fraction, ...]:
    """Normalize relative weights.

    Normalize nonnegative relative weights with a strictly positive sum.
    """
    probs: tuple[Fraction, ...] = tuple(_rational(w) for w in weights)
    total = sum(probs, F(0))
    if not probs or any(w < 0 for w in probs) or total <= 0:
        raise ValueError("weights must be nonnegative with a positive total")
    return tuple(w / total for w in probs)


def _conditions(text: str | None) -> str | None:
    """Validate the optional description of the launch conditions."""
    if text is not None and not isinstance(text, str):
        raise TypeError("conditions must be a string or None")
    return text


def _rng(
    seed: Seed = None,
    rng: RandomSource | None = None,
) -> RandomSource:
    """Obtain a random source.

    Reuse an injected PRNG, or create an isolated seeded random.Random.
    """
    if rng is not None and seed is not None:
        raise ValueError("pass either seed or rng, not both")
    return rng if rng is not None else random.Random(seed)


def _weighted_index(
    probs: tuple[Fraction, ...],
    rng: RandomSource,
) -> int:
    """Sample one elementary outcome without floating-point rounding.

    Convert the rational probabilities to integer interval lengths using
    the least common multiple of their denominators. Zero-weight
    intervals are empty and cannot be selected.
    """
    denominator = lcm(*(p.denominator for p in probs))
    target = rng.randrange(denominator)
    for i, p in enumerate(probs):
        target -= int(p * denominator)
        if target < 0:
            return i
    raise AssertionError("unnormalized weights")


class Distribution[T: Hashable]:
    """Represent a normalized finite probability mass function.

    Keys are hashable outcomes and weights are exact Fractions.
    Construction rejects negative or unnormalized mass. Zero-mass
    outcomes are omitted. Public access returns a copy so callers cannot
    invalidate normalization. Numeric statistics apply to numeric scalar
    distributions.
    """

    def __init__(self, masses: Mapping[T, Weight]) -> None:
        """Validate and store the supplied probability masses."""
        d = {v: _rational(p) for v, p in masses.items()}
        if any(p < 0 for p in d.values()) or sum(d.values()) != 1:
            raise ValueError("distribution must be nonnegative and normalized")
        self._masses: Masses[T] = {v: p for v, p in d.items() if p}

    @property
    def pmf(self) -> Masses[T]:
        """Return the probability mass function.

        Return a defensive copy of the strictly positive probability
        mass.
        """
        return self._masses.copy()

    @property
    def support(self) -> tuple[T, ...]:
        """Return the distinct outcomes.

        Return outcomes in sorted order when comparable, otherwise
        insertion.
        """
        try:
            # Hashability does not imply ordering. Attempt the optional
            # order
            # without imposing it on the entire generic distribution
            # type.
            keys = cast(Iterable[_Ordered], self._masses)
            return cast(tuple[T, ...], tuple(sorted(keys)))
        except TypeError:
            return tuple(self._masses)

    def __getitem__(self, value: T) -> Fraction:
        """Look up an outcome probability.

        Return the probability of an outcome, or zero outside the
        support.
        """
        return self._masses.get(value, F(0))

    def probability(self, predicate: Predicate[T]) -> Fraction:
        """Evaluate an event probability.

        Sum the probabilities of all outcomes satisfying a pure
        predicate.
        """
        return sum(
            (p for v, p in self._masses.items() if predicate(v)),
            F(0),
        )

    def cdf(self: Distribution[int], k: int) -> Fraction:
        """Evaluate the cumulative probability.

        Evaluate the cumulative probability of an integer result <= k.
        """
        return self.probability(lambda v: v <= k)

    def mean(self: Distribution[int]) -> Fraction:
        """Compute the exact expectation.

        Compute the exact expected value of a numeric scalar
        distribution.
        """
        return sum((F(v) * p for v, p in self._masses.items()), F(0))

    def variance(self: Distribution[int]) -> Fraction:
        """Compute the exact variance.

        Compute the exact population variance, not sample variance.
        """
        mean = self.mean()
        return sum(
            ((F(v) - mean) ** 2 * p for v, p in self._masses.items()),
            F(0),
        )

    def __eq__(self, other: object) -> bool:
        """Compare two distributions.

        Compare normalized mass functions rather than expression trees.
        """
        return (
            isinstance(other, Distribution) and self._masses == other._masses
        )

    def __repr__(self) -> str:
        """Represent the distribution for debugging.

        Return a diagnostic representation of the exact probability
        mass.
        """
        return f"Distribution({self._masses!r})"


class _Budget:
    """Shared mutable work counter for one exact interpretation.

    Each elementary enumeration or convolution step consumes work. This
    is a deterministic operation budget, not a wall-clock or memory
    limit.
    """

    def __init__(self, limit: int) -> None:
        """Validate the initial budget; zero is an allowed budget."""
        self.remaining: int = _nonneg(limit, "max_work")

    def tick(self, n: int = 1) -> None:
        """Account for evaluator work.

        Consume work and fail before returning any incomplete result.
        """
        self.remaining -= n
        if self.remaining < 0:
            raise ExactLimitError(
                "exact evaluation exceeded max_work; "
                "raise the limit or simulate"
            )


def _combine[A: Hashable, B: Hashable, C: Hashable](
    a: Mapping[A, Fraction],
    b: Mapping[B, Fraction],
    f: Callable[[A, B], C],
    budget: _Budget,
) -> Masses[C]:
    """Combine independent probability masses.

    Push the independent product of two masses through a binary
    function.

    The inputs can be subdistributions: stopping and continuing branches
    deliberately retain their original, possibly subunit total mass.
    """
    out: defaultdict[C, Fraction] = defaultdict(F)
    for x, p in a.items():
        for y, q in b.items():
            budget.tick()
            out[f(x, y)] += p * q
    return dict(out)


def _mapped[A: Hashable, B: Hashable](
    d: Mapping[A, Fraction],
    f: Callable[[A], B],
    budget: _Budget,
) -> Masses[B]:
    """Transform a probability mass.

    Push a mass function through a pure deterministic transformation.
    """
    out: defaultdict[B, Fraction] = defaultdict(F)
    for x, p in d.items():
        budget.tick()
        out[f(x)] += p
    return dict(out)


def _sum_vec(v: object) -> int:
    """Add vector readings.

    Sum a tuple of integer readings; reject a scalar or noninteger
    value.
    """
    if not isinstance(v, tuple):
        raise TypeError("expected a vector; use repeat(n) or V(...)")
    return sum(_int(x) for x in v)


def _pick(
    v: tuple[int, ...],
    k: int,
    high: bool,
) -> tuple[int, ...]:
    """Select extreme readings.

    Select k extreme values, preserving multiplicity and stable ties.
    """
    v = _vec(v)
    if not 0 <= k <= len(v):
        raise ValueError("selection size exceeds vector length")
    return tuple(sorted(v, reverse=high)[:k])


def _score(v: object) -> int:
    """Read a number, or add up the readings of a group."""
    return _sum_vec(v) if isinstance(v, tuple) else _int(v)


class Expr[T: Hashable]:
    """Base class of a typed, immutable experiment description.

    T identifies the realized outcome, not its probability. Subclasses
    implement both sampling and exact interpretation with matching
    semantics. The generic bound reflects the need for outcomes to be
    dictionary keys.
    """

    def _sample(self, rng: RandomSource) -> T:
        """Evaluate one realization.

        Interpret one realization using the supplied random source.
        """
        raise NotImplementedError

    def _exact(self, budget: _Budget) -> Masses[T]:
        """Evaluate the exact probability mass.

        Compute a finite mass function using the shared work budget.
        """
        raise NotImplementedError

    def sample(
        self,
        *,
        seed: Seed = None,
        rng: RandomSource | None = None,
    ) -> T:
        """Draw one realization.

        Produce one realization without altering the expression tree.
        """
        return self._sample(_rng(seed, rng))

    def distribution(self, *, max_work: int = 1_000_000) -> Distribution[T]:
        """Compute the exact distribution.

        Compute the exact mass or raise ExactLimitError if too costly.
        """
        return Distribution(self._exact(_Budget(max_work)))

    def simulate(
        self,
        trials: int,
        *,
        seed: Seed = None,
        rng: RandomSource | None = None,
    ) -> Distribution[T]:
        """Estimate a distribution by sampling.

        Estimate a finite distribution from independent sampled trials.
        """
        if _nonneg(trials, "trials") == 0:
            raise ValueError("at least one trial required")
        rnd = _rng(seed, rng)
        counts: defaultdict[T, int] = defaultdict(int)
        for _ in range(trials):
            counts[self._sample(rnd)] += 1
        return Distribution({v: F(c, trials) for v, c in counts.items()})

    def repeat(self, n: int) -> Expr[tuple[T, ...]]:
        """Repeat independent experiments.

        Produce n independent ordered observations; zero yields ().
        """
        return Repeat(self, _nonneg(n))

    def map[U: Hashable](self, fn: Callable[[T], U]) -> Expr[U]:
        """Transform a realized outcome.

        Transform one realization with a deterministic, pure function.
        """
        return Transform(self, fn)

    @overload
    def bind[U: Hashable](self, fn: Callable[[T], Expr[U]]) -> Expr[U]: ...

    @overload
    def bind[U: Hashable](self, fn: Callable[[T], Expr[U] | U]) -> Expr[U]: ...

    def bind[U: Hashable](
        self,
        fn: Callable[[T], Expr[U] | U],
    ) -> Expr[U]:
        """Compose dependent experiments.

        Choose a subsequent experiment conditional on the first outcome.

        A constant returned by fn is lifted into a deterministic
        experiment. The first realization is not sampled again by the
        binding operation.
        """
        return Bind(self, fn)

    def sum(self: Expr[tuple[int, ...]]) -> Expr[int]:
        """Add the participating readings.

        Sum integer readings; optimize independent repeats by
        convolution.
        """
        if isinstance(self, Repeat):
            # isinstance checks the node family, not its generic
            # argument.
            child = cast(Expr[int], self.child)
            return SumRepeat(child, self.n)
        return self.map(_sum_vec)

    def product(self: Expr[tuple[int, ...]]) -> Expr[int]:
        """Multiply integer readings; the empty product is one."""
        return self.map(lambda v: prod(_int(x) for x in _vec(v)))

    def max(self: Expr[tuple[int, ...]]) -> Expr[int]:
        """Find the largest reading.

        Return the largest reading; empty vectors raise ValueError.
        """
        return self.map(lambda v: max(_vec(v)))

    def min(self: Expr[tuple[int, ...]]) -> Expr[int]:
        """Find the smallest reading.

        Return the smallest reading; empty vectors raise ValueError.
        """
        return self.map(lambda v: min(_vec(v)))

    def sort(self: Expr[tuple[int, ...]]) -> Expr[tuple[int, ...]]:
        """Order readings.

        Sort readings in ascending order without dropping duplicates.
        """
        return self.map(lambda v: tuple(sorted(_vec(v))))

    def keep_highest(
        self: Expr[tuple[int, ...]],
        k: int,
    ) -> Expr[tuple[int, ...]]:
        """Select the k highest values in descending order."""
        k = _nonneg(k, "k")
        return self.map(lambda v: _pick(v, k, True))

    def keep_lowest(
        self: Expr[tuple[int, ...]],
        k: int,
    ) -> Expr[tuple[int, ...]]:
        """Select the k lowest values in ascending order."""
        k = _nonneg(k, "k")
        return self.map(lambda v: _pick(v, k, False))

    def kth[U: Hashable](
        self: Expr[tuple[U, ...]],
        k: int,
    ) -> Expr[U]:
        """Select a one-based position in an ordered observation."""
        if _nonneg(k, "k") == 0:
            raise ValueError("k is one-based")
        return self.map(lambda v: _vec(v)[k - 1])

    def count[U: Hashable](
        self: Expr[tuple[U, ...]],
        predicate: Predicate[U],
    ) -> Expr[int]:
        """Count the readings satisfying the supplied predicate."""
        return self.map(lambda v: sum(bool(predicate(x)) for x in _vec(v)))

    def map_each[A: Hashable, B: Hashable](
        self: Expr[tuple[A, ...]],
        fn: Callable[[A], B],
    ) -> Expr[tuple[B, ...]]:
        """Transform every vector element.

        Apply a pure function to each reading, preserving vector order.
        """
        return self.map(lambda v: tuple(fn(x) for x in _vec(v)))

    def clamp(self: Expr[int], low: int, high: int) -> Expr[int]:
        """Limit a reading to an interval.

        Restrict a scalar reading to the inclusive interval [low, high].
        """
        if low > high:
            raise ValueError("low > high")
        return self.map(lambda x: min(high, max(low, _int(x))))

    @overload
    def roll_again(
        self,
        predicate: Predicate[T],
        *,
        limit: int,
        effect: Literal["replace"],
    ) -> Expr[T]: ...

    @overload
    def roll_again(
        self,
        predicate: Predicate[T],
        *,
        limit: int,
        effect: Literal["add", "keep_highest", "keep_lowest"],
        score: Callable[[T], int] | None = None,
    ) -> Expr[int]: ...

    def roll_again(
        self,
        predicate: Predicate[T],
        *,
        limit: int,
        effect: Effect,
        score: Callable[[T], int] | None = None,
    ) -> Expr[T] | Expr[int]:
        """Repeat while the last outcome satisfies the predicate.

        The limit counts additional draws. The effect states which
        outcomes stand: only the last one (replace), all of them (add),
        the highest or the lowest. Except for replace, each outcome is
        scored first; by default a group scores the sum of its readings.
        The number of draws depends on the predicate and the limit,
        never on the effect.
        """
        limit = _nonneg(limit, "limit")
        if effect == "replace":
            if score is not None:
                raise ValueError("replace keeps the outcome; score it later")
            return RollAgain(self, predicate, limit, _same, None)
        if effect not in _MERGE:
            raise ValueError(f"unknown effect {effect!r}")
        return RollAgain(
            self, predicate, limit, score or _score, _MERGE[effect]
        )

    def reroll_if(
        self,
        predicate: Predicate[T],
        *,
        times: int = 1,
    ) -> Expr[T]:
        """Reroll selected outcomes.

        Replace qualifying outcomes at most times, keeping the last one.
        """
        return self.roll_again(
            predicate, limit=_nonneg(times, "times"), effect="replace"
        )

    def repeat_until(
        self,
        predicate: Predicate[T],
        *,
        limit: int,
    ) -> Expr[Attempt[T]]:
        """Attempt an experiment until success.

        Return an attempt record, including failure at the total limit.
        """
        if _nonneg(limit, "limit") == 0:
            raise ValueError("at least one attempt required")
        return RepeatUntil(self, predicate, limit)

    def explode(
        self: Expr[int],
        predicate: Predicate[int],
        *,
        limit: int,
    ) -> Expr[int]:
        """Model bounded exploding readings.

        Accumulate integer readings; limit counts additional draws.
        """
        return self.roll_again(
            predicate, limit=limit, effect="add", score=_int
        )

    def accumulate_while(
        self,
        predicate: Predicate[T],
        *,
        limit: int,
        score: Callable[[T], int] = _sum_vec,
    ) -> Expr[int]:
        """Accumulate scores conditionally.

        Repeat whole experiments and accumulate the score of each draw.
        """
        return self.roll_again(
            predicate, limit=limit, effect="add", score=score
        )

    def __add__(self: Expr[int], other: Expr[int] | int) -> Expr[int]:
        """Add two independently evaluated scalar operands."""
        return PairOp(self, _as_expr(other), _scalar_add)

    def __radd__(self: Expr[int], other: Expr[int] | int) -> Expr[int]:
        """Add a left operand.

        Lift a left-hand integer constant and add it to this expression.
        """
        return _as_expr(other) + self

    def __sub__(self: Expr[int], other: Expr[int] | int) -> Expr[int]:
        """Subtract an independently evaluated right-hand scalar."""
        return PairOp(self, _as_expr(other), _scalar_sub)

    def __rsub__(self: Expr[int], other: Expr[int] | int) -> Expr[int]:
        """Subtract this expression from a left-hand scalar."""
        return _as_expr(other) - self

    def __mul__(self: Expr[int], other: Expr[int] | int) -> Expr[int]:
        """Multiply two independently evaluated scalar operands."""
        return PairOp(self, _as_expr(other), _scalar_mul)

    def __rmul__(self: Expr[int], other: Expr[int] | int) -> Expr[int]:
        """Multiply by a left operand.

        Lift a left-hand scalar and multiply it by this expression.
        """
        return _as_expr(other) * self

    def __abs__(self: Expr[int]) -> Expr[int]:
        """Return the absolute value of one integer realization."""
        return self.map(lambda x: abs(_int(x)))


def _scalar_add(a: int, b: int) -> int:
    """Add validated integer readings."""
    return _int(a) + _int(b)


def _scalar_sub(a: int, b: int) -> int:
    """Subtract validated integer readings."""
    return _int(a) - _int(b)


def _scalar_mul(a: int, b: int) -> int:
    """Multiply validated integer readings."""
    return _int(a) * _int(b)


def _same[T](x: T) -> T:
    """Return the outcome unchanged."""
    return x


# How each numeric effect joins the kept score and the new one.
_MERGE: dict[str, Callable[[int, int], int]] = {
    "add": _scalar_add,
    "keep_highest": max,
    "keep_lowest": min,
}


def _as_expr[T: Hashable](x: Expr[T] | T) -> Expr[T]:
    """Lift a constant into an experiment.

    Lift a deterministic outcome without resampling an existing
    expression.
    """
    if isinstance(x, Expr):
        return x
    return Constant(x)


@dataclass(frozen=True)
class Constant[T: Hashable](Expr[T]):
    """Represent a deterministic outcome of probability one."""

    value: T

    def _sample(self, rng: RandomSource) -> T:
        """Return the stored outcome without consuming random state."""
        return self.value

    def _exact(self, budget: _Budget) -> Masses[T]:
        """Return unit mass at the stored outcome."""
        budget.tick()
        return {self.value: F(1)}


@dataclass(frozen=True)
class Source(Expr[int]):
    """Model a finite integer-valued source.

    Finite source whose indexed elementary outcomes carry integer
    readings.

    Distinct positions may share the same numeric reading. Exact
    evaluation aggregates their masses; sampling first selects an
    elementary position.

    The probabilities hold under the launch conditions, an optional
    description that enters no calculation. Sources measured under
    different conditions are different sources.
    """

    readings: tuple[int, ...]
    probabilities: tuple[Fraction, ...]
    conditions: str | None = None

    def __post_init__(self) -> None:
        """Validate the constructed source.

        Normalize container types and validate the source invariant.
        """
        object.__setattr__(self, "readings", tuple(self.readings))
        object.__setattr__(
            self,
            "probabilities",
            tuple(_rational(p) for p in self.probabilities),
        )
        if not self.readings or len(self.readings) != len(self.probabilities):
            raise ValueError(
                "readings and probabilities must have equal nonzero length"
            )
        for x in self.readings:
            _int(x)
        _conditions(self.conditions)
        if (
            any(p < 0 for p in self.probabilities)
            or sum(self.probabilities) != 1
        ):
            raise ValueError("invalid probabilities")

    def _sample(self, rng: RandomSource) -> int:
        """Choose an elementary position and return its reading."""
        return self.readings[_weighted_index(self.probabilities, rng)]

    def _exact(self, budget: _Budget) -> Masses[int]:
        """Evaluate the exact probability mass.

        Aggregate the probabilities of all faces sharing a reading.
        """
        out: defaultdict[int, Fraction] = defaultdict(F)
        for x, p in zip(self.readings, self.probabilities):
            budget.tick()
            if p:
                out[x] += p
        return dict(out)


class Die(Source):
    """Model a numbered or custom die.

    Represent numbered or customized faces with zero-based identities.
    """

    def __init__(
        self,
        sides: int | None = None,
        *,
        faces: Iterable[int] | None = None,
        weights: Iterable[Weight] | None = None,
        conditions: str | None = None,
    ) -> None:
        """Initialize the instance.

        Require exactly one of sides or faces; normalize relative
        weights.
        """
        if (sides is None) == (faces is None):
            raise ValueError("specify either sides or faces")
        readings: tuple[int, ...]
        if sides is not None:
            if type(sides) is not int or sides <= 0:
                raise ValueError("sides must be a positive integer")
            readings = tuple(range(1, sides + 1))
        else:
            assert faces is not None  # Guaranteed by the exclusive-or check.
            readings = tuple(faces)
        face_weights = (1,) * len(readings) if weights is None else weights
        super().__init__(readings, _normalize(face_weights), conditions)

    @property
    def faces(self) -> tuple[int, ...]:
        """Expose the indexed face readings.

        Expose face readings in their original elementary index order.
        """
        return self.readings

    def replace_face(self, index: int, value: int) -> Die:
        """Change a die face immutably.

        Return a new die with one changed reading and unchanged weights.
        """
        _nonneg(index, "index")
        faces = list(self.faces)
        faces[index] = _int(value)
        return Die(
            faces=faces,
            weights=self.probabilities,
            conditions=self.conditions,
        )


class Spinner(Source):
    """Model a weighted spinner.

    Represent sectors, with either equal or explicitly weighted chances.
    """

    def __init__(
        self,
        values: Iterable[int],
        *,
        weights: Iterable[Weight] | None = None,
        conditions: str | None = None,
    ) -> None:
        """Create a weighted finite source from the sector readings."""
        readings = tuple(values)
        sector_weights = (1,) * len(readings) if weights is None else weights
        super().__init__(readings, _normalize(sector_weights), conditions)


class Binary(Source):
    """Model a binary source.

    Represent an ideal binary source with p as the chance of reading
    one.
    """

    def __init__(
        self,
        p: Weight = F(1, 2),
        *,
        conditions: str | None = None,
    ) -> None:
        """Create complementary masses for zero and one."""
        probability = _rational(p)
        super().__init__((0, 1), (1 - probability, probability), conditions)


@dataclass(frozen=True)
class Repeat[T: Hashable](Expr[tuple[T, ...]]):
    """Collect a fixed number of independent realizations in a tuple."""

    child: Expr[T]
    n: int

    def _sample(self, rng: RandomSource) -> tuple[T, ...]:
        """Draw the child afresh for every position."""
        return tuple(self.child._sample(rng) for _ in range(self.n))

    def _exact(self, budget: _Budget) -> Masses[tuple[T, ...]]:
        """Evaluate the exact probability mass.

        Build the ordered product distribution by repeated
        concatenation.
        """
        if self.n == 0:
            budget.tick()
            return {(): F(1)}
        d = self.child._exact(budget)
        out: Masses[tuple[T, ...]] = {(): F(1)}
        for _ in range(self.n):
            out = _combine(out, d, lambda a, b: a + (b,), budget)
        return out


@dataclass(frozen=True)
class SumRepeat(Expr[int]):
    """Compute a sum of independent draws without storing all tuples."""

    child: Expr[int]
    n: int

    def _sample(self, rng: RandomSource) -> int:
        """Evaluate one realization.

        Draw each summand independently and validate integer readings.
        """
        return sum(_int(self.child._sample(rng)) for _ in range(self.n))

    def _exact(self, budget: _Budget) -> Masses[int]:
        """Evaluate the exact probability mass.

        Convolve scalar masses, retaining only the attainable sums.
        """
        if self.n == 0:
            budget.tick()
            return {0: F(1)}
        d = self.child._exact(budget)
        out: Masses[int] = {0: F(1)}
        for _ in range(self.n):
            out = _combine(out, d, _scalar_add, budget)
        return out


@dataclass(frozen=True)
class Transform[A: Hashable, B: Hashable](Expr[B]):
    """Apply a deterministic function to one child realization."""

    child: Expr[A]
    fn: Callable[[A], B]

    def _sample(self, rng: RandomSource) -> B:
        """Apply the function after exactly one child evaluation."""
        return self.fn(self.child._sample(rng))

    def _exact(self, budget: _Budget) -> Masses[B]:
        """Aggregate mass over all outcomes mapped to the same value."""
        return _mapped(self.child._exact(budget), self.fn, budget)


@dataclass(frozen=True)
class PairOp[A: Hashable, B: Hashable, C: Hashable](Expr[C]):
    """Combine two independent experiments.

    Apply a binary function to two independently evaluated children.
    """

    left: Expr[A]
    right: Expr[B]
    fn: Callable[[A, B], C]

    def _sample(self, rng: RandomSource) -> C:
        """Evaluate one realization.

        Evaluate left then right, even if both refer to the same node.
        """
        return self.fn(self.left._sample(rng), self.right._sample(rng))

    def _exact(self, budget: _Budget) -> Masses[C]:
        """Evaluate the exact probability mass.

        Combine the child distributions using independent product mass.
        """
        return _combine(
            self.left._exact(budget),
            self.right._exact(budget),
            self.fn,
            budget,
        )


@dataclass(frozen=True)
class Bind[A: Hashable, B: Hashable](Expr[B]):
    """Compose dependent experiments with conditional probability."""

    child: Expr[A]
    fn: Callable[[A], Expr[B] | B]

    def _sample(self, rng: RandomSource) -> B:
        """Evaluate one realization.

        Select and evaluate the next experiment after observing the
        first.
        """
        return _as_expr(self.fn(self.child._sample(rng)))._sample(rng)

    def _exact(self, budget: _Budget) -> Masses[B]:
        """Use total probability: sum p(x) times p(y given x)."""
        out: defaultdict[B, Fraction] = defaultdict(F)
        for x, p in self.child._exact(budget).items():
            for y, q in _as_expr(self.fn(x))._exact(budget).items():
                budget.tick()
                out[y] += p * q
        return dict(out)


@dataclass(frozen=True)
class RollAgain[T: Hashable, U: Hashable](Expr[U]):
    """Repeat while the last outcome satisfies a predicate.

    Each outcome is read, and merge joins the kept result with the new
    one. Without merge, the new result replaces the earlier ones.
    """

    child: Expr[T]
    predicate: Predicate[T]
    limit: int
    read: Callable[[T], U]
    merge: Callable[[U, U], U] | None

    def _sample(self, rng: RandomSource) -> U:
        """Evaluate one realization.

        Draw once, then at most limit additional times.
        """
        x = self.child._sample(rng)
        kept = self.read(x)
        for _ in range(self.limit):
            if not self.predicate(x):
                break
            x = self.child._sample(rng)
            new = self.read(x)
            kept = new if self.merge is None else self.merge(kept, new)
        return kept

    def _exact(self, budget: _Budget) -> Masses[U]:
        """Evaluate the exact probability mass.

        Propagate stopping and continuing subdistributions separately.
        """
        # These branches partition the original mass; normalizing either
        # independently would change the probability of terminating.
        stop: defaultdict[U, Fraction] = defaultdict(F)
        cont: defaultdict[U, Fraction] = defaultdict(F)
        for x, p in self.child._exact(budget).items():
            budget.tick()
            branch = cont if self.predicate(x) else stop
            branch[self.read(x)] += p
        out: defaultdict[U, Fraction] = defaultdict(F)
        ended: Masses[U] = dict(stop)
        active: Masses[U] = dict(cont)
        for _ in range(self.limit):
            for u, p in ended.items():
                out[u] += p
            if not active:
                return dict(out)
            if self.merge is None:
                # A replacement forgets which outcome requested it, so
                # only the total continuing mass matters.
                mass = sum(active.values(), F(0))
                budget.tick(len(stop) + len(cont))
                ended = {u: p * mass for u, p in stop.items()}
                active = {u: p * mass for u, p in cont.items()}
            else:
                ended = _combine(active, stop, self.merge, budget)
                active = _combine(active, cont, self.merge, budget)
        # At the final permitted draw both branches terminate.
        for last in (ended, active):
            for u, p in last.items():
                out[u] += p
        return dict(out)


@dataclass(frozen=True)
class Attempt[T: Hashable]:
    """Represent the outcome of an attempt.

    Record the final value, success flag and total number of attempts.
    """

    value: T
    success: bool
    attempts: int


@dataclass(frozen=True)
class RepeatUntil[T: Hashable](Expr[Attempt[T]]):
    """Model bounded attempts until success.

    Repeat until success or a bound on the total number of attempts.
    """

    child: Expr[T]
    predicate: Predicate[T]
    limit: int

    def _sample(self, rng: RandomSource) -> Attempt[T]:
        """Evaluate one realization.

        Return success immediately or an explicit terminal failure.
        """
        for i in range(1, self.limit + 1):
            x = self.child._sample(rng)
            success = bool(self.predicate(x))
            if success or i == self.limit:
                return Attempt(x, success, i)
        raise ValueError("at least one attempt required")

    def _exact(self, budget: _Budget) -> Masses[Attempt[T]]:
        """Evaluate the exact probability mass.

        Keep failure mass at the final attempt instead of renormalizing.
        """
        d = self.child._exact(budget)
        remaining = F(1)
        out: defaultdict[Attempt[T], Fraction] = defaultdict(F)
        for i in range(1, self.limit + 1):
            failure = F(0)
            for x, p in d.items():
                budget.tick()
                success = bool(self.predicate(x))
                if success or i == self.limit:
                    out[Attempt(x, success, i)] += remaining * p
                else:
                    failure += p
            remaining *= failure
            if not remaining:
                break
        return dict(out)


@overload
def vector[T: Hashable](*expressions: Expr[T]) -> Expr[tuple[T, ...]]: ...


@overload
def vector[T: Hashable](*expressions: Expr[T] | T) -> Expr[tuple[T, ...]]: ...


def vector[T: Hashable](*expressions: Expr[T] | T) -> Expr[tuple[T, ...]]:
    """Compose independent vector readings.

    Build an ordered tuple of independently evaluated heterogeneous
    draws.

    T represents the common outcome type; constants are lifted
    automatically. Use bind to represent a dependence rather than
    independent composition.
    """
    out: Expr[tuple[T, ...]] = Constant(())
    for e in expressions:
        out = PairOp(out, _as_expr(e), lambda v, x: v + (x,))
    return out


def concat10(*expressions: Expr[int] | int) -> Expr[int]:
    """Compose decimal digits.

    Read independent decimal digits left to right as a single integer.
    """

    def encode(v: tuple[int, ...]) -> int:
        """Encode decimal digits.

        Accumulate decimal place values; leading zeroes remain numeric.
        """
        result = 0
        for x in v:
            if not 0 <= _int(x) <= 9:
                raise ValueError("decimal digits must be between 0 and 9")
            result = 10 * result + x
        return result

    return vector(*expressions).map(encode)
