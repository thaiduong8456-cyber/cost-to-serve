"""From diagnosis to levers.

Knowing which customers lose money is half a deliverable. The other half is
which operational change is worth what, and that needs the cost broken down at
the level the change acts on -- the order.

Two views, both restricted to order-level pools, because those are the only
costs an order-profile change can touch. Customer-sustaining cost (account
management, credit) does not move when orders are consolidated, and quietly
including it is how a lever gets oversold.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from costtoserve import drivers, metrics
from costtoserve.config import Config
from costtoserve.engine import CostToServeResult

DEFAULT_THRESHOLDS = (100, 150, 200, 250, 300, 400, 500, 750, 1000)


def order_level_costs(
    orders: pd.DataFrame, result: CostToServeResult, config: Config
) -> pd.DataFrame:
    """Per-order cost by pool, at the baseline derived rates, plus contribution."""
    frame = orders.copy()
    frame["expedited"] = frame["expedited"].astype(int)
    frame = frame.set_index("order_id")
    rates = result.rates.set_index("pool")

    pools = order_level_pools(config)
    for key in pools:
        pool = config.pools[key]
        _, driver_fn = drivers.resolve(pool.driver)
        params = config.driver_params.get(pool.driver, {})
        frame[key] = driver_fn(frame, params) * rates.loc[key, "rate"]

    frame["order_cost_to_serve"] = frame[pools].sum(axis=1)
    frame["gross_profit"] = frame["revenue"] - frame["cogs"] * config.cogs_factor
    frame["contribution"] = frame["gross_profit"] - frame["order_cost_to_serve"]

    segments = metrics.segment(result)[["customer_id", "segment"]]
    return frame.join(segments.set_index("customer_id"), on="customer_id")


def order_level_pools(config: Config) -> list[str]:
    """The pools an order-profile change can actually touch."""
    return [
        key for key, pool in config.pools.items()
        if drivers.resolve(pool.driver)[0] == "order"
    ]


def lever_sizing(order_costs: pd.DataFrame, config: Config) -> pd.DataFrame:
    """What each activity is worth, per order and in total, for this slice."""
    pools = order_level_pools(config)
    n = len(order_costs)
    if n == 0:
        raise ValueError("No orders in this slice -- nothing to size.")
    totals = order_costs[pools].sum()
    out = pd.DataFrame(
        {
            "pool": pools,
            "activity": [config.pools[p].label for p in pools],
            "driver": [config.pools[p].driver for p in pools],
            "total": totals.values,
            "per_order": (totals / n).values,
        }
    )
    out["share"] = out["total"] / out["total"].sum()
    return out.sort_values("total", ascending=False).reset_index(drop=True)


def minimum_order_value(
    order_costs: pd.DataFrame, thresholds=DEFAULT_THRESHOLDS
) -> pd.DataFrame:
    """Sweep a minimum order value over this slice.

    Reports what each threshold keeps as well as what it removes: an MOV that
    fixes the contribution by shedding a third of the revenue is not a fix, and
    a table that only shows the saving hides that.

    `contribution_removed` is signed on purpose. It is positive while the
    threshold is only cutting loss-making orders and turns negative once it
    starts cutting profitable ones -- which is the point at which an MOV stops
    being a fix and becomes a revenue decision. A column called "saving" would
    hide the sign change, so this one is not called that.
    """
    rows = []
    total_revenue = order_costs["revenue"].sum()
    for threshold in thresholds:
        kept = order_costs[order_costs["revenue"] >= threshold]
        dropped = order_costs[order_costs["revenue"] < threshold]
        rows.append(
            {
                "threshold": float(threshold),
                "orders_kept_pct": len(kept) / len(order_costs),
                "revenue_kept_pct": (
                    kept["revenue"].sum() / total_revenue if total_revenue else np.nan
                ),
                "contribution_removed": -dropped["contribution"].sum(),
                "revenue_forgone": dropped["revenue"].sum(),
                "contribution_after": kept["contribution"].sum(),
            }
        )
    return pd.DataFrame(rows)


def headline(order_costs: pd.DataFrame) -> dict[str, float]:
    n = len(order_costs)
    return {
        "orders": float(n),
        "revenue_per_order": float(order_costs["revenue"].mean()),
        "gross_profit_per_order": float(order_costs["gross_profit"].mean()),
        "cost_per_order": float(order_costs["order_cost_to_serve"].mean()),
        "contribution_per_order": float(order_costs["contribution"].mean()),
        "pct_orders_below_water": float((order_costs["contribution"] < 0).mean()),
        "contribution": float(order_costs["contribution"].sum()),
    }
