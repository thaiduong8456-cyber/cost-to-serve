"""The engine's job is to be arithmetically unimpeachable. These are the checks
that would catch a silent allocation bug in a client deliverable."""

from __future__ import annotations

import pandas as pd
import pytest

from costtoserve import engine
from costtoserve.config import Pool


def test_every_pool_reconciles_to_the_ledger(orders, customers, config):
    result = engine.run(orders, customers, config)
    for key, pool in config.pools.items():
        allocated = result.customers[f"cts_{key}"].sum()
        assert allocated == pytest.approx(pool.cost, abs=0.01)
    assert result.total_cts == pytest.approx(config.total_pool_cost(), abs=0.01)


def test_rates_are_derived_not_assumed(orders, customers, config):
    result = engine.run(orders, customers, config)
    picking = result.rates.set_index("pool").loc["picking"]
    assert picking["driver_quantity"] == orders["order_lines"].sum()
    assert picking["rate"] == pytest.approx(8_000 / orders["order_lines"].sum())


def test_customer_level_pool_ignores_order_count(orders, customers, config):
    """Account management follows visits, not orders.

    TAIL places 20 orders and BIG places 1, but TAIL has 10 visits to BIG's 4,
    so the ratio of allocated account management must be exactly 10:4.
    """
    result = engine.run(orders, customers, config).customers.set_index("customer_id")
    assert result.loc["TAIL", "cts_account_management"] == pytest.approx(
        result.loc["BIG", "cts_account_management"] * 10 / 4
    )


def test_freight_respects_the_zone_factor(orders, customers, config):
    result = engine.run(orders, customers, config)
    rate = result.rates.set_index("pool").loc["freight", "rate"]
    tail = result.customers.set_index("customer_id").loc["TAIL"]
    expected_units = 20 * 15 * 2.0  # 20 orders x 15 kg x the 'far' factor
    assert tail["cts_freight"] == pytest.approx(rate * expected_units)


def test_net_profit_is_gross_profit_less_cost_to_serve(orders, customers, config):
    c = engine.run(orders, customers, config).customers
    assert (c["net_profit"] - (c["gross_profit"] - c["cost_to_serve"])).abs().max() < 1e-9


def test_unallocated_share_is_held_back_not_spread(orders, customers, config):
    config.pools["account_management"] = Pool(
        "account_management", "Account management", 2_000, "sales_visits", "customer",
        attributable_share=0.4,
    )
    result = engine.run(orders, customers, config)
    assert result.customers["cts_account_management"].sum() == pytest.approx(800)
    assert result.unallocated == pytest.approx(1_200)
    # the held-back 1,200 must not reappear inside another pool
    assert result.total_cts == pytest.approx(config.total_pool_cost() - 1_200, abs=0.01)
    assert result.operating_profit == pytest.approx(result.net_profit - 1_200)


def test_orders_from_an_unknown_customer_are_refused(orders, customers, config):
    rogue = pd.concat([orders, pd.DataFrame([dict(orders.iloc[0], order_id="X1",
                                                  customer_id="GHOST")])])
    with pytest.raises(ValueError, match="customer master"):
        engine.run(rogue, customers, config)


def test_a_driver_with_no_quantity_is_refused(orders, customers, config):
    orders = orders.assign(support_contacts=0)
    with pytest.raises(ValueError, match="zero-quantity driver|total quantity"):
        engine.run(orders, customers, config)


def test_missing_columns_are_named(orders, customers, config):
    with pytest.raises(ValueError, match="weight_kg"):
        engine.run(orders.drop(columns=["weight_kg"]), customers, config)


def test_a_customer_level_pool_cannot_be_configured_at_order_level():
    with pytest.raises(ValueError, match="customer-sustaining"):
        Pool("x", "X", 1.0, "sales_visits", "order")


def test_cogs_factor_moves_gross_profit_only(orders, customers, config):
    base = engine.run(orders, customers, config)
    config.cogs_factor = 1.10
    bumped = engine.run(orders, customers, config)
    assert bumped.total_cts == pytest.approx(base.total_cts)
    assert bumped.gross_profit < base.gross_profit


def test_the_fixture_has_the_shape_the_tests_assume(orders, customers, config):
    """Guards the fixture itself: hand-computed figures, so a change that quietly
    breaks the shape (one loss-maker, positive company profit) fails loudly here
    rather than confusing a downstream assertion."""
    c = engine.run(orders, customers, config).customers.set_index("customer_id")
    assert c["revenue"].sum() == pytest.approx(150_000)
    assert c["gross_profit"].sum() == pytest.approx(29_000)
    assert c["net_profit"].sum() == pytest.approx(11_000)
    assert c.loc["BIG", "net_profit"] == pytest.approx(11_387.1, abs=1.0)
    assert c.loc["MID", "net_profit"] == pytest.approx(3_508.1, abs=1.0)
    assert c.loc["TAIL", "net_profit"] == pytest.approx(-3_895.2, abs=1.0)
