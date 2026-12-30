"""Exact design frontiers for the archived race. Run from repository root."""

import csv
from fractions import Fraction
from itertools import combinations_with_replacement as pairs
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT.parent / "results"
RUNS = (1, 10, 100, 500, 1000)
type Die = tuple[int, ...]
type Row = dict[str, str]


def read(name: str) -> list[Row]:
    """Use the original tables, including product-specific price steps."""
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write(name: str, rows: list[dict]) -> None:
    """Store fractions without floating point conversion."""
    with (OUT / name).open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def price(model: str, copies: int, repeated: bool) -> int:
    """Return ten-thousandths of a dollar per piece."""
    printed = model.startswith("C")
    name = "CustomColorD" + model[1:] if printed else model
    table = "tgc-printed.csv" if printed else "tgc-stock.csv"
    row = next(r for r in read(table) if r["id"] == name)
    qty = copies if printed else copies * (1 + repeated)
    tiers = [int(k[4:]) for k in row if k.startswith("usd_")]
    step = max(k for k in tiers if k <= qty)
    amount = Fraction(row[f"usd_{step}"]) * 10000
    if amount.denominator != 1:
        raise ValueError("price precision")
    return int(amount)


def families(free: bool) -> dict[str, list[Die]]:
    """Separate fixed stock models from freely printed dice."""
    items = {f"D{n}": [tuple(range(1, n + 1))]
             for n in (3, 4, 6, 8, 10, 12, 20)}
    if free:
        for n in (4, 6, 8):
            items[f"C{n}"] = list(pairs(range(1, 7), n))
    else:
        items["C6"] = [tuple(map(int, r["faces"].split()))
                       for r in read("custos.csv") if r["id"] in
                       ("A1", "A2", "B1", "B2")]
    return items


def code(die: Die) -> tuple[int, int]:
    """Base 512 exceeds the largest product of face counts (400).

    Direct multiplication yields sums. Reversed exponents on a second
    channel would mix doubles, so use a sparse extra digit per label:
    exponents i + 41*j encode ordered pairs uniquely for labels 1..20.
    """
    return (sum(1 << (9 * x) for x in die),
            sum(1 << (9 * 41 * x) for x in die))


def blocks(free: bool) -> list[dict]:
    """Keep one best witness per cost class, observation and support policy."""
    items = families(free)
    target = [(int(r["sum"]), int(r["total"]), int(r["doubles"]))
              for r in read("alvo.csv")]
    mass = sum(t for _, t, _ in target)
    results = []
    for a, b in pairs(items, 2):
        left, right = items[a], items[b]
        size = len(left[0]) * len(right[0])
        goal = [(9*s, 9*21*s if s % 2 == 0 else 0,
                 t*size, d*size) for s, t, d in target]
        coded = [(y, *code(y)) for y in right]
        best = [mass * size + 1] * 4
        feasible = [0] * 4
        ties = [0] * 4
        witness = [""] * 4
        tested = 0
        for i, x in enumerate(left):
            first, _ = code(x)
            for j in range(i if a == b else 0, len(right)):
                y, normal, sparse = coded[j]
                sums, joint = first * normal, first * sparse
                overlap = both = valid = legal = 0
                for shift, diag, total, bonus in goal:
                    z = (sums >> shift) & 511
                    d = (joint >> diag) & 511 if diag else 0
                    valid += z if total else 0
                    legal += (d if bonus else 0) + (z-d if total > bonus else 0)
                    overlap += min(z * mass, total)
                    both += min(d * mass, bonus) + min((z-d) * mass, total-bonus)
                tested += 1
                for k, hit in enumerate((overlap, both, overlap, both)):
                    if (k == 2 and valid != size) or (k == 3 and legal != size):
                        continue
                    feasible[k] += 1
                    loss = size * mass - hit
                    if loss < best[k]:
                        best[k], ties[k] = loss, 0
                        witness[k] = (" ".join(map(str, x)) + " / "
                                      + " ".join(map(str, y)))
                    ties[k] += loss == best[k]
        for k in range(4):
            error = Fraction(best[k], size * mass) if feasible[k] else None
            results.append(dict(space="free" if free else "fixed", left=a,
                                right=b, rule=("S", "SD")[k % 2], strict=k//2,
                                tested=tested, feasible=feasible[k], ties=ties[k],
                                tv=error, faces=witness[k]))
    return results


def frontier(data: list[dict]) -> list[dict]:
    """A more expensive point survives only if it improves exact TV."""
    out = []
    for copies in RUNS:
        groups = {}
        for r in data:
            if r["tv"] is None:
                continue
            a, b = r["left"], r["right"]
            cost = price(a, copies, a == b) + price(b, copies, a == b)
            key = r["space"], r["rule"], r["strict"]
            groups.setdefault(key, []).append((cost, r["tv"], a, b, r))
        for group in groups.values():
            record = Fraction(2)
            for cost, error, a, b, row in sorted(group):
                if error < record:
                    out.append(dict(copies=copies, usd=f"{cost//10000}.{cost%10000:04d}",
                                    **row))
                    record = error
    return out


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    data = blocks(False) + blocks(True)
    write("production-blocks.csv", data)
    curve = frontier(data)
    write("production-frontier.csv", curve)
    print(len(data), "blocks with policies,", len(curve), "frontier points")
