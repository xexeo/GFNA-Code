"""Stress test the calibrated tables with different combat policies."""

import csv
from fractions import Fraction as F
from itertools import product
from pathlib import Path

from examples.battle_design import adjacent
from examples.inverse_design import (
    Profile,
    Row,
    discrepancy,
    encode,
    targets,
    write,
)


def chance(
    kernel: Profile, cap: int, guard: bool, small: bool = False
) -> dict[tuple[int, int], F]:
    """Evaluate a cap on attacking dice and an optional retreat rule."""
    values: dict[tuple[int, int], F] = {}
    for a in range(11 if small else 21):
        for d in range(11 if small else 21):
            if d == 0:
                p = F(1)
            elif a == 0 or (guard and a < d):
                p = F(0)
            else:
                x, y = min(a, cap), min(d, 2)
                row = kernel[f"{x}v{y}"]
                p = sum(
                    (
                        F(c, sum(row)) * values[a - min(x, y) + i, d - i]
                        for i, c in enumerate(row)
                    ),
                    F(0),
                )
            values[a, d] = p
    return {
        k: p
        for k, p in values.items()
        if min(k) > 0
        and (small or max(k) > 10)
        and (not guard or k[0] >= k[1])
    }


def evaluate(folder: Path) -> None:
    """Contrast frozen designs with a separate multi-policy refit."""
    base = targets()["Risk"]
    out: list[Row] = []
    with (folder / "calibration.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    policies = ((3, False), (2, False), (3, True))
    references = {p: chance(base, *p, small=True) for p in policies}

    def objective(kernel: Profile) -> tuple[F, F]:
        """Minimize the worst small-grid error across three policies."""
        worst = F(0)
        for p, reference in references.items():
            win = chance(kernel, *p, small=True)
            worst = max(
                worst, max(abs(win[k] - v) for k, v in reference.items())
            )
        return worst, max(discrepancy(base[k], v) for k, v in kernel.items())

    robust: list[Row] = []
    for n in sorted({int(r["bins"]) for r in rows}):
        groups = [adjacent(t, n) for t in base.values()]
        candidates = (
            dict(zip(base, opt, strict=True)) for opt in product(*groups)
        )
        chosen = min(candidates, key=objective)
        loss, local = objective(chosen)
        labels = {k: encode(t) for k, t in chosen.items()}
        robust.append(
            dict(bins=n, small_max=loss, round_error=local, **labels)
        )
        rows.append(dict(bins=str(n), method="robust", **labels))
    write(folder, "robust", robust)
    for cap, guard in policies:
        ref = chance(base, cap, guard)
        for row in rows:
            kernel = {k: tuple(map(int, row[k].split())) for k in base}
            win = chance(kernel, cap, guard)
            errors = {k: abs(p - win[k]) for k, p in ref.items()}
            worst = max(errors, key=lambda k: errors[k])
            if cap == 3 and not guard and row["method"] != "robust":
                assert errors[worst] == F(row["outer_max"])
            out.append(
                dict(
                    cap=cap,
                    retreat=int(guard),
                    states=len(ref),
                    bins=row["bins"],
                    method=row["method"],
                    maximum=errors[worst],
                    a=worst[0],
                    d=worst[1],
                    mean=sum(errors.values(), F(0)) / len(ref),
                )
            )
    write(folder, "policy", out)


if __name__ == "__main__":
    evaluate(Path("results/inverse_design"))
