"""Persistent draw prototype and finite trace oracle. Use trusted identities."""

import sqlite3
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
from itertools import permutations, product
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier


class Table:
    """One SQLite file per game. The caller supplies a prepared deck."""

    def __init__(self, path: Path, deck: tuple[int, ...]) -> None:
        self.path = path
        with sqlite3.connect(path) as db:
            db.execute("CREATE TABLE deck(pos INTEGER PRIMARY KEY, card INT)")
            db.execute("CREATE TABLE log(player TEXT, token TEXT, action TEXT,"
                       "card INT, PRIMARY KEY(player,token))")
            db.executemany("INSERT INTO deck VALUES (?, ?)", enumerate(deck))
        db.close()

    def draw(self, player: str, token: str, action: str = "draw") -> int | None:
        """Serialize check, removal and durable response, including exhaustion."""
        if player not in ("A", "B"):
            raise PermissionError(player)
        db = sqlite3.connect(self.path, timeout=15)
        try:
            with db:
                db.execute("BEGIN IMMEDIATE")
                old = db.execute("SELECT action,card FROM log WHERE player=? "
                                 "AND token=?", (player, token)).fetchone()
                if old:
                    if old[0] != action:
                        raise ValueError("conflicting key")
                    return old[1]
                if action != "draw":
                    raise ValueError("unknown action")
                row = db.execute("SELECT pos,card FROM deck ORDER BY pos "
                                 "LIMIT 1").fetchone()
                card = row[1] if row else None
                if row:
                    db.execute("DELETE FROM deck WHERE pos=?", (row[0],))
                db.execute("INSERT INTO log VALUES (?,?,?,?)",
                           (player, token, action, card))
                return card
        finally:
            db.close()

    def view(self, viewer: str) -> list[tuple[str, int | None]]:
        """The public history shows successful owners, never others' faces."""
        with sqlite3.connect(self.path) as db:
            rows = db.execute("SELECT player, CASE WHEN player=? THEN card END "
                              "FROM log WHERE card IS NOT NULL ORDER BY rowid",
                              (viewer,)).fetchall()
        db.close()
        return rows


def check(condition: bool) -> None:
    """Keep checks active even in optimized Python."""
    if not condition:
        raise AssertionError("trace mismatch")


def schedules(root: Path) -> None:
    """Exercise every ordering of two duplicated requests plus a fresh one."""
    orders = sorted(set(permutations(("A0", "A0", "B0", "B0", "A1"))))
    total = 0
    for deck, order in product(permutations(range(3)), orders):
        table = Table(root / f"s{total}.db", deck)
        keys = []
        for request in order:
            if request not in keys:
                keys.append(request)
            check(table.draw(*request) == deck[keys.index(request)])
            for who in ("A", "B", "public"):
                expected = [(key[0], deck[i] if key[0] == who else None)
                            for i, key in enumerate(keys)]
                check(table.view(who) == expected)
        try:
            table.draw("A", "0", "discard")
        except ValueError:
            pass
        else:
            raise AssertionError("key reuse")
        total += 1
    print("schedules, requests, views", total, total * 5, total * 15)


def races(root: Path) -> None:
    """Start two real workers at a barrier and check both serial outcomes."""
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(100):
            table = Table(root / f"r{i}.db", (7,))
            barrier = Barrier(2, timeout=10)

            def request(player: str) -> int | None:
                barrier.wait()
                return table.draw(player, "0")

            players = "AB" if i < 50 else "AA"
            result = list(pool.map(request, players))
            check(result in ([7, None], [None, 7]) if i < 50 else result == [7, 7])
            check(len(table.view("public")) == 1)
            check([table.draw(p, "0") for p in players] == result)
    print("races separate, duplicate", 50, 50)


def traces(n: int) -> None:
    """Compute exact total variation for a private alternating draw history."""
    for t in range(1, n + 1):
        for who in ("A", "B", "public", "all"):
            owners = ("AB" * t)[:t]
            visible = [i for i, p in enumerate(owners) if who in (p, "all")]
            laws = []
            for space in (permutations(range(n), t), product(range(n), repeat=t)):
                counts = Counter(tuple(x[i] for i in visible) for x in space)
                total = counts.total()
                laws.append({k: Fraction(v, total)
                             for k, v in counts.items()})
            a, b = laws
            tv = sum(abs(a.get(k, 0) - b.get(k, 0)) for k in a | b) / 2
            expected = Fraction(1)
            for i in range(len(visible)):
                expected *= Fraction(n - i, n)
            check(tv == 1 - expected)
            print(n, t, who, tv)


if __name__ == "__main__":
    for size in range(2, 7):
        traces(size)
    with TemporaryDirectory() as tmp:
        schedules(Path(tmp))
        races(Path(tmp))
