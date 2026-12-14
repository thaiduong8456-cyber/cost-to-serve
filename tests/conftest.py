"""A tiny, hand-checkable fixture.

Three customers with deliberately different shapes:

    BIG   one huge order, no support, no returns      -> cheap to serve
    MID   several medium orders                       -> middling
    TAIL  many tiny far-zone orders, calls constantly -> expensive to serve

Small enough that every expected number can be worked out by hand, which is the
point: a costing engine that is only ever tested against 8,000 rows is tested
against nothing.
"""

from __future__ import annotations

import pandas as pd
import pytest

from costtoserve.config import Assumption, Config, Pool, Segmentation


def _order(order_id, customer_id, revenue, cogs, lines, units, kg, zone,
           expedited=False, contacts=0, returned=0):
    return {
        "order_id": order_id,
        "customer_id": customer_id,
        "revenue": revenue,
        "cogs": cogs,
        "order_lines": lines,
        "units": units,
        "weight_kg": kg,
        "delivery_zone": zone,
        "expedited": expedited,
        "support_contacts": contacts,
        "returned_units": returned,
    }


@pytest.fixture
def orders() -> pd.DataFrame:
    rows = [_order("O1", "BIG", 100_000, 85_000, 20, 1_000, 1_000, "metro")]
    rows += [
        _order(f"O{i + 2}", "MID", 10_000, 7_500, 10, 200, 250, "regional", contacts=1)
        for i in range(4)
    ]
    rows += [
        _order(f"T{i}", "TAIL", 500, 300, 2, 10, 15, "far",
               expedited=True, contacts=2, returned=1)
        for i in range(20)
    ]
    return pd.DataFrame(rows)


@pytest.fixture
def customers() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"customer_id": "BIG", "customer_name": "Big Co", "sales_visits": 4,
             "avg_days_overdue": 5.0},
            {"customer_id": "MID", "customer_name": "Mid Co", "sales_visits": 6,
             "avg_days_overdue": 20.0},
            {"customer_id": "TAIL", "customer_name": "Tail Co", "sales_visits": 10,
             "avg_days_overdue": 60.0},
        ]
    )


@pytest.fixture
def config() -> Config:
    # Pools sized so the fixture has a positive company net profit (11,000 on
    # 29,000 gross profit) with exactly one loss-making customer -- the shape the
    # whale curve and the segmentation are supposed to detect.
    pools = {
        "picking": Pool("picking", "Warehouse picking", 8_000, "order_lines", "order"),
        "freight": Pool("freight", "Outbound freight", 5_000, "freight_units", "order"),
        "service": Pool("service", "Customer service", 3_000, "support_contacts", "order"),
        "account_management": Pool(
            "account_management", "Account management", 2_000, "sales_visits", "customer"
        ),
    }
    return Config(
        meta={"entity": "Test Ltd", "period": "FY2026", "currency": "GBP"},
        pools=pools,
        driver_params={
            "freight_units": {
                "zone_factors": {"metro": 1.0, "regional": 1.5, "far": 2.0, "offshore": 3.0}
            }
        },
        segmentation=Segmentation(revenue_quantile=0.5, net_margin_floor=0.0, labels={}),
        assumptions=[
            Assumption("pool_cost", "freight", "Freight pool", 0.5, 1.0, 1.5, "test"),
            Assumption("driver_swap", "picking", "Picking driver", "units", "order_lines",
                       "orders", "test"),
            Assumption("attributable_share", "account_management", "Account mgmt",
                       0.0, 1.0, 1.0, "test"),
        ],
        kpi="profit_destroyed",
    )
