"""Stateful operational layer. All IDs are local to a pool/population.

Session mutators validate their preconditions before changing component state.
The PRNG is injectable/reproducible; it is not a source of physical randomness.
"""
from __future__ import annotations
from dataclasses import dataclass, replace
from fractions import Fraction as F
from collections import defaultdict
from itertools import permutations
from typing import Callable
import uuid
from .core import (Die, Expr, Constant, _Budget, _nonneg, _rng, _int)


@dataclass(frozen=True)
class Reading:
    id: int
    die: Die
    value: int | None = None
    status: str = "active"
    reserved_until: object = None


class DicePool:
    """Identified dice; frozen values contribute to score, discarded ones don't."""
    def __init__(self, n=None, *, sides=6, dice=None, seed=None, rng=None):
        if (n is None) == (dice is None):
            raise ValueError("specify n or dice")
        defs = tuple(Die(sides) for _ in range(_nonneg(n))) if dice is None else tuple(dice)
        if not all(isinstance(d, Die) for d in defs):
            raise TypeError("dice must be Die instances")
        self._readings = {i: Reading(i,d) for i,d in enumerate(defs)}
        self._rng = _rng(seed, rng)
        self._stopped = False

    @property
    def readings(self):
        return tuple(self._readings.values())

    def _ids(self, ids, allowed=None):
        ids = tuple(ids)
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate die identifier")
        for i in ids:
            if type(i) is not int or i not in self._readings:
                raise ValueError(f"unknown die ID {i!r}")
            if allowed is not None and self._readings[i].status not in allowed:
                raise ValueError(f"die {i} has status {self._readings[i].status}")
        return ids

    def select(self, predicate: Callable[[Reading], bool], *, statuses=("active",)):
        return tuple(r.id for r in self.readings if r.status in statuses and predicate(r))

    def choose(self, k, predicate=lambda r: True, *, policy, statuses=("active",)):
        """Policy receives eligible snapshots and k; must return distinct eligible IDs."""
        k = _nonneg(k, "k")
        eligible = tuple(r for r in self.readings if r.status in statuses and predicate(r))
        if len(eligible) < k:
            raise ValueError("not enough eligible dice")
        ids = self._ids(policy(eligible, k), statuses)
        if len(ids) != k or not set(ids) <= {r.id for r in eligible}:
            raise ValueError("policy chose an inadmissible selection")
        return ids

    def roll(self, ids=None):
        if self._stopped:
            raise RuntimeError("attempt has stopped")
        ids = self._ids(self.select(lambda r: True) if ids is None else ids, ("active",))
        new = [replace(self._readings[i],
                       value=self._readings[i].die.sample(rng=self._rng)) for i in ids]
        self._readings.update((r.id, r) for r in new)
        return tuple(new)

    reroll = roll
    reroll_active = roll

    def reroll_if(self, predicate, *, times=1):
        times = _nonneg(times, "times")
        if self._stopped:
            raise RuntimeError("attempt has stopped")
        # Only initially eligible dice may enter this reroll process.
        active = [r for r in self.readings if r.status == "active"]
        if any(r.value is None for r in active):
            raise ValueError("roll active dice first")
        for _ in range(times):
            ids = tuple(r.id for r in active if predicate(r.value))
            if not ids:
                break
            active = list(self.roll(ids))
        return self.readings

    def _change(self, ids, allowed, status, until=None, require_reading=False):
        ids = self._ids(ids, allowed)
        if require_reading and any(self._readings[i].value is None for i in ids):
            raise ValueError("action requires previously observed readings")
        self._readings.update({i: replace(self._readings[i], status=status,
                                         reserved_until=until) for i in ids})

    def freeze(self, ids):
        self._change(ids, ("active",), "frozen", require_reading=True)

    def unfreeze(self, ids):
        self._change(ids, ("frozen",), "active")

    def discard(self, ids):
        self._change(ids, ("active", "frozen"), "discarded")

    def reserve(self, ids, until=None):
        self._change(ids, ("active", "frozen"), "reserved", until,
                     require_reading=True)

    def release(self, ids):
        """Caller/rule checks reservation condition; release rejoins active set."""
        self._change(ids, ("reserved",), "active")

    def replace_face(self, die_id, index, value):
        (die_id,) = self._ids((die_id,), ("active", "frozen", "reserved"))
        r = self._readings[die_id]
        self._readings[die_id] = replace(r, die=r.die.replace_face(index,value))

    def values(self):
        values = tuple(r.value for r in self.readings if r.status in ("active","frozen"))
        if any(v is None for v in values):
            raise ValueError("participating dice must be rolled first")
        return values

    def sum(self):
        return sum(self.values())

    def stop(self):
        self._stopped = True

    def continue_(self):
        """Start/continue a permitted stage; user manages game-specific limits."""
        self._stopped = False

    def restart(self):
        """Begin a new attempt, restoring discarded/frozen dice and clearing reads.

        Reserved dice remain reserved; their values are retained until release.
        """
        self._readings = {i: (r if r.status == "reserved" else
                              replace(r, value=None, status="active", reserved_until=None))
                          for i,r in self._readings.items()}
        self._stopped = False


@dataclass(frozen=True)
class Item:
    id: int
    value: int
    owner: str


@dataclass(frozen=True)
class PopulationDraw(Expr):
    """Snapshot experiment; no side effects on original population."""
    values: tuple[int,...]
    n: int
    replace: bool
    randomize: bool

    def _sample(self, rng):
        if self.n == 0:
            return ()
        if self.replace:
            return tuple(rng.choice(self.values) for _ in range(self.n))
        if not self.randomize:
            return self.values[:self.n]
        return tuple(self.values[i] for i in rng.sample(range(len(self.values)), self.n))

    def _exact(self, budget: _Budget):
        if self.n == 0:
            budget.tick()
            return {(): F(1)}
        if self.replace:
            return Die(faces=self.values).repeat(self.n)._exact(budget)
        if not self.randomize:
            budget.tick()
            return {self.values[:self.n]: F(1)}
        p = F(1)
        for i in range(self.n):
            p /= len(self.values)-i
        out = defaultdict(F)
        # Enumerate identities (not distinct read values), preserving multiplicity.
        for indices in permutations(range(len(self.values)), self.n):
            budget.tick()
            out[tuple(self.values[i] for i in indices)] += p
        return dict(out)


class Population:
    """Each item is identified; distinct items can have the same numeric value."""
    def __init__(self, values, *, seed=None, rng=None):
        self._rng = _rng(seed, rng)
        token = uuid.uuid4().hex
        self._items = {i: Item(i, _int(v), token) for i,v in enumerate(values)}
        self._available = list(self._items)
        self._status = {i: "available" for i in self._items}
        self._reserved_until = {}

    @property
    def available(self):
        return tuple(self._items[i] for i in self._available)

    def items(self, status=None):
        if status == "available":
            return self.available
        return tuple(item for i,item in self._items.items()
                     if status is None or self._status[i] == status)

    def status(self, item):
        return self._status[self._validate(item)]

    def _validate(self, item):
        if not isinstance(item, Item):
            raise TypeError("expected an Item returned by this population")
        if item.id not in self._items or self._items[item.id] != item:
            raise ValueError("item belongs to a different population")
        return item.id

    def _transition(self, item, allowed, dest, until=None):
        i = self._validate(item)
        if self._status[i] not in allowed:
            raise ValueError(f"item {i} cannot move from {self._status[i]} to {dest}")
        if self._status[i] == "available":
            self._available.remove(i)
        if dest == "available":
            self._available.append(i)
        self._status[i] = dest
        self._reserved_until.pop(i, None)
        if dest == "reserved":
            self._reserved_until[i] = until

    def reserve(self, item, until=None):
        self._transition(item, ("drawn",), "reserved", until)

    def release(self, item):
        self._transition(item, ("reserved",), "drawn")

    def discard(self, item):
        self._transition(item, ("drawn",), "discarded")

    def remove(self, item):
        self._transition(item, ("available","drawn","discarded"), "removed")

    def return_item(self, item, *, from_removed=False):
        allowed = ("drawn","discarded","removed") if from_removed else ("drawn","discarded")
        self._transition(item, allowed, "available")

    def return_items(self, items, *, from_removed=False):
        items = tuple(items)
        ids = [self._validate(item) for item in items]
        if len(set(ids)) != len(ids):
            raise ValueError("duplicate item")
        allowed = {"drawn","discarded"} | ({"removed"} if from_removed else set())
        if any(self._status[i] not in allowed for i in ids):
            raise ValueError("at least one item cannot be returned")
        for item in items:
            self.return_item(item, from_removed=from_removed)

    def shuffle(self):
        self._rng.shuffle(self._available)

    def _take_index(self):
        raise NotImplementedError

    def draw(self, n=None, *, replace=False):
        """No n -> one Item; specified n -> tuple of Items (including n=1).

        With replacement, a fresh uniform choice is made for each draw. The
        returned observations do not acquire ownership of the items.
        """
        single = n is None
        n = 1 if single else _nonneg(n)
        self._check_draw(n, replace)
        out = []
        for _ in range(n):
            if replace:
                i = self._rng.choice(self._available)
            else:
                index = self._take_index()
                i = self._available.pop(index)
                self._status[i] = "drawn"
            out.append(self._items[i])
        if replace and n and isinstance(self, Deck):
            # Return plus mixing; do not imply a separate RETURN is necessary.
            self.shuffle()
        return out[0] if single else tuple(out)

    def _check_draw(self, n, replace):
        if n and not self._available:
            raise ValueError("empty population")
        if not replace and n > len(self._available):
            raise ValueError("not enough available items")

    def experiment(self, n=1, *, replace=False, randomize=True):
        """Analyze a snapshot assuming random order, unless explicitly false.

        For an already known ordered deck use randomize=False with no replacement.
        A deck session's actual draw uses its current order; an urn always draws
        uniformly in its current population.
        """
        n = _nonneg(n)
        self._check_draw(n, replace)
        return PopulationDraw(tuple(item.value for item in self.available),
                              n, replace, randomize)


class Deck(Population):
    """Ordered population: call shuffle() before drawing a randomized deck."""
    def _take_index(self):
        return 0


class Urn(Population):
    """Without replacement, choose uniformly among remaining item identities."""
    def _take_index(self):
        return self._rng.randrange(len(self._available))

    def experiment(self, n=1, *, replace=False, randomize=True):
        if not randomize:
            raise ValueError("an urn always draws uniformly")
        return super().experiment(n, replace=replace, randomize=True)
