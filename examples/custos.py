"""Generate the report's production cost experiments from a CSV catalogue."""

import argparse
import csv
from fractions import Fraction
from pathlib import Path

from gfna.cost import best, catalogue, evaluate, frontier


def read_target(path: Path) -> dict[tuple[int, bool], Fraction]:
    """Read counts by sum, including how often each sum is a double."""
    counts: dict[tuple[int, bool], int] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            s, n, b = (int(row[k]) for k in ("sum", "total", "doubles"))
            if (s, True) in counts or not 0 <= b <= n:
                raise ValueError("duplicate sum or invalid count")
            counts[s, False] = n - b
            counts[s, True] = b
    size = sum(counts.values())
    if not size:
        raise ValueError("empty target")
    return {k: Fraction(v, size) for k, v in counts.items()}


def main() -> None:
    """Compute movement and joint targets independently of availability."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--catalog", type=Path, default=Path("examples/custos.csv")
    )
    parser.add_argument(
        "--target", type=Path, default=Path("examples/alvo.csv")
    )
    parser.add_argument("--copies", type=int, nargs="+", default=[100, 1000])
    parser.add_argument("--budget", type=Fraction, default=Fraction(45))
    parser.add_argument("--support-only", action="store_true")
    args = parser.parse_args()
    items = catalogue(args.catalog)
    joint = read_target(args.target)
    sums = {s: joint[s, False] + joint[s, True] for s, d in joint if d}
    for copies in args.copies:
        simple = evaluate(
            items,
            copies,
            lambda x, y: x + y,
            sums,
            support_only=args.support_only,
        )
        full = evaluate(
            items,
            copies,
            lambda x, y: (x + y, x == y),
            joint,
            support_only=args.support_only,
        )
        for name, results in (("S", simple), ("SD", full)):
            print(copies, name, len(results), "budget", args.budget)
            print(
                "best",
                [
                    (r.left, r.right, str(r.cost), str(r.error))
                    for r in best(results, args.budget)
                ],
            )
            lines = ["cost error left right"]
            for r in frontier(results):
                print(r.cost, r.error, r.left, r.right)
                lines.append(
                    f"{float(r.cost):.9g} {float(r.error):.9g} "
                    f"{r.left} {r.right}"
                )
            suffix = "-fixed" if args.support_only else ""
            path = Path(f"cost-{copies}-{name}{suffix}.dat")
            path.write_text(
                "\n".join(lines) + "\n", encoding="utf-8", newline="\n"
            )


if __name__ == "__main__":
    main()
