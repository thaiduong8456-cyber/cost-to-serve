"""Activity driver registry.

A driver turns a row of transactional data into a *quantity of cause*. The
engine never asks for a rate -- it divides the pool by the total quantity, so
the model reconciles to the ledger by construction.

Each driver declares the level of the ABC cost hierarchy it sits at:

    order    -- the cost is caused by a transaction (picking, freight, service)
    customer -- the cost is caused by the relationship existing at all
                (account management, credit exposure). Customer-sustaining
                costs must NOT be pushed down to order level; doing so makes
                a large order look expensive for no operational reason.
"""

from __future__ import annotations

from typing import Callable, Literal

import pandas as pd

Level = Literal["order", "customer"]
DriverFn = Callable[[pd.DataFrame, dict], pd.Series]


def _ones(df: pd.DataFrame, params: dict) -> pd.Series:
    return pd.Series(1.0, index=df.index)


def _col(name: str) -> DriverFn:
    def fn(df: pd.DataFrame, params: dict) -> pd.Series:
        return df[name].astype(float)

    return fn


def _freight_units(df: pd.DataFrame, params: dict) -> pd.Series:
    """Chargeable weight: kg scaled by distance band.

    Weight alone is not the driver -- a 10 kg parcel to an offshore depot costs
    multiples of the same parcel across town. The zone factors are the analyst's
    judgement and are deliberately exposed to the sensitivity run.
    """
    factors = params.get("zone_factors", {})
    missing = sorted(set(df["delivery_zone"].unique()) - set(factors))
    if missing:
        raise KeyError(f"No zone factor configured for delivery zone(s): {missing}")
    return df["weight_kg"].astype(float) * df["delivery_zone"].map(factors).astype(float)


def _collections_exposure(df: pd.DataFrame, params: dict) -> pd.Series:
    """Revenue-days of overdue credit -- the thing collections actually chases."""
    return df["revenue"].astype(float) * df["avg_days_overdue"].astype(float) / 365.0


REGISTRY: dict[str, tuple[Level, DriverFn]] = {
    # order level
    "orders": ("order", _ones),
    "order_lines": ("order", _col("order_lines")),
    "units": ("order", _col("units")),
    "freight_units": ("order", _freight_units),
    "expedited_orders": ("order", _col("expedited")),
    "support_contacts": ("order", _col("support_contacts")),
    "returned_units": ("order", _col("returned_units")),
    # customer level
    "sales_visits": ("customer", _col("sales_visits")),
    "collections_exposure": ("customer", _collections_exposure),
}


def resolve(name: str) -> tuple[Level, DriverFn]:
    try:
        return REGISTRY[name]
    except KeyError:
        raise KeyError(
            f"Unknown driver {name!r}. Known drivers: {sorted(REGISTRY)}"
        ) from None
