"""Synthesize finite uniform devices and bounded pairs of fair dice."""

from collections import Counter, defaultdict
from collections.abc import Hashable, Iterator
from fractions import Fraction
from itertools import combinations_with_replacement
from math import lcm

from .core import Distribution

type Faces = tuple[int, ...]
type Pair = tuple[Faces, Faces]


def uniform_counts[T: Hashable](
    target: Distribution[T], size: int | None = None
) -> dict[T, int]:
    """Return label counts for one uniform draw, minimal by default.

    Each label needs exactly size times its probability in slots.
    Keep counts compressed even when the common denominator is large.
    """
    masses = target.pmf
    minimum = lcm(*(p.denominator for p in masses.values()))
    if size is None:
        size = minimum
    if type(size) is not int or size < 1 or size % minimum:
        raise ValueError(f"size must be a positive multiple of {minimum}")
    return {x: int(p * size) for x, p in masses.items()}


def difference[T: Hashable](
    target: Distribution[T], actual: Distribution[T]
) -> tuple[T, Fraction, Fraction] | None:
    """Give one differing observation and both masses, or None."""
    left, right = target.pmf, actual.pmf
    for x in left | right:
        p = left.get(x, Fraction())
        q = right.get(x, Fraction())
        if p != q:
            return x, p, q
    return None


def dice_pairs(
    target: Distribution[int],
    *,
    max_label: int,
    joint: Distribution[tuple[int, bool]] | None = None,
) -> Iterator[Pair]:
    """Enumerate independent fair six-sided dice matching a sum law.

    Labels range from 1 through max_label. Ignore face permutations
    and exchanging dice. Optionally require the joint law of the sum
    and the event that both labels agree. Exhaustion proves absence
    only within these bounds. A large bound can be very expensive.
    """
    if type(max_label) is not int or max_label < 1:
        raise ValueError("max_label must be a positive integer")
    masses = target.pmf
    if any(type(x) is not int for x in masses):
        raise TypeError("expected integer sums")
    if any(36 % p.denominator for p in masses.values()):
        return
    counts = uniform_counts(target, 36)
    low, high = min(counts), max(counts)
    if low < 2 or high > 2 * max_label:
        return
    expected = joint.pmf if joint is not None else None

    # Index sorted dice by endpoints. Extremes must add exactly,
    # even when there are gaps in the requested support.
    groups: dict[tuple[int, int], list[Faces]] = defaultdict(list)
    labels = range(max(1, low - max_label), min(max_label, high - 1) + 1)
    for faces in combinations_with_replacement(labels, 6):
        groups[faces[0], faces[-1]].append(faces)
    for (first, last), group in groups.items():
        partners = groups.get((low - first, high - last), [])
        for a in group:
            for b in partners:
                if a > b:
                    continue
                if Counter(x + y for x in a for y in b) != counts:
                    continue
                if expected is not None:
                    events = Counter((x + y, x == y) for x in a for y in b)
                    if {
                        k: Fraction(n, 36) for k, n in events.items()
                    } != expected:
                        continue
                yield a, b
