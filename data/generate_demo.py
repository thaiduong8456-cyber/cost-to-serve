#!/usr/bin/env python3
"""Generate a demo transaction set for the cost-to-serve engine.

This is synthetic data, and the README says so. It is built from behavioural
archetypes rather than noise, because the point of the demo is to reproduce the
finding that makes cost-to-serve worth doing at all:

    gross margin ranks customers close to the reverse of their real profit.

The long tail buys at list price (best gross margin in the book) in tiny,
frequent, far-flung, expedited, heavily-returned orders. The national accounts
buy at a punishing discount (worst gross margin) on pallets, to a city depot,
and never call. Any P&L that stops at gross margin gets this exactly backwards.

Usage:
    python3 data/generate_demo.py --out data --seed 20261213
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

# archetype -> behavioural parameters. Ranges are (low, high), sampled uniformly
# per customer, then per-order variation is applied on top.
ARCHETYPES: dict[str, dict] = {
    "National account": dict(
        n=8, orders=(110, 180), lines=(18, 40), units_per_line=(20, 40),
        price=(11, 16), gross_margin=(0.14, 0.19), kg_per_unit=(0.9, 1.5),
        zones={"metro": 0.55, "regional": 0.40, "far": 0.05, "offshore": 0.0},
        contacts_per_order=(0.02, 0.08), return_rate=(0.001, 0.006),
        expedite_rate=(0.01, 0.04), visits=(22, 38), overdue=(4, 12),
        channel="EDI",
    ),
    "Regional distributor": dict(
        n=24, orders=(60, 120), lines=(8, 20), units_per_line=(15, 40),
        price=(14, 20), gross_margin=(0.22, 0.28), kg_per_unit=(1.0, 1.7),
        zones={"metro": 0.20, "regional": 0.65, "far": 0.14, "offshore": 0.01},
        contacts_per_order=(0.08, 0.22), return_rate=(0.006, 0.015),
        expedite_rate=(0.03, 0.09), visits=(9, 18), overdue=(10, 22),
        channel="EDI",
    ),
    "OEM direct": dict(
        n=20, orders=(30, 70), lines=(4, 10), units_per_line=(20, 60),
        price=(16, 24), gross_margin=(0.25, 0.32), kg_per_unit=(1.2, 2.0),
        zones={"metro": 0.35, "regional": 0.45, "far": 0.18, "offshore": 0.02},
        contacts_per_order=(0.25, 0.60), return_rate=(0.010, 0.022),
        expedite_rate=(0.06, 0.15), visits=(6, 14), overdue=(12, 26),
        channel="Sales desk",
    ),
    "Project reseller": dict(
        n=28, orders=(15, 45), lines=(6, 14), units_per_line=(5, 20),
        price=(20, 30), gross_margin=(0.28, 0.36), kg_per_unit=(1.4, 2.4),
        zones={"metro": 0.15, "regional": 0.35, "far": 0.42, "offshore": 0.08},
        contacts_per_order=(0.6, 1.3), return_rate=(0.025, 0.055),
        expedite_rate=(0.18, 0.38), visits=(4, 10), overdue=(22, 50),
        channel="Sales desk",
    ),
    "Long-tail trade": dict(
        n=60, orders=(20, 60), lines=(2, 5), units_per_line=(2, 8),
        price=(26, 38), gross_margin=(0.33, 0.42), kg_per_unit=(1.1, 2.0),
        zones={"metro": 0.10, "regional": 0.22, "far": 0.52, "offshore": 0.16},
        contacts_per_order=(0.7, 1.5), return_rate=(0.035, 0.080),
        expedite_rate=(0.12, 0.30), visits=(2, 6), overdue=(28, 65),
        channel="Web",
    ),
}

PREFIX = [
    "Northgate", "Calder", "Pennine", "Westvale", "Harrow", "Brightwell", "Kestrel",
    "Ashcombe", "Dunmore", "Falkirk", "Grimsby", "Holbeck", "Ironside", "Jarrow",
    "Kielder", "Langdale", "Mersey", "Newbold", "Ossett", "Padstow", "Quayside",
    "Rothwell", "Saltaire", "Thornbury", "Ulverston", "Verity", "Wychwood", "Yarrow",
    "Beaumont", "Clitheroe", "Denby", "Eastwick", "Fairburn", "Garforth", "Hepworth",
]
SUFFIX = [
    "Engineering", "Components", "Industrial", "Fasteners", "Supplies", "Hydraulics",
    "Bearings", "Fabrications", "Controls", "Motion", "Pneumatics", "Tooling",
]
REGIONS = ["North", "Midlands", "South East", "South West", "Scotland", "Wales"]
MANAGERS = ["A. Okafor", "R. Lindqvist", "M. Dasgupta", "T. Whelan", "J. Moreau", "House account"]


def _u(rng: np.random.Generator, bounds: tuple[float, float], size=None):
    return rng.uniform(bounds[0], bounds[1], size)


def generate(seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)

    names: set[str] = set()
    def unique_name() -> str:
        while True:
            name = f"{rng.choice(PREFIX)} {rng.choice(SUFFIX)}"
            if name not in names:
                names.add(name)
                return name

    customer_rows, order_rows = [], []
    cid = 0

    for archetype, p in ARCHETYPES.items():
        for _ in range(p["n"]):
            cid += 1
            customer_id = f"C{cid:04d}"

            # Per-customer behaviour, drawn once and held for the year.
            n_orders = int(round(_u(rng, p["orders"])))
            mean_lines = _u(rng, p["lines"])
            mean_units = _u(rng, p["units_per_line"])
            unit_price = _u(rng, p["price"])
            gm = _u(rng, p["gross_margin"])
            kg_per_unit = _u(rng, p["kg_per_unit"])
            contacts_rate = _u(rng, p["contacts_per_order"])
            return_rate = _u(rng, p["return_rate"])
            expedite_rate = _u(rng, p["expedite_rate"])

            zones = list(p["zones"])
            zone_p = np.array([p["zones"][z] for z in zones], dtype=float)
            zone_p = zone_p / zone_p.sum()

            customer_rows.append(
                {
                    "customer_id": customer_id,
                    "customer_name": unique_name(),
                    "archetype": archetype,
                    "region": str(rng.choice(REGIONS)),
                    "account_manager": str(rng.choice(MANAGERS)),
                    "sales_visits": int(round(_u(rng, p["visits"]))),
                    "avg_days_overdue": round(float(_u(rng, p["overdue"])), 1),
                }
            )

            # Order dates spread over the year with a mild Q4 lift.
            day_weights = 1.0 + 0.35 * np.sin(np.linspace(0, np.pi, 365)) ** 2
            days = rng.choice(365, size=n_orders, p=day_weights / day_weights.sum())
            dates = pd.Timestamp("2026-01-01") + pd.to_timedelta(days, unit="D")

            for k in range(n_orders):
                lines = max(1, int(rng.poisson(mean_lines)))
                units = max(lines, int(rng.poisson(mean_units * lines)))
                # Price realisation wobbles order to order (promotions, mix).
                price = unit_price * rng.normal(1.0, 0.06)
                revenue = units * max(price, 0.5)
                order_gm = np.clip(gm * rng.normal(1.0, 0.08), 0.02, 0.75)
                order_rows.append(
                    {
                        "order_id": f"SO{len(order_rows) + 100001}",
                        "customer_id": customer_id,
                        "order_date": dates[k].date().isoformat(),
                        "channel": p["channel"],
                        "order_lines": lines,
                        "units": units,
                        "revenue": round(revenue, 2),
                        "cogs": round(revenue * (1 - order_gm), 2),
                        "weight_kg": round(units * kg_per_unit * rng.normal(1.0, 0.10), 2),
                        "delivery_zone": str(rng.choice(zones, p=zone_p)),
                        "expedited": bool(rng.random() < expedite_rate),
                        "support_contacts": int(rng.poisson(contacts_rate)),
                        "returned_units": int(rng.binomial(units, return_rate)),
                    }
                )

    orders = pd.DataFrame(order_rows)
    orders["weight_kg"] = orders["weight_kg"].clip(lower=0.1)
    return orders, pd.DataFrame(customer_rows)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", default="data", type=Path)
    ap.add_argument("--seed", default=20261213, type=int)
    args = ap.parse_args()

    orders, customers = generate(args.seed)
    args.out.mkdir(parents=True, exist_ok=True)
    orders.to_csv(args.out / "orders.csv", index=False)
    customers.to_csv(args.out / "customers.csv", index=False)

    print(f"{len(customers):,} customers, {len(orders):,} orders")
    print(f"revenue {orders['revenue'].sum():,.0f}  "
          f"gross margin {1 - orders['cogs'].sum() / orders['revenue'].sum():.1%}")
    print(f"written to {args.out.resolve()}")


if __name__ == "__main__":
    main()
