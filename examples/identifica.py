"""Check the sum/doubles criterion on every subset of [1, 9]."""

from itertools import combinations, combinations_with_replacement, product


def identifiable(alphabet: tuple[int, ...]) -> bool:
    """Enumerate nonconstant three-faced dice without using the criterion."""
    dice = [d for d in combinations_with_replacement(alphabet, 3)
            if d[0] != d[-1]]
    seen = set()
    for a, b in combinations_with_replacement(dice, 2):
        law = tuple(sorted((x + y, x == y) for x, y in product(a, b)))
        if law in seen:
            return False
        seen.add(law)
    return True


def main() -> None:
    """Compare the weak Sidon test with direct identification."""
    print("size alphabets identified")
    for size in range(2, 10):
        total = found = 0
        for labels in combinations(range(1, 10), size):
            sums = [a + b for a, b in combinations(labels, 2)]
            predicted = len(sums) == len(set(sums))
            actual = identifiable(labels)
            if predicted != actual:
                raise AssertionError(labels)
            total += 1
            found += actual
        print(size, total, found)


if __name__ == "__main__":
    main()
