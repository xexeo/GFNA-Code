"""Implement the stateful operational model.

Stateful operational layer. All IDs are local to a pool/population.

Session mutators validate their preconditions before changing component
state. The PRNG is injectable/reproducible; it is not a source of
physical randomness.
"""

from __future__ import annotations

import warnings
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable
from dataclasses import dataclass, replace
from fractions import Fraction as F
from itertools import permutations
from typing import Literal, overload

from .core import (
    Die,
    Expr,
    Masses,
    RandomSource,
    Seed,
    _Budget,
    _int,
    _nonneg,
    _rng,
)
from .pieces import Origin, _token

type ReadingStatus = Literal["active", "frozen", "reserved", "dropped"]
type ItemStatus = Literal[
    "available", "drawn", "reserved", "discarded", "removed"
]
type ReserveKind = Literal["item", "value"]
type Position = Literal["top", "bottom"] | int
type SelectionPolicy = Callable[[tuple[Reading, ...], int], Iterable[int]]


@dataclass(frozen=True)
class Reading:
    """Immutable observation of an identified die and its lifecycle."""

    id: int
    die: Die
    value: int | None = None
    status: ReadingStatus = "active"
    reserved_until: object = None
    origin: Origin | None = None


@dataclass(frozen=True)
class Note:
    """Numbers written down for later, while their objects stay free."""

    values: tuple[int, ...]
    origins: tuple[Origin, ...]
    until: object = None


def _keeps_value(keep: ReserveKind | None) -> bool:
    """Interpret what a reservation keeps.

    Omitting it still reserves the object, as in earlier versions.
    """
    if keep is None:
        warnings.warn(
            'say what to reserve: keep="item" or keep="value"',
            DeprecationWarning,
            stacklevel=3,
        )
        return False
    if keep not in ("item", "value"):
        raise ValueError(f"cannot reserve {keep!r}")
    return keep == "value"


def _settle(notes: list[Note], note: Note) -> tuple[int, ...]:
    """Take an outstanding note off the list and return its numbers."""
    if note not in notes:
        raise ValueError("note is not outstanding in this session")
    notes.remove(note)
    return note.values


class DicePool:
    """Manage identified dice.

    Identified dice; frozen values contribute to score, dropped ones
    don't. All dice of one roll share a throw in their origins.
    """

    def __init__(
        self,
        n: int | None = None,
        *,
        sides: int = 6,
        dice: Iterable[Die] | None = None,
        seed: Seed = None,
        rng: RandomSource | None = None,
    ) -> None:
        """Initialize the instance.

        Validate construction parameters and initialize independent
        state.
        """
        if (n is None) == (dice is None):
            raise ValueError("specify n or dice")
        if dice is None:
            assert n is not None  # Exactly one constructor mode was selected.
            defs = tuple(Die(sides) for _ in range(_nonneg(n)))
        else:
            defs = tuple(dice)
        if not all(isinstance(d, Die) for d in defs):
            raise TypeError("dice must be Die instances")
        self._readings: dict[int, Reading] = {
            i: Reading(i, d) for i, d in enumerate(defs)
        }
        self._rng: RandomSource = _rng(seed, rng)
        self._stopped: bool = False
        self._owner: str = _token()
        self._notes: list[Note] = []

    @property
    def readings(self) -> tuple[Reading, ...]:
        """Return immutable snapshots in stable die identifier order."""
        return tuple(self._readings.values())

    @property
    def notes(self) -> tuple[Note, ...]:
        """Return the reserved values not yet released."""
        return tuple(self._notes)

    def _ids(
        self, ids: Iterable[int], allowed: Collection[str] | None = None
    ) -> tuple[int, ...]:
        """Validate die identifiers.

        Validate all identifiers and statuses before any state mutation.
        """
        ids = tuple(ids)
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate die identifier")
        for i in ids:
            if type(i) is not int or i not in self._readings:
                raise ValueError(f"unknown die ID {i!r}")
            if allowed is not None and self._readings[i].status not in allowed:
                raise ValueError(
                    f"die {i} has status {self._readings[i].status}"
                )
        return ids

    def select(
        self,
        predicate: Callable[[Reading], bool],
        *,
        statuses: Collection[str] = ("active",),
    ) -> tuple[int, ...]:
        """Select eligible dice.

        Select local IDs by status and a predicate over observations.
        """
        return tuple(
            r.id
            for r in self.readings
            if r.status in statuses and predicate(r)
        )

    def choose(
        self,
        k: int,
        predicate: Callable[[Reading], bool] = lambda r: True,
        *,
        policy: SelectionPolicy,
        statuses: Collection[str] = ("active",),
    ) -> tuple[int, ...]:
        """Apply a selection policy.

        Policy receives eligible snapshots and k; must return distinct
        eligible IDs.
        """
        k = _nonneg(k, "k")
        eligible = tuple(
            r for r in self.readings if r.status in statuses and predicate(r)
        )
        if len(eligible) < k:
            raise ValueError("not enough eligible dice")
        ids = self._ids(policy(eligible, k), statuses)
        if len(ids) != k or not set(ids) <= {r.id for r in eligible}:
            raise ValueError("policy chose an inadmissible selection")
        return ids

    def roll(self, ids: Iterable[int] | None = None) -> tuple[Reading, ...]:
        """Roll eligible dice.

        Sample selected active dice and commit all their new readings.
        """
        if self._stopped:
            raise RuntimeError("attempt has stopped")
        ids = self._ids(
            self.select(lambda r: True) if ids is None else ids, ("active",)
        )
        # Build new snapshots before committing the batch. A failed draw
        # cannot leave half of the readings updated, though the PRNG may
        # already have advanced.
        throw = _token()
        new: list[Reading] = [
            replace(
                self._readings[i],
                value=self._readings[i].die.sample(rng=self._rng),
                origin=Origin(throw, f"{self._owner}/{i}"),
            )
            for i in ids
        ]
        self._readings.update((r.id, r) for r in new)
        return tuple(new)

    reroll = roll
    reroll_active = roll

    def reroll_if(
        self, predicate: Callable[[int], bool], *, times: int = 1
    ) -> tuple[Reading, ...]:
        """Reroll selected outcomes.

        Reroll matching active observations at most the given count.
        """
        times = _nonneg(times, "times")
        if self._stopped:
            raise RuntimeError("attempt has stopped")
        # Only initially eligible dice may enter this reroll process.
        active = [r for r in self.readings if r.status == "active"]
        if any(r.value is None for r in active):
            raise ValueError("roll active dice first")
        for _ in range(times):
            ids = tuple(r.id for r in active if predicate(_int(r.value)))
            if not ids:
                break
            active = list(self.roll(ids))
        return self.readings

    def _change(
        self,
        ids: Iterable[int],
        allowed: Collection[str],
        status: ReadingStatus,
        until: object = None,
        require_reading: bool = False,
    ) -> None:
        """Apply a validated transition.

        Validate the entire transition before updating any observation.
        """
        ids = self._ids(ids, allowed)
        if require_reading and any(
            self._readings[i].value is None for i in ids
        ):
            raise ValueError("action requires previously observed readings")
        self._readings.update(
            {
                i: replace(
                    self._readings[i], status=status, reserved_until=until
                )
                for i in ids
            }
        )

    def freeze(self, ids: Iterable[int]) -> None:
        """Preserve observed values while keeping them in the score."""
        self._change(ids, ("active",), "frozen", require_reading=True)

    def unfreeze(self, ids: Iterable[int]) -> None:
        """Make previously frozen dice eligible for subsequent rolls."""
        self._change(ids, ("frozen",), "active")

    def drop(self, ids: Iterable[int]) -> None:
        """Take selected readings out of the score.

        The dice stay on the table and no population changes. A new
        attempt brings them back.
        """
        self._change(ids, ("active", "frozen"), "dropped")

    def discard(self, ids: Iterable[int]) -> None:
        """Call drop, under its former name.

        Discarding is what happens to a card that goes to a pile.
        """
        warnings.warn(
            "use drop() to take dice out of the score",
            DeprecationWarning,
            stacklevel=2,
        )
        self.drop(ids)

    @overload
    def reserve(
        self,
        ids: Iterable[int],
        until: object = None,
        *,
        keep: Literal["item"] | None = None,
    ) -> None: ...

    @overload
    def reserve(
        self,
        ids: Iterable[int],
        until: object = None,
        *,
        keep: Literal["value"],
    ) -> Note: ...

    def reserve(
        self,
        ids: Iterable[int],
        until: object = None,
        *,
        keep: ReserveKind | None = None,
    ) -> Note | None:
        """Reserve observed dice, or only their numbers.

        With keep="item" the dice are set aside until released. With
        keep="value" the numbers move to a note, and the dice become
        active without a reading, so no number can count twice.
        """
        if not _keeps_value(keep):
            self._change(
                ids,
                ("active", "frozen"),
                "reserved",
                until,
                require_reading=True,
            )
            return None
        ids = self._ids(ids, ("active", "frozen"))
        values: list[int] = []
        origins: list[Origin] = []
        for i in ids:
            r = self._readings[i]
            if r.value is None or r.origin is None:
                raise ValueError(
                    "action requires previously observed readings"
                )
            values.append(r.value)
            origins.append(r.origin)
        note = Note(tuple(values), tuple(origins), until)
        self._notes.append(note)
        self._readings.update(
            (i, Reading(i, self._readings[i].die)) for i in ids
        )
        return note

    @overload
    def release(self, reserved: Iterable[int]) -> None: ...

    @overload
    def release(self, reserved: Note) -> tuple[int, ...]: ...

    def release(
        self, reserved: Iterable[int] | Note
    ) -> tuple[int, ...] | None:
        """Release reserved dice, or the numbers of a note.

        Caller/rule checks reservation condition. Dice rejoin the active
        set; the numbers of a note are returned once, for the caller to
        use.
        """
        if isinstance(reserved, Note):
            return _settle(self._notes, reserved)
        self._change(reserved, ("reserved",), "active")
        return None

    def replace_face(self, die_id: int, index: int, value: int) -> None:
        """Change a die face immutably.

        Modify future die launches without changing past observations.
        """
        (die_id,) = self._ids((die_id,), ("active", "frozen", "reserved"))
        r = self._readings[die_id]
        self._readings[die_id] = replace(
            r, die=r.die.replace_face(index, value)
        )

    def values(self) -> tuple[int, ...]:
        """Retrieve participating observations.

        Return active and frozen values after checking they were rolled.
        """
        values = tuple(
            r.value for r in self.readings if r.status in ("active", "frozen")
        )
        if any(v is None for v in values):
            raise ValueError("participating dice must be rolled first")
        return tuple(_int(v) for v in values)

    def sum(self) -> int:
        """Aggregate all currently participating readings."""
        return sum(self.values())

    def stop(self) -> None:
        """Stop the current attempt.

        Disallow further rolls until a new stage or attempt begins.
        """
        self._stopped = True

    def continue_(self) -> None:
        """Resume the attempt.

        Start/continue a permitted stage; user manages game-specific
        limits.
        """
        self._stopped = False

    def restart(self) -> None:
        """Start a new attempt.

        Begin a new attempt, restoring dropped/frozen dice and clearing
        reads.

        Reserved dice remain reserved; their values are retained until
        release. Notes remain outstanding.
        """
        self._readings = {
            i: (
                r
                if r.status == "reserved"
                else replace(
                    r,
                    value=None,
                    status="active",
                    reserved_until=None,
                    origin=None,
                )
            )
            for i, r in self._readings.items()
        }
        self._stopped = False


@dataclass(frozen=True)
class Item:
    """An immutable population member with local ID and owner token."""

    id: int
    value: int
    owner: str


@dataclass(frozen=True)
class PopulationDraw(Expr[tuple[int, ...]]):
    """Snapshot experiment; no side effects on original population."""

    values: tuple[int, ...]
    n: int
    replace: bool
    randomize: bool

    def _sample(self, rng: RandomSource) -> tuple[int, ...]:
        """Evaluate one realization.

        Sample the snapshot without modifying the source population.
        """
        if self.n == 0:
            return ()
        if self.replace:
            return tuple(rng.choice(self.values) for _ in range(self.n))
        if not self.randomize:
            return self.values[: self.n]
        return tuple(
            self.values[i] for i in rng.sample(range(len(self.values)), self.n)
        )

    def _exact(self, budget: _Budget) -> Masses[tuple[int, ...]]:
        """Evaluate the exact probability mass.

        Enumerate ordered identity selections with exact probabilities.
        """
        if self.n == 0:
            budget.tick()
            return {(): F(1)}
        if self.replace:
            return Die(faces=self.values).repeat(self.n)._exact(budget)
        if not self.randomize:
            budget.tick()
            return {self.values[: self.n]: F(1)}
        # Each ordered sequence of distinct identities has probability
        # 1 / (N * (N - 1) * ... * (N - n + 1)). Repeated labels are
        # combined only when their corresponding values are identical.
        p = F(1)
        for i in range(self.n):
            p /= len(self.values) - i
        out: defaultdict[tuple[int, ...], F] = defaultdict(F)
        # Enumerate identities (not distinct read values), preserving
        # multiplicity.
        for indices in permutations(range(len(self.values)), self.n):
            budget.tick()
            out[tuple(self.values[i] for i in indices)] += p
        return dict(out)


class Population:
    """Manage identified population items.

    Each item is identified; distinct items can have the same numeric
    value.
    """

    def __init__(
        self,
        values: Iterable[int],
        *,
        seed: Seed = None,
        rng: RandomSource | None = None,
    ) -> None:
        """Initialize the instance.

        Validate construction parameters and initialize independent
        state.
        """
        self._rng: RandomSource = _rng(seed, rng)
        # Ownership is independent of the pseudo-random sequence: two
        # populations with the same seed must still have different IDs.
        token = _token()
        self._items: dict[int, Item] = {
            i: Item(i, _int(v), token) for i, v in enumerate(values)
        }
        self._available: list[int] = list(self._items)
        self._status: dict[int, ItemStatus] = {
            i: "available" for i in self._items
        }
        self._reserved_until: dict[int, object] = {}
        self._origins: dict[int, Origin] = {}
        self._notes: list[Note] = []

    @property
    def available(self) -> tuple[Item, ...]:
        """Retrieve available items.

        Return the currently available items in their stored order.
        """
        return tuple(self._items[i] for i in self._available)

    @property
    def notes(self) -> tuple[Note, ...]:
        """Return the reserved values not yet released."""
        return tuple(self._notes)

    def origin(self, item: Item) -> Origin:
        """Return the draw that last took this item out."""
        i = self._validate(item)
        if i not in self._origins:
            raise ValueError("item has not been drawn")
        return self._origins[i]

    def items(self, status: ItemStatus | None = None) -> tuple[Item, ...]:
        """Return items filtered by lifecycle status, if supplied."""
        if status == "available":
            return self.available
        return tuple(
            item
            for i, item in self._items.items()
            if status is None or self._status[i] == status
        )

    def status(self, item: Item) -> ItemStatus:
        """Return the current lifecycle state of a validated item."""
        return self._status[self._validate(item)]

    def _validate(self, item: Item) -> int:
        """Validate population ownership.

        Reject foreign items before looking up their local identifier.
        """
        if not isinstance(item, Item):
            raise TypeError("expected an Item returned by this population")
        if item.id not in self._items or self._items[item.id] != item:
            raise ValueError("item belongs to a different population")
        return item.id

    def _transition(
        self,
        item: Item,
        allowed: Collection[str],
        dest: ItemStatus,
        until: object = None,
        index: int | None = None,
    ) -> None:
        """Move an item between states and maintain its availability.

        An item made available enters at the index, or at the end.
        """
        i = self._validate(item)
        if self._status[i] not in allowed:
            raise ValueError(
                f"item {i} cannot move from {self._status[i]} to {dest}"
            )
        # The available list contains each available identity exactly
        # once; transitions maintain this invariant and clear old tags.
        if self._status[i] == "available":
            self._available.remove(i)
        if dest == "available":
            end = len(self._available)
            self._available.insert(end if index is None else index, i)
        self._status[i] = dest
        self._reserved_until.pop(i, None)
        if dest == "reserved":
            self._reserved_until[i] = until

    @overload
    def reserve(
        self,
        item: Item,
        until: object = None,
        *,
        keep: Literal["item"] | None = None,
    ) -> None: ...

    @overload
    def reserve(
        self, item: Item, until: object = None, *, keep: Literal["value"]
    ) -> Note: ...

    def reserve(
        self,
        item: Item,
        until: object = None,
        *,
        keep: ReserveKind | None = None,
    ) -> Note | None:
        """Reserve a drawn item, or only its number.

        With keep="item" the item is set aside until released. With
        keep="value" the number moves to a note, and the item stays
        drawn, free to be returned or discarded.
        """
        if not _keeps_value(keep):
            self._transition(item, ("drawn",), "reserved", until)
            return None
        i = self._validate(item)
        if self._status[i] != "drawn":
            raise ValueError(f"item {i} is {self._status[i]}, not drawn")
        origin = self._origins[i]
        if any(origin in note.origins for note in self._notes):
            raise ValueError(f"the number of item {i} is already reserved")
        note = Note((item.value,), (origin,), until)
        self._notes.append(note)
        return note

    @overload
    def release(self, reserved: Item) -> None: ...

    @overload
    def release(self, reserved: Note) -> tuple[int, ...]: ...

    def release(self, reserved: Item | Note) -> tuple[int, ...] | None:
        """Return a reserved item to the drawn state, or read a note."""
        if isinstance(reserved, Note):
            return _settle(self._notes, reserved)
        self._transition(reserved, ("reserved",), "drawn")
        return None

    def discard(self, item: Item) -> None:
        """Discard a drawn item without returning it."""
        self._transition(item, ("drawn",), "discarded")

    def remove(self, item: Item) -> None:
        """Remove an eligible item from circulation."""
        self._transition(item, ("available", "drawn", "discarded"), "removed")

    def _place(self, position: Position | None) -> int:
        """Convert a return position to an index of the sequence."""
        raise NotImplementedError

    def return_item(
        self,
        item: Item,
        *,
        position: Position | None = None,
        from_removed: bool = False,
    ) -> None:
        """Return an item, without shuffling.

        In a deck, position is "top", "bottom" or a place counted from
        one at the top. An urn has no order and takes no position.
        """
        self._restore((item,), self._place(position), from_removed)

    def return_items(
        self,
        items: Iterable[Item],
        *,
        position: Position | None = None,
        from_removed: bool = False,
    ) -> None:
        """Return a batch of items, without shuffling.

        Validate the whole batch, then return items in supplied order.
        They enter as one block, the first item nearest the top.
        """
        self._restore(tuple(items), self._place(position), from_removed)

    def _restore(
        self, items: tuple[Item, ...], index: int, from_removed: bool
    ) -> None:
        """Insert a validated batch in the available sequence."""
        ids = [self._validate(item) for item in items]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate item")
        allowed = {"drawn", "discarded"} | (
            {"removed"} if from_removed else set()
        )
        for i in ids:
            if self._status[i] not in allowed:
                raise ValueError(
                    f"item {i} is {self._status[i]} and cannot be returned"
                )
        for offset, item in enumerate(items):
            self._transition(item, allowed, "available", index=index + offset)

    def shuffle(self) -> None:
        """Randomize available item order.

        Randomize available identities using the injected random source.
        """
        self._rng.shuffle(self._available)

    def _take_index(self) -> int:
        """Select the index of the item to be removed next."""
        raise NotImplementedError

    @overload
    def draw(self, n: None = None, *, replace: bool = False) -> Item: ...

    @overload
    def draw(self, n: int, *, replace: bool = False) -> tuple[Item, ...]: ...

    def draw(
        self, n: int | None = None, *, replace: bool = False
    ) -> Item | tuple[Item, ...]:
        """Draw items from the population.

        No n -> one Item; specified n -> tuple of Items (including n=1).

        With replacement, a fresh uniform choice is made for each draw.
        The returned observations do not acquire ownership of the items.
        """
        single = n is None
        n = 1 if n is None else _nonneg(n)
        self._check_draw(n, replace)
        out: list[Item] = []
        draw = _token()
        for _ in range(n):
            if replace:
                # This is an observation, not an item transfer.
                i = self._rng.choice(self._available)
            else:
                index = self._take_index()
                i = self._available.pop(index)
                self._status[i] = "drawn"
                owner = self._items[i].owner
                self._origins[i] = Origin(draw, f"{owner}/{i}")
            out.append(self._items[i])
        if replace and n and isinstance(self, Deck):
            # Return plus mixing; do not imply a separate RETURN is
            # necessary.
            self.shuffle()
        return out[0] if single else tuple(out)

    def _check_draw(self, n: int, replace: bool) -> None:
        """Check population capacity before consuming any items."""
        if n and not self._available:
            raise ValueError("empty population")
        if not replace and n > len(self._available):
            raise ValueError("not enough available items")

    def experiment(
        self, n: int = 1, *, replace: bool = False, randomize: bool = True
    ) -> PopulationDraw:
        """Describe a snapshot experiment.

        Analyze a snapshot assuming random order, unless explicitly
        false.

        For an already known ordered deck use randomize=False with no
        replacement. A deck session's actual draw uses its current
        order; an urn always draws uniformly in its current population.
        """
        n = _nonneg(n)
        self._check_draw(n, replace)
        return PopulationDraw(
            tuple(item.value for item in self.available), n, replace, randomize
        )


class Deck(Population):
    """Model an ordered population.

    Ordered population: call shuffle() before drawing a randomized deck.
    The first available item is the top.
    """

    def _take_index(self) -> int:
        """Select the index of the item to be removed next."""
        return 0

    def _place(self, position: Position | None) -> int:
        """Convert a return position to an index of the sequence.

        Omitting it still means the bottom, as in earlier versions.
        """
        end = len(self._available)
        if position is None:
            warnings.warn(
                'say where to return: position="top", "bottom" or a place',
                DeprecationWarning,
                stacklevel=3,
            )
            return end
        if position == "top":
            return 0
        if position == "bottom":
            return end
        if type(position) is not int or not 1 <= position <= end + 1:
            raise ValueError(
                f'position must be "top", "bottom" or from 1 to {end + 1}'
            )
        return position - 1


class Urn(Population):
    """Model a randomly accessed population.

    Without replacement, choose uniformly among remaining item
    identities.
    """

    def _take_index(self) -> int:
        """Select the index of the item to be removed next."""
        return self._rng.randrange(len(self._available))

    def _place(self, position: Position | None) -> int:
        """Reject a position: an urn keeps no order."""
        if position is not None:
            raise ValueError("an urn has no positions")
        return len(self._available)

    def experiment(
        self, n: int = 1, *, replace: bool = False, randomize: bool = True
    ) -> PopulationDraw:
        """Describe a snapshot experiment.

        Create a snapshot experiment respecting the population rules.
        """
        if not randomize:
            raise ValueError("an urn always draws uniformly")
        return super().experiment(n, replace=replace, randomize=True)
