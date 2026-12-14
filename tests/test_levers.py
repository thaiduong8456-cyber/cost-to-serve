"""Lever sizing has to be conservative: the failure mode is overselling a fix."""

from __future__ import annotations

import pytest

from costtoserve import engine, levers


@pytest.fixture
def order_costs(orders, customers, config):
    result = engine.run(orders, customers, config)
    return levers.order_level_costs(orders, result, config)


def test_customer_level_pools_are_excluded(order_costs, config):
    """Consolidating orders does not reduce account management, so it must not
    appear in a lever that an order-profile change is supposed to pull."""
    pools = levers.order_level_pools(config)
    assert "account_management" not in pools
    assert "account_management" not in order_costs.columns
    assert set(pools) == {"picking", "freight", "service"}


def test_order_level_cost_ties_to_the_pools_it_covers(order_costs, config):
    expected = sum(config.pools[p].attributable_cost for p in levers.order_level_pools(config))
    assert order_costs["order_cost_to_serve"].sum() == pytest.approx(expected, abs=0.01)


def test_contribution_is_gross_profit_less_order_level_cost(order_costs):
    delta = order_costs["contribution"] - (
        order_costs["gross_profit"] - order_costs["order_cost_to_serve"]
    )
    assert delta.abs().max() < 1e-9


def test_lever_sizing_shares_sum_to_one(order_costs, config):
    sizing = levers.lever_sizing(order_costs, config)
    assert sizing["share"].sum() == pytest.approx(1.0)
    assert sizing["total"].is_monotonic_decreasing
    assert sizing["per_order"].min() > 0


def test_mov_sweep_shrinks_the_book_monotonically(order_costs):
    mov = levers.minimum_order_value(order_costs, thresholds=(0, 100, 400, 1_000, 200_000))
    assert mov["orders_kept_pct"].is_monotonic_decreasing
    assert mov["revenue_kept_pct"].is_monotonic_decreasing
    assert mov["revenue_forgone"].is_monotonic_increasing
    # a zero threshold keeps everything
    assert mov["orders_kept_pct"].iloc[0] == pytest.approx(1.0)
    assert mov["contribution_removed"].iloc[0] == pytest.approx(0.0)


def test_contribution_removed_turns_negative_past_breakeven(order_costs):
    """Raising the threshold far enough cuts profitable orders too. The column is
    signed so that shows up instead of reading as an ever-growing saving."""
    mov = levers.minimum_order_value(order_costs, thresholds=(100, 200_000))
    assert mov["contribution_removed"].iloc[-1] < 0
    assert not mov["contribution_removed"].is_monotonic_increasing


def test_mov_reports_what_it_sheds_not_only_what_it_saves(order_costs):
    """The column that stops an MOV being oversold."""
    mov = levers.minimum_order_value(order_costs, thresholds=(1_000_000,))
    row = mov.iloc[0]
    assert row["orders_kept_pct"] == 0.0
    assert row["revenue_forgone"] == pytest.approx(order_costs["revenue"].sum())
    assert row["contribution_removed"] == pytest.approx(-order_costs["contribution"].sum())
    assert row["contribution_after"] == 0.0


def test_empty_slice_is_refused(order_costs, config):
    with pytest.raises(ValueError, match="nothing to size"):
        levers.lever_sizing(order_costs.iloc[0:0], config)


def test_headline_matches_the_frame(order_costs):
    head = levers.headline(order_costs)
    assert head["orders"] == len(order_costs)
    assert head["contribution"] == pytest.approx(order_costs["contribution"].sum())
    assert 0.0 <= head["pct_orders_below_water"] <= 1.0
