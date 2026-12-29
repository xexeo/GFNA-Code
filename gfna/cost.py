"""Exact cost versus total variation for two independent catalogue dice."""

import csv
from collections import Counter
from collections.abc import Callable, Hashable, Iterable
from dataclasses import dataclass
from fractions import Fraction
from itertools import combinations_with_replacement, product
from pathlib import Path


@dataclass(frozen=True)
class Item:
    """Charge setup once per model and unit price once per copy."""

    name: str
    unit: int
    setup: int
    faces: tuple[int, ...]

    def __post_init__(self) -> None:
        """Reject unnamed models, negative prices and empty dice."""
        if not self.name or not self.faces or min(self.unit, self.setup) < 0:
            raise ValueError("invalid model, faces or price")


def catalogue(path: Path) -> list[Item]:
    """Read integer costs and space-separated face inscriptions."""
    with path.open(encoding="utf-8-sig", newline="") as stream:
        items = [
            Item(
                row["id"].strip(),
                int(row["unit"]),
                int(row["setup"]),
                tuple(map(int, row["faces"].split())),
            )
            for row in csv.DictReader(stream)
        ]
    if not items or len({i.name for i in items}) != len(items):
        raise ValueError("provide distinct model identifiers")
    return items


@dataclass(frozen=True, order=True)
class Result:
    """Store per-game cost, absolute probability error and model names."""

    cost: Fraction
    error: Fraction
    left: str
    right: str


def evaluate[T: Hashable](
    items: list[Item],
    copies: int,
    observe: Callable[[int, int], T],
    target: dict[T, Fraction],
    *,
    support_only: bool = False,
) -> list[Result]:
    """Evaluate all unordered purchases for a symmetric observation.

    Include outcomes outside the target unless explicitly forbidden.
    Sampling is independent and all physical faces are equiprobable.
    """
    if copies <= 0 or sum(target.values()) != 1 or min(target.values()) < 0:
        raise ValueError("invalid print run or target")
    if len({i.name for i in items}) != len(items):
        raise ValueError("duplicate model")
    results = []
    for a, b in combinations_with_replacement(items, 2):
        hist = Counter(observe(x, y) for x, y in product(a.faces, b.faces))
        if support_only and any(not target.get(k) for k in hist):
            continue
        total = hist.total()
        # TV equals one minus the overlap of normalized masses.
        overlap = sum(
            (min(p, Fraction(hist[k], total)) for k, p in target.items()),
            start=Fraction(),
        )
        fixed = a.setup + (b.setup if a.name != b.name else 0)
        cost = Fraction(fixed, copies) + a.unit + b.unit
        results.append(Result(cost, 1 - overlap, a.name, b.name))
    return sorted(results)


def frontier(results: Iterable[Result]) -> list[Result]:
    """Return all nondominated pairs, retaining equally good purchases."""
    points: list[Result] = []
    for r in sorted(results):
        if (
            not points
            or r.error < points[-1].error
            or (r.error == points[-1].error and r.cost == points[-1].cost)
        ):
            points.append(r)
    return points


def best(results: Iterable[Result], budget: Fraction) -> list[Result]:
    """Minimize error within budget, breaking ties by lowest cost."""
    feasible = [p for p in frontier(results) if p.cost <= budget]
    return [p for p in feasible if p.error == feasible[-1].error]
