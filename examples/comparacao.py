"""Compare disclosed bills, stock components and retail sets without FX."""

import csv
from decimal import Decimal as D
from fractions import Fraction
from math import comb
from pathlib import Path

ROOT = Path(__file__).parent
OUT = ROOT.parent / "results"


def read(stem: str) -> list[dict]:
    """Read one archived source table."""
    with (ROOT / (stem + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter=";"))


def save(stem: str, rows: list[dict]) -> None:
    """Use fixed newline and field order for reproducibility."""
    with (OUT / (stem + ".csv")).open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def budgets() -> None:
    """Audit line items and both possible denominators using decimal money."""
    rows = []
    chart = ["id production delivered"]
    for case in read("external-bom"):
        items = {s.split(":")[0]: D(s.split(":")[1])
                 for s in case["items"].split("|")}
        total = D(case["total"])
        prod = sum(items.values())
        if prod != D(case["production"]) or prod + D(case["shipping"] or 0) != total:
            raise AssertionError((case["case"], prod, total))
        price = items[case["scope"]]
        share = 100 * price / prod
        delivered = 100 * price / total if case["shipping"] else None
        row = dict(case=case["case"], currency=case["currency"],
                   scope=case["scope"], unit_cost=prod / int(case["copies"]),
                   line_per_copy=price / int(case["copies"]),
                   production_pct=round(share, 4),
                   delivered_pct=round(delivered, 4) if delivered else "",
                   cut_for_5pct=round(500 / share, 4))
        rows.append(row)
        if delivered:
            chart.append(f"{row['case']} {share:.4f} {delivered:.4f}")
    save("external-shares", rows)
    (OUT / "external-shares.dat").write_text("\n".join(chart)+"\n", encoding="ascii")


def components() -> None:
    """Use quantity breaks for identical products, not number of games."""
    bulk = {r["id"]: {int(k): D(v) for k, v in
                      (p.split(":") for p in r["tiers_usd"].split("|"))}
            for r in read("external-bulk")}

    def cost(model: str, units: int) -> D:
        tiers = bulk[model]
        return tiers[max(k for k in tiers if k <= units)]

    rows = []
    for q in (1, 10, 100, 500, 1000):
        for name in bulk:
            rows.append(dict(quantity=q, item=name, usd=cost(name, q),
                             ratio_d6=round(cost(name, q)/cost("D6", q), 4)))
        for name, spec in (("6TokensBag", {"Token": 6, "Bag": 1}),
                           ("4D6", {"D6": 4}), ("4Binary", {"TwoSides": 4})):
            price = sum(k * cost(i, q*k) for i, k in spec.items())
            rows.append(dict(quantity=q, item=name, usd=price,
                             ratio_d6=round(price/cost("D6", q), 4)))
    save("external-costs", rows)
    trials = []
    for n in (4, 6, 8, 10, 12, 20):
        for target in (2, 3, 4, 5, 6, 7, 8, 10, 12, 14, 16, 20, 24, 30, 100, 1000):
            width = 1
            while n**width < target:
                width += 1
            size = n**width
            kept = size - size % target
            counts = [0]*target
            for x in range(kept):
                counts[x % target] += 1
            if min(counts) != max(counts):
                raise AssertionError((n, target))
            trials.append(dict(source=n, target=target, block=width,
                               reject=Fraction(size-kept, size),
                               expected_rolls=Fraction(width*size, kept)))
    save("uniform-targets", trials)


def themes() -> None:
    """Retail comparison within one supplier and fixed seven-die assortment."""
    options = {r["id"]: r for r in read("external-special")}
    base = D(options["base"]["price"])
    rows = []
    for name in ("base", "potion", "skull", "glass"):
        for key in ("price", "reference"):
            if options[name][key]:
                value = D(options[name][key])
                rows.append(dict(item=name, basis=key, gbp=value,
                                 ratio=value/base, premium=value-base))
    save("theme", rows)
    # Hypothetical toss probabilities; no empirical calibration assumed.
    rows = []
    for n in (4, 6):
        for p in (D("0.4"), D("0.5"), D("0.6")):
            law = [comb(n, k)*p**k*(1-p)**(n-k) for k in range(n+1)]
            if sum(law) != 1:
                raise AssertionError(law)
            for k, mass in enumerate(law):
                rows.append(dict(objects=n, probability=p, successes=k, mass=mass))
    save("binary-sensitivity", rows)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    budgets()
    components()
    themes()
