"""Finite observations ordered by deterministic recoverability."""

from collections.abc import Hashable, Iterable, Sequence

type Partition = tuple[int, ...]


def partition(values: Iterable[Hashable]) -> Partition:
    """Give each outcome its block number, in first-occurrence order.

    Use the same domain order for every observation being compared.
    The canonical labels make equality independent of output names.
    """
    codes: dict[Hashable, int] = {}
    return tuple(codes.setdefault(x, len(codes)) for x in values)


def witness(source: Partition, target: Partition) -> tuple[int, int] | None:
    """Find two outcomes merged by source but separated by target."""
    if len(source) != len(target):
        raise ValueError("different domain sizes")
    first: dict[int, int] = {}
    for i, block in enumerate(source):
        j = first.setdefault(block, i)
        if target[j] != target[i]:
            return j, i
    return None


def reduce_columns(
    columns: Sequence[Partition],
) -> tuple[int, ...]:
    """Keep a deletion-minimal subset, preferring earlier columns.

    Recheck the current joint observation after each deletion.
    Greedy deletion does not guarantee minimum cardinality.
    """
    keep = list(range(len(columns)))
    if not keep:
        return ()
    size = len(columns[0])
    if any(len(col) != size for col in columns):
        raise ValueError("different domain sizes")
    for i in reversed(range(len(columns))):
        rest = [j for j in keep if j != i]
        joint = partition(
            tuple(columns[j][k] for j in rest) for k in range(size)
        )
        if witness(joint, columns[i]) is None:
            keep.remove(i)
    return tuple(keep)
