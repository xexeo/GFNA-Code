"""Exact inverse queries by carry-free polynomial evaluation."""

from collections import Counter, defaultdict
from itertools import combinations_with_replacement as pairs
from time import perf_counter

type Die = tuple[int, ...]
type Law = tuple[int, ...]


class Index:
    """Store individual dice only. Labels are one-based."""

    def __init__(self, n: int, m: int) -> None:
        if n < 1 or m < 1:
            raise ValueError("positive face and label counts required")
        self.n, self.m, self.base = n, m, n * n + 1
        self.by_code = {
            sum(self.base ** (x - 1) for x in d): d
            for d in pairs(range(1, m + 1), n)
        }

    def solve(self, counts: Law, doubles: Law | None = None) -> set[tuple[Die, Die]]:
        """Counts start at sum 2. Optional doubles count starts at label 1."""
        if (len(counts) != 2 * self.m - 1 or sum(counts) != self.n**2
                or any(type(k) is not int or k < 0 for k in counts)):
            raise ValueError("invalid sum counts")
        if doubles is not None and (len(doubles) != self.m or any(
                type(k) is not int or k < 0 for k in doubles)):
            raise ValueError("invalid doubles")
        target = sum(k * self.base**i for i, k in enumerate(counts))
        solutions = set()
        for code, a in self.by_code.items():
            if code * code > target:
                continue
            quotient, remainder = divmod(target, code)
            if remainder or quotient not in self.by_code:
                continue
            b = self.by_code[quotient]
            if doubles is None or diagonal(a, b, self.m) == doubles:
                solutions.add((min(a, b), max(a, b)))
        return solutions


def diagonal(a: Die, b: Die, m: int) -> Law:
    """Multiply the multiplicities of identical labels."""
    return tuple(a.count(x) * b.count(x) for x in range(1, m + 1))


def audit(n: int, m: int) -> None:
    """Use a separate direct face enumeration as the oracle."""
    direct = defaultdict(set)
    joint = defaultdict(set)
    for a, b in pairs(list(pairs(range(1, m + 1), n)), 2):
        sums = [0] * (2 * m - 1)
        flags = [0] * m
        for x in a:
            for y in b:
                sums[x + y - 2] += 1
                if x == y:
                    flags[x - 1] += 1
        direct[tuple(sums)].add((a, b))
        joint[tuple(sums), tuple(flags)].add((a, b))
    start = perf_counter()
    index = Index(n, m)
    for law, expected in direct.items():
        if index.solve(law) != expected:
            raise AssertionError(law)
    for (law, flags), expected in joint.items():
        if index.solve(law, flags) != expected:
            raise AssertionError((law, flags))
    print(n, m, len(index.by_code), len(direct), len(joint),
          round(perf_counter() - start, 3), flush=True)
    # Include unrealizable laws, including internal gaps.
    if (n, m) == (3, 3):
        tested = 0
        for outcomes in pairs(range(5), 9):
            table = Counter(outcomes)
            law = tuple(table[i] for i in range(5))
            if index.solve(law) != direct.get(law, set()):
                raise AssertionError(law)
            tested += 1
        print("all, impossible:", tested, tested - len(direct))


if __name__ == "__main__":
    for dimensions in [(3, 3), (6, 3), (6, 4), (6, 5), (6, 6)]:
        audit(*dimensions)
