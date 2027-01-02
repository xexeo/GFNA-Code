"""Synthesize ordered outcome tables for a shared physical randomizer.

Run from the root with python -m examples.inverse_design.
All decisions use integers or fractions. USD units are ten-thousandths.
"""

import csv
from collections import Counter
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction as F
from itertools import accumulate, combinations_with_replacement, product
from pathlib import Path

type Counts = tuple[int, ...]
type Profile = dict[str, Counts]
type Row = dict[str, str | int | F]

HERE = Path(__file__).resolve().parent
SIZES = (3, 4, 6, 8, 10, 12, 20)
LOTS = (1, 10, 100, 500, 1000)


def histogram(values: list[int]) -> Counts:
    """Count outcomes in ascending order."""
    counts = Counter(values)
    return tuple(counts[i] for i in sorted(counts))


def targets() -> dict[str, Profile]:
    """Enumerate rule fragments without fitting any game parameters."""
    risk: Profile = {}
    for a, d in product(range(1, 4), range(1, 3)):
        losses = []
        for dice in product(range(6), repeat=a + d):
            left = sorted(dice[:a], reverse=True)
            right = sorted(dice[a:], reverse=True)
            losses.append(sum(x > y for x, y in zip(left, right)))
        risk[f"{a}v{d}"] = histogram(losses)
    blades: Profile = {}
    for n in range(1, 7):
        results = []
        for roll in product(range(1, 7), repeat=n):
            high = max(roll)
            results.append(
                3 if roll.count(6) >= 2 else 2 if high == 6 else int(high >= 4)
            )
        blades[str(n)] = histogram(results)
    moves = {}
    for bonus in range(-2, 4):
        scores = [x + y + bonus for x, y in product(range(1, 7), repeat=2)]
        moves[str(bonus)] = histogram(
            [int(s >= 7) + int(s >= 10) for s in scores]
        )
    pairs = list(product(range(1, 21), repeat=2))
    d20 = {
        "low": histogram([min(p) for p in pairs]),
        "plain": (1,) * 20,
        "high": histogram([max(p) for p in pairs]),
    }
    return {
        "Risk": risk,
        "Blades": blades,
        "Moves": moves,
        "D20": d20,
        "Brief": {"combat": (1, 4, 5, 8, 2)},
    }


def prefix(v: Counts) -> Counts:
    """Return all internal cumulative counts."""
    return tuple(accumulate(v))[:-1]


def masses(v: Counts, cuts: Counts) -> Counts:
    """Decode a strictly increasing list of bin boundaries."""
    edges = (0, *cuts, len(v))
    return tuple(sum(v[i:j]) for i, j in zip(edges, edges[1:]))


def discrepancy(t: Counts, q: Counts) -> F:
    """Measure the largest absolute error across ordered thresholds."""
    if len(t) != len(q):
        raise ValueError("Mismatched support")
    return max(
        abs(F(i, sum(t)) - F(j, sum(q)))
        for i, j in zip(prefix(t), prefix(q), strict=True)
    )


@dataclass(frozen=True)
class Fit:
    """Store optimal error and the two extremal feasible cut vectors."""

    error: F
    early: Counts
    late: Counts


def fit(t: Counts, v: Counts) -> Fit:
    """Solve a bottleneck monotone assignment by integer binary search."""
    if min(t + v) < 1 or len(v) < len(t) or len(t) < 2:
        raise ValueError("Need positive counts and enough bins")
    total = sum(v) * sum(t)
    goals = tuple(x * sum(v) for x in prefix(t))
    grid = tuple(x * sum(t) for x in prefix(v))

    def scan(bound: int, reverse: bool = False) -> Counts:
        """Choose the first feasible boundary in traversal order."""
        i, step = (len(grid) - 1, -1) if reverse else (0, 1)
        cuts = []
        for goal in reversed(goals) if reverse else goals:
            while 0 <= i < len(grid) and abs(grid[i] - goal) > bound:
                i += step
            if not 0 <= i < len(grid):
                return ()
            cuts.append(i + 1)
            i += step
        return tuple(reversed(cuts)) if reverse else tuple(cuts)

    lo, hi = -1, total
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if scan(mid):
            hi = mid
        else:
            lo = mid
    return Fit(F(hi, total), scan(hi), scan(hi, True))


@dataclass(frozen=True)
class Device:
    """Describe outcome bins, stock identifiers and printed items."""

    name: str
    family: str
    bins: Counts
    items: tuple[str, ...]


def catalog() -> list[Device]:
    """Use fixed conventions so each returned cut vector is executable."""
    devices = [Device(f"D{n}", "single", (1,) * n, (f"D{n}",)) for n in SIZES]
    for a, b in combinations_with_replacement(SIZES, 2):
        items = (f"D{a}", f"D{b}")
        sums = histogram([x + y for x, y in product(range(a), range(b))])
        devices.append(Device(f"S{a}x{b}", "sum", sums, items))
        devices.append(Device(f"I{a}x{b}", "index", (1,) * (a * b), items))
    for n in range(2, 37):
        for cap, item in [
            (18, "PokerDeck"),
            (32, "MiniDeck"),
            (36, "MicroDeck"),
        ]:
            if n <= cap:
                devices.append(Device(f"{item}{n}", "deck", (1,) * n, (item,)))
        devices.append(
            Device(f"W{n}", "wheel", (1,) * n, ("SpinnerMat", "Spinner"))
        )
    return devices


def prices(lot: int) -> dict[str, dict[int, int]]:
    """Read archived item tiers and printed per-game sheet prices."""
    table: dict[str, dict[int, int]] = {}
    for source in ("stock", "printed"):
        with (HERE / f"tgc-{source}.csv").open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                amounts = {
                    int(k[4:]): int(Decimal(x) * 10000)
                    for k, x in row.items()
                    if k.startswith("usd_")
                }
                table[row["id"]] = {
                    qty: amounts[
                        max(
                            i
                            for i in amounts
                            if i <= (qty if source == "stock" else 1) * lot
                        )
                    ]
                    for qty in (1, 2)
                }
    return table


def cost(device: Device, table: dict[str, dict[int, int]]) -> int:
    """Charge for both stock dice even for sequential indexed reads."""
    return sum(n * table[item][n] for item, n in Counter(device.items).items())


def encode(v: Counts) -> str:
    """Write counts or cuts as a space-delimited integer sequence."""
    return " ".join(map(str, v))


def write(folder: Path, name: str, rows: list[Row]) -> None:
    """Export exact data with stable newline and column order."""
    with (folder / f"{name}.csv").open("w", encoding="utf-8", newline="") as f:
        out = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(rows)


def conquest(kernel: Profile, size: int = 20) -> dict[tuple[int, int], F]:
    """Solve a maximum-dice fight until the attacker or defender runs out."""
    win = {(a, 0): F(1) for a in range(1, size + 1)}
    win.update({(0, d): F(0) for d in range(1, size + 1)})
    for a, d in product(range(1, size + 1), repeat=2):
        counts = kernel[f"{min(3, a)}v{min(2, d)}"]
        k = min(a, d, 2)
        win[a, d] = sum(
            (
                F(n, sum(counts)) * win[a - k + i, d - i]
                for i, n in enumerate(counts)
            ),
            F(0),
        )
    return {key: v for key, v in win.items() if min(key) > 0}


def run(folder: Path) -> None:
    """Evaluate shared and context-specific designs and battle outcomes."""
    folder.mkdir(parents=True, exist_ok=True)
    devices = catalog()
    tables = {lot: prices(lot) for lot in LOTS}
    designs: list[Row] = []
    summary: list[Row] = []
    battles: list[Row] = []
    front: list[Row] = []
    for game, profile in targets().items():
        fits: dict[str, dict[str, Fit]] = {}
        for device in devices:
            v = device.bins
            results = {}
            for key, t in profile.items():
                if len(v) < len(t):
                    continue
                sol = fit(t, v)
                results[key] = sol
                q = masses(v, sol.early)
                assert discrepancy(t, q) == sol.error
                assert discrepancy(t, masses(v, sol.late)) == sol.error
                designs.append(
                    dict(
                        game=game,
                        context=key,
                        device=device.name,
                        target=encode(t),
                        bins=len(v),
                        early=encode(sol.early),
                        late=encode(sol.late),
                        realized=encode(q),
                        error=sol.error,
                    )
                )
            fits[device.name] = results
        if game == "Risk":
            battles = battle_test(profile, devices, fits)
        for lot, table in tables.items():
            for mode in ("simple", "all", "flat"):
                pool = [
                    dev
                    for dev in devices
                    if mode == "all"
                    or (mode == "simple" and dev.family in ("single", "sum"))
                    or (mode == "flat" and dev.family in ("deck", "wheel"))
                ]
                pool.sort(
                    key=lambda dev: (
                        cost(dev, table),
                        max(
                            (s.error for s in fits[dev.name].values()),
                            default=F(2),
                        ),
                        dev.name,
                    )
                )
                best = F(2)
                for dev in pool:
                    rows = fits[dev.name]
                    if len(rows) != len(profile):
                        continue
                    err = max(s.error for s in rows.values())
                    if err < best:
                        best = err
                        front.append(
                            dict(
                                game=game,
                                lot=lot,
                                mode=mode,
                                device=dev.name,
                                units=cost(dev, table),
                                error=err,
                            )
                        )
                for eps in (F(0), F(1, 100), F(1, 40), F(1, 20)):

                    def pick(keys: list[str]) -> Device | None:
                        """Find the cheapest device supporting every key."""
                        return next(
                            (
                                dev
                                for dev in pool
                                if all(
                                    k in fits[dev.name]
                                    and fits[dev.name][k].error <= eps
                                    for k in keys
                                )
                            ),
                            None,
                        )

                    shared = pick(list(profile))
                    singles = [pick([k]) for k in profile]
                    bound = max(
                        (cost(d, table) for d in singles if d), default=0
                    )
                    summary.append(
                        dict(
                            game=game,
                            lot=lot,
                            mode=mode,
                            tolerance=eps,
                            device=shared.name if shared else "-",
                            units=cost(shared, table) if shared else "-",
                            lower=bound if all(singles) else "-",
                        )
                    )
    write(folder, "designs", designs)
    write(folder, "decisions", summary)
    write(folder, "battles", battles)
    write(folder, "frontier", front)


def battle_test(
    profile: Profile, devices: list[Device], fits: dict[str, dict[str, Fit]]
) -> list[Row]:
    """Evaluate two deterministic tie policies on 400 initial states."""
    reference = conquest(profile)
    rows: list[Row] = []
    for dev in devices:
        row = fits[dev.name]
        if len(row) != len(profile):
            continue
        for tie in ("early", "late"):
            counts = {
                k: masses(dev.bins, getattr(s, tie)) for k, s in row.items()
            }
            win = conquest(counts)
            gaps = {k: win[k] - p for k, p in reference.items()}
            worst = max(gaps, key=lambda k: abs(gaps[k]))
            rows.append(
                dict(
                    device=dev.name,
                    tie=tie,
                    local=max(s.error for s in row.values()),
                    a=worst[0],
                    d=worst[1],
                    delta=gaps[worst],
                    mae=sum(map(abs, gaps.values()), F(0)) / len(gaps),
                    equal10=win[10, 10],
                    reference10=reference[10, 10],
                    flips=sum(
                        (win[k] - F(1, 2)) * (p - F(1, 2)) < 0
                        for k, p in reference.items()
                    ),
                )
            )
    return rows


if __name__ == "__main__":
    run(Path("results/inverse_design"))
