"""Factor sum polynomials by matching coefficients from low to high."""
import json
from pathlib import Path
from statistics import median
from time import perf_counter_ns

from examples.extensoes import Law, Pair, dice, law, pairs


def factors(s: Law, n: int, m: int) -> set[Pair]:
    """Try all leading shifts and admissible nonnegative coefficient splits."""
    start = next(i for i, x in enumerate(s) if x)
    found = set()

    def extend(a: list[int], b: list[int], u: int, v: int) -> None:
        i = len(a)
        if i == max(m-u, m-v):
            if sum(a) == sum(b) == n:
                x = tuple(j+u+1 for j, c in enumerate(a) for _ in range(c))
                y = tuple(j+v+1 for j, c in enumerate(b) for _ in range(c))
                if law(x, y, m)[0] == s:
                    found.add((min(x, y), max(x, y)))
            return
        rest = s[start+i] - sum(a[j]*b[i-j] for j in range(1, i))
        if rest < 0:
            return
        for x in range(1 + (n-sum(a) if i < m-u else 0)):
            y, r = divmod(rest - x*b[0], a[0])
            if r == 0 and 0 <= y <= (n-sum(b) if i < m-v else 0):
                extend(a+[x], b+[y], u, v)

    for u in range(max(0, start-m+1), min(m-1, start)+1):
        for x in range(1, n+1):
            y, r = divmod(s[start], x)
            if not r and 1 <= y <= n:
                extend([x], [y], u, start-u)
    return found


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1] / "results"
    data = json.loads((root / "extensoes.json").read_text())
    results = {}
    for key, record in data["bench"].items():
        n, m = map(int, key.split("-"))
        targets = list(map(tuple, record["targets"]))
        reference = {s: set() for s in targets}
        for a, b in pairs(dice(n, m), 2):
            s = law(a, b, m)[0]
            if s in reference:
                reference[s].add((a, b))
        runs = []
        for _ in range(3):
            begin = perf_counter_ns()
            answers = [factors(s, n, m) for s in targets]
            runs.append(perf_counter_ns()-begin)
            assert answers == [reference[s] for s in targets]
        results[key] = dict(batch_ns=runs, median_ms=median(runs)/1e6)
    (root / "fatores.json").write_text(json.dumps(results, indent=2)+"\n")
