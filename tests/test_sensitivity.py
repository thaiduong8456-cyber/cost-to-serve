from __future__ import annotations

import copy

import pytest

from costtoserve import engine, metrics, sensitivity


def test_override_does_not_mutate_the_baseline(orders, customers, config):
    before = copy.deepcopy(config)
    assumption = config.assumptions[0]
    moved = config.apply_override(assumption, 1.5)
    assert moved.pools["freight"].cost == pytest.approx(before.pools["freight"].cost * 1.5)
    assert config.pools["freight"].cost == pytest.approx(before.pools["freight"].cost)
    assert config.driver_params == before.driver_params


def test_swapping_a_driver_redistributes_but_never_inflates(orders, customers, config):
    assumption = next(a for a in config.assumptions if a.key == "driver_swap")
    base = engine.run(orders, customers, config)
    swapped = engine.run(orders, customers, config.apply_override(assumption, "units"))
    assert swapped.total_cts == pytest.approx(base.total_cts)
    # the total is fixed, so at least one customer must have moved
    merged = base.customers.merge(
        swapped.customers, on="customer_id", suffixes=("_base", "_swapped")
    )
    assert (merged["cts_picking_base"] - merged["cts_picking_swapped"]).abs().max() > 1.0


def test_zone_factor_moves_who_pays_not_how_much(orders, customers, config):
    from costtoserve.config import Assumption

    assumption = Assumption("zone_factor", "far", "Far zone", 1.0, 2.0, 4.0, "test")
    base = engine.run(orders, customers, config)
    steep = engine.run(orders, customers, config.apply_override(assumption, 4.0))
    assert steep.total_cts == pytest.approx(base.total_cts)
    tail_base = base.customers.set_index("customer_id").loc["TAIL", "cts_freight"]
    tail_steep = steep.customers.set_index("customer_id").loc["TAIL", "cts_freight"]
    assert tail_steep > tail_base


def test_tornado_is_sorted_by_swing_and_non_negative(orders, customers, config):
    rows, base, meta = sensitivity.tornado(orders, customers, config)
    assert len(rows) == len(config.assumptions)
    assert (rows["swing"] >= 0).all()
    assert rows["swing"].is_monotonic_decreasing
    assert meta["name"] == "profit_destroyed"
    assert base == pytest.approx(metrics.profit_destroyed(engine.run(orders, customers, config)))


def test_a_side_equal_to_base_contributes_no_movement(orders, customers, config):
    rows, base, _ = sensitivity.tornado(orders, customers, config)
    account = rows.set_index("label").loc["Account mgmt"]
    assert account["high_kpi"] == pytest.approx(base)   # high == base in the fixture
    assert account["low_kpi"] != pytest.approx(base)


def test_kpi_can_be_repointed(orders, customers, config):
    rows, base, meta = sensitivity.tornado(orders, customers, config, "cts_ratio")
    assert meta["format"] == "percent"
    assert 0.0 < base < 1.0
    assert len(rows) == len(config.assumptions)
