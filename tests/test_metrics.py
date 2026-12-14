from __future__ import annotations

import pytest

from costtoserve import engine, metrics


@pytest.fixture
def result(orders, customers, config):
    return engine.run(orders, customers, config)


def test_whale_curve_ends_at_one_hundred_percent(result):
    curve = metrics.whale_curve(result)
    assert curve["pct_of_net_profit"].iloc[-1] == pytest.approx(1.0)
    assert curve["pct_customers"].iloc[-1] == pytest.approx(1.0)
    assert curve["cum_net_profit"].iloc[-1] == pytest.approx(result.net_profit)


def test_whale_curve_is_ranked_best_to_worst(result):
    curve = metrics.whale_curve(result)
    assert curve["net_profit"].is_monotonic_decreasing


def test_peak_exceeds_total_when_a_customer_loses_money(result):
    curve = metrics.whale_curve(result)
    peak = metrics.whale_peak(curve)
    assert (curve["net_profit"] < 0).any(), "fixture must contain a loss-maker"
    assert peak["peak_profit_pct"] > 1.0
    assert peak["destroyed_after_peak"] == pytest.approx(
        metrics.profit_destroyed(result)
    )


def test_bridge_subtotals_tie_to_the_result(result):
    bridge = metrics.margin_bridge(result)
    by_label = bridge.set_index("label")["value"]
    assert by_label["Revenue"] == pytest.approx(result.revenue)
    assert by_label["Gross profit"] == pytest.approx(result.gross_profit)
    assert by_label["Customer net profit"] == pytest.approx(result.net_profit)
    decrements = bridge.loc[bridge["kind"] == "decrement", "value"]
    assert -decrements.sum() == pytest.approx(
        result.customers["cogs"].sum() + result.total_cts
    )


def test_bridge_running_balance_lands_on_net_profit(result):
    bridge = metrics.margin_bridge(result)
    assert bridge["end"].iloc[-1] == pytest.approx(result.net_profit)


def test_every_customer_gets_a_segment(result):
    segmented = metrics.segment(result)
    assert segmented["segment"].isin({"Core", "Grow", "Fix", "Reprice"}).all()
    summary = metrics.segment_summary(segmented)
    assert summary["customers"].sum() == len(result.customers)
    assert summary["net_profit"].sum() == pytest.approx(result.net_profit)


def test_deciles_partition_the_customer_base(result):
    deciles = metrics.profit_deciles(result, n=3)
    assert deciles["customers"].sum() == len(result.customers)
    assert deciles["net_profit"].sum() == pytest.approx(result.net_profit)
    assert deciles["net_profit"].is_monotonic_decreasing


def test_profit_destroyed_counts_only_losses(result):
    losses = result.customers.loc[result.customers["net_profit"] < 0, "net_profit"]
    assert metrics.profit_destroyed(result) == pytest.approx(-losses.sum())
    assert metrics.profit_destroyed(result) >= 0


def test_kpi_registry_is_callable_and_named(result):
    for name in metrics.KPIS:
        fn, fmt, label = metrics.resolve_kpi(name)
        assert isinstance(fn(result), float)
        assert fmt in {"currency", "percent"}
        assert label
    with pytest.raises(KeyError):
        metrics.resolve_kpi("not_a_kpi")
