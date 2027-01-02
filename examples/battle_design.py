"""Explore battle-aware calibration with a fixed physical device."""

from fractions import Fraction as F
from itertools import product
from math import ceil, floor
from pathlib import Path

from examples.inverse_design import (
    Counts,
    Profile,
    Row,
    conquest,
    discrepancy,
    encode,
    fit,
    masses,
    prefix,
    targets,
    write,
)

type State = tuple[int, int]
type Scores = dict[State, F]


def adjacent(t: Counts, n: int) -> list[Counts]:
    """Keep only adjacent grid points at each target boundary."""
    loc = [F(x * n, sum(t)) for x in prefix(t)]
    options = [sorted({floor(x), ceil(x)}) for x in loc]
    return [
        masses((1,) * n, cuts)
        for cuts in product(*options)
        if 0 < cuts[0] and cuts[-1] < n and tuple(sorted(set(cuts))) == cuts
    ]


def maximum(kernel: Profile, ref: Scores) -> tuple[F, F]:
    """Return maximum absolute error on the small grid and locally."""
    win = conquest(kernel, 10)
    return (
        max(abs(win[k] - ref[k]) for k in win),
        max(discrepancy(t, kernel[k]) for k, t in BASE.items()),
    )


BASE = targets()["Risk"]


def calibrate() -> list[Row]:
    """Compare nearest round boundaries to minimax battle calibration."""
    ref = conquest(BASE)
    output: list[Row] = []
    for n in (6, 8, 10, 12, 20, 36, 48, 64, 100, 400):
        v = (1,) * n
        local = {k: masses(v, fit(t, v).early) for k, t in BASE.items()}
        groups = [adjacent(t, n) for t in BASE.values()]
        candidates = [
            dict(zip(BASE, choice, strict=True)) for choice in product(*groups)
        ]
        assert local in candidates
        tuned = min(candidates, key=lambda x: maximum(x, ref))
        for name, kernel in (("local", local), ("tuned", tuned)):
            train, one = maximum(kernel, ref)
            win = conquest(kernel)
            test = [abs(win[k] - ref[k]) for k in win if max(k) > 10]
            output.append(
                dict(
                    bins=n,
                    method=name,
                    candidates=len(candidates),
                    round_error=one,
                    small_max=train,
                    outer_max=max(test),
                    outer_mean=sum(test, F(0)) / len(test),
                    outer_flips=sum(
                        (win[k] - F(1, 2)) * (ref[k] - F(1, 2)) < 0
                        for k in win
                        if max(k) > 10
                    ),
                    **{k: encode(t) for k, t in kernel.items()},
                )
            )
    return output


if __name__ == "__main__":
    folder = Path("results/inverse_design")
    folder.mkdir(parents=True, exist_ok=True)
    write(folder, "calibration", calibrate())
