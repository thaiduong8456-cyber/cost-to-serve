"""The allocation engine.

Two-stage activity-based costing:

    stage 1   P&L  ->  activity cost pools        (given, in config)
    stage 2   pool ->  cost object, via a driver  (computed here)

Driver rate = attributable pool cost / total driver quantity. Because the rate
is derived rather than assumed, every pound of attributable pool cost lands on
exactly one customer and the model reconciles to the ledger. The engine asserts
that reconciliation rather than trusting it.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from costtoserve import drivers
from costtoserve.config import Config

RECONCILIATION_TOLERANCE = 0.01  # currency units, absolute

ORDER_COLUMNS = {
    "order_id",
    "customer_id",
    "revenue",
    "cogs",
    "order_lines",
    "units",
    "weight_kg",
    "delivery_zone",
    "expedited",
    "support_contacts",
    "returned_units",
}
CUSTOMER_COLUMNS = {"customer_id", "customer_name", "sales_visits", "avg_days_overdue"}


@dataclass
class CostToServeResult:
    """Everything downstream reporting needs, and nothing it doesn't."""

    customers: pd.DataFrame          # one row per customer, full P&L
    rates: pd.DataFrame              # derived driver rates -- a deliverable in itself
    pool_summary: pd.DataFrame       # pool, attributable, unallocated
    config: Config
    cost_columns: list[str] = field(default_factory=list)

    @property
    def currency(self) -> str:
        return self.config.currency

    @property
    def revenue(self) -> float:
        return float(self.customers["revenue"].sum())

    @property
    def gross_profit(self) -> float:
        return float(self.customers["gross_profit"].sum())

    @property
    def total_cts(self) -> float:
        return float(self.customers["cost_to_serve"].sum())

    @property
    def unallocated(self) -> float:
        return float(self.pool_summary["unallocated"].sum())

    @property
    def net_profit(self) -> float:
        """Net of attributable cost only -- unallocated pools sit below this line."""
        return float(self.customers["net_profit"].sum())

    @property
    def operating_profit(self) -> float:
        return self.net_profit - self.unallocated


def _require_columns(df: pd.DataFrame, needed: set[str], what: str) -> None:
    missing = sorted(needed - set(df.columns))
    if missing:
        raise ValueError(f"{what} is missing required column(s): {missing}")


def _build_customer_frame(orders: pd.DataFrame, customers: pd.DataFrame) -> pd.DataFrame:
    agg = (
        orders.groupby("customer_id")
        .agg(
            revenue=("revenue", "sum"),
            cogs=("cogs", "sum"),
            orders=("order_id", "count"),
            order_lines=("order_lines", "sum"),
            units=("units", "sum"),
            weight_kg=("weight_kg", "sum"),
            support_contacts=("support_contacts", "sum"),
            returned_units=("returned_units", "sum"),
            expedited_orders=("expedited", "sum"),
        )
        .reset_index()
    )
    frame = customers.merge(agg, on="customer_id", how="inner", validate="one_to_one")
    orphans = set(orders["customer_id"]) - set(customers["customer_id"])
    if orphans:
        raise ValueError(
            f"{len(orphans)} customer_id(s) appear in orders but not in the customer "
            f"master, e.g. {sorted(orphans)[:5]}. Allocating their cost would silently "
            f"drop it; fix the master data first."
        )
    return frame


def _allocate_pool(
    pool, qty: pd.Series, index: pd.Index, label: str
) -> tuple[pd.Series, float]:
    total_qty = float(qty.sum())
    if total_qty <= 0:
        raise ValueError(
            f"Pool {pool.key!r} uses driver {pool.driver!r} whose total quantity is "
            f"{total_qty}. A zero-quantity driver cannot carry {label}; either the "
            f"driver column is empty or the wrong driver is configured."
        )
    rate = pool.attributable_cost / total_qty
    return qty * rate, rate


def run(orders: pd.DataFrame, customers: pd.DataFrame, config: Config) -> CostToServeResult:
    """Allocate every attributable pool down to the customer and build the P&L."""
    _require_columns(orders, ORDER_COLUMNS, "orders")
    _require_columns(customers, CUSTOMER_COLUMNS, "customers")

    orders = orders.copy()
    orders["expedited"] = orders["expedited"].astype(int)

    cust = _build_customer_frame(orders, customers).set_index("customer_id")
    cust["cogs"] = cust["cogs"] * config.cogs_factor
    cust["gross_profit"] = cust["revenue"] - cust["cogs"]

    order_customer = orders.set_index("order_id")["customer_id"]

    rate_rows: list[dict] = []
    pool_rows: list[dict] = []
    cost_columns: list[str] = []

    for key, pool in config.pools.items():
        column = f"cts_{key}"
        cost_columns.append(column)
        level, driver_fn = drivers.resolve(pool.driver)
        params = config.driver_params.get(pool.driver, {})

        if pool.attributable_share == 0.0:
            cust[column] = 0.0
            rate = 0.0
            total_qty = 0.0
        elif level == "order":
            qty = driver_fn(orders.set_index("order_id"), params)
            allocated, rate = _allocate_pool(pool, qty, orders.index, pool.label)
            cust[column] = (
                allocated.groupby(order_customer).sum().reindex(cust.index).fillna(0.0)
            )
            total_qty = float(qty.sum())
        else:
            qty = driver_fn(cust, params)
            allocated, rate = _allocate_pool(pool, qty, cust.index, pool.label)
            cust[column] = allocated
            total_qty = float(qty.sum())

        allocated_total = float(cust[column].sum())
        drift = allocated_total - pool.attributable_cost
        if abs(drift) > RECONCILIATION_TOLERANCE:
            raise AssertionError(
                f"Pool {key!r} failed reconciliation: allocated {allocated_total:,.2f} "
                f"vs attributable {pool.attributable_cost:,.2f} (drift {drift:,.2f}). "
                f"The model must tie to the ledger."
            )

        rate_rows.append(
            {
                "pool": key,
                "activity": pool.label,
                "level": level,
                "driver": pool.driver,
                "driver_quantity": total_qty,
                "attributable_cost": pool.attributable_cost,
                "rate": rate,
            }
        )
        pool_rows.append(
            {
                "pool": key,
                "activity": pool.label,
                "cost": pool.cost,
                "attributable": pool.attributable_cost,
                "unallocated": pool.unallocated_cost,
            }
        )

    cust["cost_to_serve"] = cust[cost_columns].sum(axis=1)
    cust["net_profit"] = cust["gross_profit"] - cust["cost_to_serve"]
    cust["gross_margin"] = np.where(
        cust["revenue"] > 0, cust["gross_profit"] / cust["revenue"], np.nan
    )
    cust["net_margin"] = np.where(
        cust["revenue"] > 0, cust["net_profit"] / cust["revenue"], np.nan
    )
    cust["cts_ratio"] = np.where(
        cust["revenue"] > 0, cust["cost_to_serve"] / cust["revenue"], np.nan
    )
    cust["revenue_per_order"] = np.where(
        cust["orders"] > 0, cust["revenue"] / cust["orders"], np.nan
    )

    return CostToServeResult(
        customers=cust.sort_values("net_profit", ascending=False).reset_index(),
        rates=pd.DataFrame(rate_rows),
        pool_summary=pd.DataFrame(pool_rows),
        config=config,
        cost_columns=cost_columns,
    )
