"""Export exact frequencies for the two plots in the GFNA report."""

from collections import Counter
from fractions import Fraction
from pathlib import Path

from gfna import Distribution
from gfna.synthesis import Pair, dice_pairs


def rows(pair: Pair) -> Counter[tuple[int, bool, bool]]:
    """Observe each elementary outcome once, retaining repeated faces."""
    a, b = pair
    return Counter((x + y, x == y, max(x, y) >= 5) for x in a for y in b)


def export(path: Path, pairs: list[Pair]) -> None:
    """Require equal sum laws and export counts by sum for two designs."""
    a, b = (rows(pair) for pair in pairs)
    lines = ["s total duplaA duplaB altoA altoB"]
    for s in range(2, 10):
        counts = []
        for data in (a, b):
            group = Counter({k: v for k, v in data.items() if k[0] == s})
            counts.append(
                (
                    group.total(),
                    sum(v for k, v in group.items() if k[1]),
                    sum(v for k, v in group.items() if k[2]),
                )
            )
        (n, d, h), (m, e, j) = counts
        if n != m:
            raise ValueError("sum distributions differ")
        lines.append(f"{s} {n} {d} {e} {h} {j}")
    path.write_text("\n".join(lines) + "\n", encoding="ascii", newline="\n")


def main() -> None:
    """Produce plain data tables in the working directory."""
    weights = (2, 4, 4, 8, 8, 4, 4, 2)
    target = Distribution(
        {s: Fraction(n, 36) for s, n in enumerate(weights, 2)}
    )
    designs = sorted(dice_pairs(target, max_label=6))
    export(Path("deslocamento.dat"), designs)
    witnesses: list[Pair] = [
        ((1, 1, 2, 2, 3, 3), (1, 1, 3, 4, 4, 6)),
        ((1, 1, 2, 2, 3, 4), (1, 1, 3, 3, 5, 5)),
    ]
    export(Path("limiar.dat"), witnesses)


if __name__ == "__main__":
    main()
