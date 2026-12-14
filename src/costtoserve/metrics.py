"""Views over an allocation result: whale curve, segments, bridge, deciles, KPIs."""

from __future__ import annotations

import numpy as np
import pandas as pd

from costtoserve.engine import CostToServeResult


def whale_curve(result: CostToServeResult) -> pd.DataFrame:
    """Customers ranked by net profit, with cumulative profit as % of the total.

    The curve peaks above 100% whenever loss-making customers exist: the height
    of the peak is the profit the business creates and then gives back.
    """
    df = result.customers.sort_values("net_profit", ascending=False).reset_index(drop=True)
    total = df["net_profit"].sum()
    if total == 0:
        raise ValueError("Total net profit is zero -- the whale curve has no scale.")

    df = df.assign(
        rank=np.arange(1, len(df) + 1),
        cum_net_profit=df["net_profit"].cumsum(),
        cum_revenue=df["revenue"].cumsum(),
    )
    df["pct_customers"] = df["rank"] / len(df)
    df["pct_of_net_profit"] = df["cum_net_profit"] / total
    df["pct_of_revenue"] = df["cum_revenue"] / df["revenue"].sum()
    return df


def whale_peak(curve: pd.DataFrame) -> dict[str, float]:
    """Where the curve tops out, and how much is destroyed after it."""
    peak_idx = int(curve["cum_net_profit"].idxmax())
    peak = curve.loc[peak_idx]
    return {
        "peak_rank": int(peak["rank"]),
        "peak_customers_pct": float(peak["pct_customers"]),
        "peak_revenue_pct": float(peak["pct_of_revenue"]),
        "peak_profit": float(peak["cum_net_profit"]),
        "peak_profit_pct": float(peak["pct_of_net_profit"]),
        "destroyed_after_peak": float(peak["cum_net_profit"] - curve["cum_net_profit"].iloc[-1]),
    }


def segment(result: CostToServeResult) -> pd.DataFrame:
    """2x2 on revenue size and net margin. Returns customers with a `segment` column."""
    seg = result.config.segmentation
    df = result.customers.copy()
    cutoff = df["revenue"].quantile(seg.revenue_quantile)
    big = df["revenue"] >= cutoff
    ok = df["net_margin"] > seg.net_margin_floor

    labels = {
        "high_rev_profitable": "Core",
        "low_rev_profitable": "Grow",
        "high_rev_unprofitable": "Fix",
        "low_rev_unprofitable": "Reprice",
        **seg.labels,
    }
    df["segment"] = np.select(
        [big & ok, ~big & ok, big & ~ok, ~big & ~ok],
        [
            labels["high_rev_profitable"],
            labels["low_rev_profitable"],
            labels["high_rev_unprofitable"],
            labels["low_rev_unprofitable"],
        ],
        default="Unclassified",
    )
    return df


def segment_summary(segmented: pd.DataFrame) -> pd.DataFrame:
    out = (
        segmented.groupby("segment")
        .agg(
            customers=("customer_id", "count"),
            revenue=("revenue", "sum"),
            gross_profit=("gross_profit", "sum"),
            cost_to_serve=("cost_to_serve", "sum"),
            net_profit=("net_profit", "sum"),
        )
        .reset_index()
    )
    out["net_margin"] = out["net_profit"] / out["revenue"]
    out["cts_ratio"] = out["cost_to_serve"] / out["revenue"]
    order = ["Core", "Grow", "Fix", "Reprice"]
    out["_o"] = out["segment"].apply(lambda s: order.index(s) if s in order else 99)
    return out.sort_values("_o").drop(columns="_o").reset_index(drop=True)


def margin_bridge(result: CostToServeResult) -> pd.DataFrame:
    """Revenue -> COGS -> each activity -> net, as a waterfall.

    `kind` is total | decrement | subtotal, which is what the chart needs to know
    whether a bar starts at zero or floats off the running balance.
    """
    rows: list[dict] = [
        {"label": "Revenue", "value": result.revenue, "kind": "total"},
        {"label": "COGS", "value": -float(result.customers["cogs"].sum()), "kind": "decrement"},
        {"label": "Gross profit", "value": result.gross_profit, "kind": "subtotal"},
    ]
    pool_totals = (
        result.customers[result.cost_columns].sum().rename(lambda c: c[len("cts_"):])
    )
    for key, pool in sorted(
        result.config.pools.items(), key=lambda kv: -pool_totals.get(kv[0], 0.0)
    ):
        amount = float(pool_totals.get(key, 0.0))
        if amount == 0.0:
            continue
        rows.append({"label": pool.label, "value": -amount, "kind": "decrement"})
    rows.append({"label": "Customer net profit", "value": result.net_profit, "kind": "subtotal"})
    if abs(result.unallocated) > 0.005:
        rows.append({"label": "Unallocated", "value": -result.unallocated, "kind": "decrement"})
        rows.append(
            {"label": "Operating profit", "value": result.operating_profit, "kind": "subtotal"}
        )

    df = pd.DataFrame(rows)
    running, starts = 0.0, []
    for _, row in df.iterrows():
        if row["kind"] == "decrement":
            starts.append(running + row["value"])
            running += row["value"]
        else:
            starts.append(0.0)
            running = row["value"]
    df["start"] = starts
    df["end"] = np.where(df["kind"] == "decrement", df["start"] - df["value"], df["value"])
    return df


def profit_deciles(result: CostToServeResult, n: int = 10) -> pd.DataFrame:
    """Customers banded into n equal-count groups, best to worst."""
    df = result.customers.sort_values("net_profit", ascending=False).reset_index(drop=True)
    df["decile"] = (np.arange(len(df)) * n // len(df)) + 1
    out = (
        df.groupby("decile")
        .agg(
            customers=("customer_id", "count"),
            revenue=("revenue", "sum"),
            cost_to_serve=("cost_to_serve", "sum"),
            net_profit=("net_profit", "sum"),
        )
        .reset_index()
    )
    out["net_margin"] = out["net_profit"] / out["revenue"]
    return out


# --- KPIs -------------------------------------------------------------------
# Sensitivity needs a single number to swing. Each KPI is a pure function of a
# result so the tornado can be re-pointed by name from the config.

def profit_destroyed(result: CostToServeResult) -> float:
    """Absolute net loss made on loss-making customers."""
    losses = result.customers.loc[result.customers["net_profit"] < 0, "net_profit"]
    return float(-losses.sum())


def pct_customers_unprofitable(result: CostToServeResult) -> float:
    return float((result.customers["net_profit"] < 0).mean())


def pct_revenue_unprofitable(result: CostToServeResult) -> float:
    rev = result.revenue
    bad = result.customers.loc[result.customers["net_profit"] < 0, "revenue"].sum()
    return float(bad / rev) if rev else 0.0


def net_profit(result: CostToServeResult) -> float:
    return result.net_profit


def cts_ratio(result: CostToServeResult) -> float:
    return result.total_cts / result.revenue if result.revenue else 0.0


KPIS = {
    "profit_destroyed": (profit_destroyed, "currency", "Profit destroyed by loss-making customers"),
    "pct_customers_unprofitable": (pct_customers_unprofitable, "percent", "Customers below breakeven"),
    "pct_revenue_unprofitable": (pct_revenue_unprofitable, "percent", "Revenue from loss-making customers"),
    "net_profit": (net_profit, "currency", "Customer net profit"),
    "cts_ratio": (cts_ratio, "percent", "Cost to serve as % of revenue"),
}


def resolve_kpi(name: str):
    try:
        return KPIS[name]
    except KeyError:
        raise KeyError(f"Unknown KPI {name!r}. Available: {sorted(KPIS)}") from None


def headline(result: CostToServeResult) -> dict[str, float]:
    curve = whale_curve(result)
    peak = whale_peak(curve)
    return {
        "revenue": result.revenue,
        "gross_profit": result.gross_profit,
        "gross_margin": result.gross_profit / result.revenue,
        "cost_to_serve": result.total_cts,
        "cts_ratio": cts_ratio(result),
        "net_profit": result.net_profit,
        "net_margin": result.net_profit / result.revenue,
        "profit_destroyed": profit_destroyed(result),
        "pct_customers_unprofitable": pct_customers_unprofitable(result),
        "pct_revenue_unprofitable": pct_revenue_unprofitable(result),
        "customers": float(len(result.customers)),
        **peak,
    }
