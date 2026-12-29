"""Reproduce the order of observations and its effect on the dice census."""

from collections import Counter
from itertools import combinations_with_replacement, product
from math import comb
from pathlib import Path

from gfna.observations import Partition, partition, reduce_columns, witness


def observations(x: int, y: int) -> dict[str, int | tuple[int, ...]]:
    """Observe the same ordered outcome under each rule."""
    s, d = x + y, x == y
    h, k = max(x, y) >= 5, x % 2 + y % 2
    return {
        "R": (x, y),
        "U": (min(x, y), max(x, y)),
        "Smax": (s, max(x, y)),
        "Smin": (s, min(x, y)),
        "Sprod": (s, x * y),
        "SDH": (s, d, h),
        "SDK": (s, d, k),
        "SDHK": (s, d, h, k),
        "SD": (s, d),
        "S": s,
        "D": d,
        "P": s % 2,
        "M": max(x, y),
        "L": min(x, y),
        "T": x * y,
    }


def census(blocks: Partition, dice: list[tuple[int, ...]]) -> tuple[int, int]:
    """Count equipment classes and indistinguishable pairs of designs."""
    width = len(set(blocks))
    laws: Counter[bytes] = Counter()
    for a, b in combinations_with_replacement(dice, 2):
        counts = bytearray(width)
        for x in a:
            offset = 6 * (x - 1) - 1
            for y in b:
                counts[blocks[offset + y]] += 1
        laws[bytes(counts)] += 1
    return len(laws), sum(comb(n, 2) for n in laws.values())


def main() -> None:
    """Compute canonical partitions, cover edges and exact counts."""
    domain = list(product(range(1, 7), repeat=2))
    rows = [observations(x, y) for x, y in domain]
    parts = {name: partition(row[name] for row in rows) for name in rows[0]}
    names = ("S", "M", "L", "T", "D", "P")
    print(
        "Kept:", [names[i] for i in reduce_columns([parts[n] for n in names])]
    )
    chosen = ("R", "U", "SDHK", "SDH", "SDK", "SD", "S", "D", "P")
    nodes = list(dict.fromkeys(parts[n] for n in chosen))
    edges = {
        (a, b)
        for a, b in product(nodes, repeat=2)
        if a != b and witness(a, b) is None
    }
    for a, b in sorted(edges):
        if not any((a, c) in edges and (c, b) in edges for c in nodes):
            print(
                [n for n in chosen if parts[n] == a],
                "->",
                [n for n in chosen if parts[n] == b],
            )
    dice = list(combinations_with_replacement(range(1, 7), 6))
    lines = ["rule blocks classes pairs"]
    for name in (*chosen, "Smax", "Smin", "Sprod"):
        blocks = parts[name]
        classes, pairs = census(blocks, dice)
        lines.append(f"{name} {len(set(blocks))} {classes} {pairs}")
    content = "\n".join(lines) + "\n"
    print(content)
    Path("ordem.dat").write_text(content, encoding="ascii", newline="\n")


if __name__ == "__main__":
    main()
