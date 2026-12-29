"""Finite discrete expressions, exact evaluation and sampling (stdlib only).

A description is immutable and does not draw anything when constructed.
Every evaluation of a source occurrence performs a fresh independent draw.
Use map/bind on a single realized tuple to preserve shared observations.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import lcm, prod
import operator
import random
from typing import Any, Callable, Iterable, Mapping, TypeVar

Value = Any
F = Fraction


class ExactLimitError(RuntimeError):
    """Exact evaluation exceeded its explicitly specified work budget."""


def _nonneg(n: int, name: str = "n") -> int:
    if type(n) is not int or n < 0:
        raise ValueError(f"{name} must be a nonnegative integer")
    return n


def _int(x: Any) -> int:
    if type(x) is not int:
        raise TypeError("expected an integer reading")
    return x


def _vec(x: Any) -> tuple:
    if not isinstance(x, tuple):
        raise TypeError("expected a vector; use repeat(n) or V(...)")
    return x


def _rational(x: Any) -> Fraction:
    if isinstance(x, float):
        return F(str(x))
    return F(x)


def _normalize(weights: Iterable[Any]) -> tuple[Fraction, ...]:
    weights = tuple(_rational(w) for w in weights)
    if not weights or any(w < 0 for w in weights) or sum(weights) <= 0:
        raise ValueError("weights must be nonnegative with a positive total")
    total = sum(weights)
    return tuple(w / total for w in weights)


def _rng(seed=None, rng=None) -> random.Random:
    if rng is not None and seed is not None:
        raise ValueError("pass either seed or rng, not both")
    return rng if rng is not None else random.Random(seed)


def _weighted_index(probs: tuple[Fraction, ...], rng: random.Random) -> int:
    # Integer sampling avoids rounding even for rational weights.
    denominator = lcm(*(p.denominator for p in probs))
    target = rng.randrange(denominator)
    for i, p in enumerate(probs):
        target -= int(p * denominator)
        if target < 0:
            return i
    raise AssertionError("unnormalized weights")


class Distribution:
    """A normalized, finite probability mass function with rational masses."""
    def __init__(self, masses: Mapping[Any, Any]):
        d = {v: _rational(p) for v, p in masses.items()}
        if any(p < 0 for p in d.values()) or sum(d.values()) != 1:
            raise ValueError("distribution must be nonnegative and normalized")
        self._masses = {v: p for v, p in d.items() if p}

    @property
    def pmf(self) -> dict:
        return self._masses.copy()

    @property
    def support(self) -> tuple:
        try:
            return tuple(sorted(self._masses))
        except TypeError:
            return tuple(self._masses)

    def __getitem__(self, value):
        return self._masses.get(value, F(0))

    def probability(self, predicate: Callable[[Any], bool]) -> Fraction:
        return sum((p for v, p in self._masses.items() if predicate(v)), F(0))

    def cdf(self, k) -> Fraction:
        return self.probability(lambda v: v <= k)

    def mean(self) -> Fraction:
        return sum((F(v)*p for v, p in self._masses.items()), F(0))

    def variance(self) -> Fraction:
        m = self.mean()
        return sum(((F(v)-m)**2*p for v, p in self._masses.items()), F(0))

    def __eq__(self, other):
        return isinstance(other, Distribution) and self._masses == other._masses

    def __repr__(self):
        return f"Distribution({self._masses!r})"


class _Budget:
    def __init__(self, limit: int):
        self.remaining = _nonneg(limit, "max_work")

    def tick(self, n=1):
        self.remaining -= n
        if self.remaining < 0:
            raise ExactLimitError(
                "exact evaluation exceeded max_work; raise the limit or simulate")


def _combine(a, b, f, budget):
    out = defaultdict(F)
    for x, p in a.items():
        for y, q in b.items():
            budget.tick()
            out[f(x, y)] += p*q
    return dict(out)


def _mapped(d, f, budget):
    out = defaultdict(F)
    for x, p in d.items():
        budget.tick()
        out[f(x)] += p
    return dict(out)


def _sum_vec(v):
    return sum(_int(x) for x in _vec(v))


def _pick(v, k, high):
    v = _vec(v)
    if not 0 <= k <= len(v):
        raise ValueError("selection size exceeds vector length")
    # Deterministic descending/ascending value order; ties retain input order.
    return tuple(sorted(v, reverse=high)[:k])


class Expr:
    """Base of an immutable expression tree."""

    def _sample(self, rng):
        raise NotImplementedError

    def _exact(self, budget):
        raise NotImplementedError

    def sample(self, *, seed=None, rng=None):
        return self._sample(_rng(seed, rng))

    def distribution(self, *, max_work=1_000_000) -> Distribution:
        return Distribution(self._exact(_Budget(max_work)))

    def simulate(self, trials: int, *, seed=None, rng=None) -> Distribution:
        if _nonneg(trials, "trials") == 0:
            raise ValueError("at least one trial required")
        rnd = _rng(seed, rng)
        counts = defaultdict(int)
        for _ in range(trials):
            counts[self._sample(rnd)] += 1
        return Distribution({v: F(c, trials) for v, c in counts.items()})

    def repeat(self, n):
        return Repeat(self, _nonneg(n))

    def map(self, fn):
        """Transform a single realization; fn must be deterministic and pure."""
        return Transform(self, fn)

    def bind(self, fn):
        """Select a subsequent expression from an observed outcome."""
        return Bind(self, fn)

    def sum(self):
        # Convolution for independent repeats, avoiding materialized vectors.
        if isinstance(self, Repeat):
            return SumRepeat(self.child, self.n)
        return self.map(_sum_vec)

    def product(self):
        return self.map(lambda v: prod(_int(x) for x in _vec(v)))

    def max(self):
        return self.map(lambda v: max(_vec(v)))

    def min(self):
        return self.map(lambda v: min(_vec(v)))

    def sort(self):
        return self.map(lambda v: tuple(sorted(_vec(v))))

    def keep_highest(self, k):
        k = _nonneg(k, "k")
        return self.map(lambda v: _pick(v, k, True))

    def keep_lowest(self, k):
        k = _nonneg(k, "k")
        return self.map(lambda v: _pick(v, k, False))

    def kth(self, k):
        if _nonneg(k, "k") == 0:
            raise ValueError("k is one-based")
        return self.map(lambda v: _vec(v)[k-1])

    def count(self, predicate):
        return self.map(lambda v: sum(bool(predicate(x)) for x in _vec(v)))

    def map_each(self, fn):
        return self.map(lambda v: tuple(fn(x) for x in _vec(v)))

    def clamp(self, low, high):
        if low > high:
            raise ValueError("low > high")
        return self.map(lambda x: min(high, max(low, _int(x))))

    def reroll_if(self, predicate, *, times=1):
        """Replace qualifying result up to times; retain the last result."""
        return Reroll(self, predicate, _nonneg(times, "times"))

    def repeat_until(self, predicate, *, limit):
        """At most limit total attempts; return an Attempt, including failure."""
        if _nonneg(limit, "limit") == 0:
            raise ValueError("at least one attempt required")
        return RepeatUntil(self, predicate, limit)

    def explode(self, predicate, *, limit):
        """Accumulate scalar outcomes; limit counts extra draws, not the first."""
        return Accumulate(self, predicate, _int, _nonneg(limit, "limit"))

    def accumulate_while(self, predicate, *, limit, score=_sum_vec):
        """Repeat an entire experiment while its latest outcome meets predicate."""
        return Accumulate(self, predicate, score, _nonneg(limit, "limit"))

    def __add__(self, other):
        return PairOp(self, _as_expr(other), _scalar_add)

    def __radd__(self, other):
        return _as_expr(other) + self

    def __sub__(self, other):
        return PairOp(self, _as_expr(other), _scalar_sub)

    def __rsub__(self, other):
        return _as_expr(other) - self

    def __mul__(self, other):
        return PairOp(self, _as_expr(other), _scalar_mul)

    def __rmul__(self, other):
        return _as_expr(other) * self

    def __abs__(self):
        return self.map(lambda x: abs(_int(x)))


def _scalar_add(a, b): return _int(a) + _int(b)
def _scalar_sub(a, b): return _int(a) - _int(b)
def _scalar_mul(a, b): return _int(a) * _int(b)


def _as_expr(x):
    return x if isinstance(x, Expr) else Constant(x)


@dataclass(frozen=True)
class Constant(Expr):
    value: Any
    def _sample(self, rng): return self.value
    def _exact(self, budget):
        budget.tick()
        return {self.value: F(1)}


@dataclass(frozen=True)
class Source(Expr):
    readings: tuple[int, ...]
    probabilities: tuple[Fraction, ...]

    def __post_init__(self):
        object.__setattr__(self, "readings", tuple(self.readings))
        object.__setattr__(self, "probabilities", tuple(_rational(p) for p in self.probabilities))
        if not self.readings or len(self.readings) != len(self.probabilities):
            raise ValueError("readings and probabilities must have equal nonzero length")
        for x in self.readings:
            _int(x)
        if any(p < 0 for p in self.probabilities) or sum(self.probabilities) != 1:
            raise ValueError("invalid probabilities")

    def _sample(self, rng):
        return self.readings[_weighted_index(self.probabilities, rng)]

    def _exact(self, budget):
        out = defaultdict(F)
        for x, p in zip(self.readings, self.probabilities):
            budget.tick()
            if p:
                out[x] += p
        return dict(out)


class Die(Source):
    """A die declared by its faces, each with distinct index (zero-based)."""
    def __init__(self, sides=None, *, faces=None, weights=None):
        if (sides is None) == (faces is None):
            raise ValueError("specify either sides or faces")
        if sides is not None:
            if type(sides) is not int or sides <= 0:
                raise ValueError("sides must be a positive integer")
            faces = tuple(range(1, sides+1))
        else:
            faces = tuple(faces)
        weights = (1,)*len(faces) if weights is None else tuple(weights)
        super().__init__(faces, _normalize(weights))

    @property
    def faces(self):
        return self.readings

    def replace_face(self, index, value):
        _nonneg(index, "index")
        faces = list(self.faces)
        faces[index] = _int(value)
        return Die(faces=faces, weights=self.probabilities)


class Spinner(Source):
    def __init__(self, values, *, weights=None):
        values = tuple(values)
        weights = (1,)*len(values) if weights is None else tuple(weights)
        super().__init__(values, _normalize(weights))


class Binary(Source):
    def __init__(self, p=F(1, 2)):
        p = _rational(p)
        super().__init__((0, 1), (1-p, p))


@dataclass(frozen=True)
class Repeat(Expr):
    child: Expr
    n: int

    def _sample(self, rng):
        return tuple(self.child._sample(rng) for _ in range(self.n))

    def _exact(self, budget):
        if self.n == 0:
            budget.tick()
            return {(): F(1)}
        d = self.child._exact(budget)
        out = {(): F(1)}
        for _ in range(self.n):
            out = _combine(out, d, lambda a, b: a+(b,), budget)
        return out


@dataclass(frozen=True)
class SumRepeat(Expr):
    child: Expr
    n: int

    def _sample(self, rng):
        return sum(_int(self.child._sample(rng)) for _ in range(self.n))

    def _exact(self, budget):
        if self.n == 0:
            budget.tick()
            return {0: F(1)}
        d = self.child._exact(budget)
        out = {0: F(1)}
        for _ in range(self.n):
            out = _combine(out, d, _scalar_add, budget)
        return out


@dataclass(frozen=True)
class Transform(Expr):
    child: Expr
    fn: Callable

    def _sample(self, rng):
        return self.fn(self.child._sample(rng))

    def _exact(self, budget):
        return _mapped(self.child._exact(budget), self.fn, budget)


@dataclass(frozen=True)
class PairOp(Expr):
    left: Expr
    right: Expr
    fn: Callable

    def _sample(self, rng):
        return self.fn(self.left._sample(rng), self.right._sample(rng))

    def _exact(self, budget):
        return _combine(self.left._exact(budget), self.right._exact(budget),
                        self.fn, budget)


@dataclass(frozen=True)
class Bind(Expr):
    child: Expr
    fn: Callable

    def _sample(self, rng):
        return _as_expr(self.fn(self.child._sample(rng)))._sample(rng)

    def _exact(self, budget):
        out = defaultdict(F)
        for x, p in self.child._exact(budget).items():
            for y, q in _as_expr(self.fn(x))._exact(budget).items():
                budget.tick()
                out[y] += p*q
        return dict(out)


@dataclass(frozen=True)
class Reroll(Expr):
    child: Expr
    predicate: Callable
    times: int

    def _sample(self, rng):
        x = self.child._sample(rng)
        for _ in range(self.times):
            if not self.predicate(x):
                break
            x = self.child._sample(rng)
        return x

    def _exact(self, budget):
        d = self.child._exact(budget)
        active = d.copy()
        done = defaultdict(F)
        for _ in range(self.times):
            continuation = F(0)
            for x, p in active.items():
                budget.tick()
                if self.predicate(x):
                    continuation += p
                else:
                    done[x] += p
            if continuation == 0:
                return dict(done)
            active = {x: p*continuation for x, p in d.items()}
            budget.tick(len(active))
        for x, p in active.items():
            budget.tick()
            done[x] += p
        return dict(done)


@dataclass(frozen=True)
class Attempt:
    value: Any
    success: bool
    attempts: int


@dataclass(frozen=True)
class RepeatUntil(Expr):
    child: Expr
    predicate: Callable
    limit: int

    def _sample(self, rng):
        for i in range(1, self.limit+1):
            x = self.child._sample(rng)
            success = bool(self.predicate(x))
            if success:
                return Attempt(x, True, i)
        return Attempt(x, False, self.limit)

    def _exact(self, budget):
        d = self.child._exact(budget)
        remaining = F(1)
        out = defaultdict(F)
        for i in range(1, self.limit+1):
            failure = F(0)
            for x,p in d.items():
                budget.tick()
                success = bool(self.predicate(x))
                if success or i == self.limit:
                    out[Attempt(x, success, i)] += remaining*p
                else:
                    failure += p
            remaining *= failure
            if not remaining:
                break
        return dict(out)


@dataclass(frozen=True)
class Accumulate(Expr):
    child: Expr
    predicate: Callable
    score: Callable
    limit: int

    def _sample(self, rng):
        out = 0
        for i in range(self.limit+1):
            v = self.child._sample(rng)
            out += _int(self.score(v))
            if i == self.limit or not self.predicate(v):
                break
        return out

    def _exact(self, budget):
        d = self.child._exact(budget)
        # Separate stopping and continuing mass before convolution.
        # These are subdistributions: do not normalize them independently.
        stop, cont = defaultdict(F), defaultdict(F)
        for v, p in d.items():
            budget.tick()
            (cont if self.predicate(v) else stop)[_int(self.score(v))] += p
        full = dict(stop)
        for v, p in cont.items():
            full[v] = full.get(v, F(0))+p
        active = {0: F(1)}
        out = defaultdict(F)
        for i in range(self.limit+1):
            final = _combine(active, full if i == self.limit else stop,
                             _scalar_add, budget)
            for x, p in final.items():
                out[x] += p
            if i == self.limit:
                break
            active = _combine(active, cont, _scalar_add, budget)
            if not active:
                break
        return dict(out)


def vector(*expressions) -> Expr:
    """Ordered tuple of independent results, except explicit dependencies."""
    out = Constant(())
    for e in expressions:
        out = PairOp(out, _as_expr(e), lambda v, x: v+(x,))
    return out


def concat10(*expressions) -> Expr:
    def encode(v):
        result = 0
        for x in v:
            if not 0 <= _int(x) <= 9:
                raise ValueError("decimal digits must be between 0 and 9")
            result = 10*result + x
        return result
    return vector(*expressions).map(encode)
