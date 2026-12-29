"""Verify generalized Sicherman examples by counting ordered face pairs."""

from collections import Counter
from itertools import product

type Faces = tuple[int, ...]


def ordinary(n: int) -> Faces:
    """Return the usual labels of an n-sided die."""
    return tuple(range(1, n + 1))


def verify(n: int, left: Faces, right: Faces) -> None:
    """Compare every sum frequency and report the number of doubles."""
    standard = ordinary(n)
    target = Counter(x + y for x, y in product(standard, repeat=2))
    actual = Counter(x + y for x, y in product(left, right))
    if actual != target:
        raise ValueError((n, left, right, actual, target))
    doubles = sum(x == y for x, y in product(left, right))
    print(n, left, right, doubles, "/", n * n)


def main() -> None:
    """Check equal-size pairs and two replacements of unequal sizes."""
    for a, b in ((2, 2), (2, 3), (2, 4), (2, 5), (3, 4), (4, 5)):
        indices = list(product(range(a), range(b)))
        left = tuple(sorted(1 + i + j for i, j in indices))
        right = tuple(sorted(1 + b * i + a * j for i, j in indices))
        verify(a * b, left, right)

    for a in (2, 3):
        n = 2 * a
        large = tuple(sorted(x + step for x in ordinary(n) for step in (0, a)))
        verify(n, ordinary(a), large)


if __name__ == "__main__":
    main()
