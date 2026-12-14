"""Command line interface.

    cts summary   headline P&L, segments and the gross-vs-net rank check
    cts rates     the derived driver rates
    cts tornado   one-way sensitivity on every configured assumption
    cts export    customer-level P&L to CSV
    cts report    the self-contained HTML report
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from costtoserve import engine, levers, metrics, report, sensitivity
from costtoserve.config import load_config
from costtoserve.fmt import compact, money, number, pct

DEFAULTS = {
    "orders": "data/orders.csv",
    "customers": "data/customers.csv",
    "config": "config/baseline.toml",
}


def _load(args) -> tuple[pd.DataFrame, pd.DataFrame, object]:
    for label, path in (("orders", args.orders), ("customers", args.customers),
                        ("config", args.config)):
        if not Path(path).exists():
            raise SystemExit(
                f"error: {label} file not found at {path!r}.\n"
                f"       Generate the demo data first:\n"
                f"           python3 data/generate_demo.py --out data"
            )
    orders = pd.read_csv(args.orders)
    customers = pd.read_csv(args.customers)
    return orders, customers, load_config(args.config)


def _result(args):
    orders, customers, cfg = _load(args)
    return orders, customers, cfg, engine.run(orders, customers, cfg)


def cmd_summary(args) -> int:
    _, _, cfg, result = _result(args)
    cur = result.currency
    head = metrics.headline(result)
    rank_corr = result.customers["gross_margin"].corr(
        result.customers["net_margin"], method="spearman"
    )

    print(f"{cfg.meta.get('entity', 'Entity')} · {cfg.meta.get('period', '')}")
    print("-" * 64)
    rows = [
        ("Revenue", money(head["revenue"], cur)),
        ("Gross profit", f"{money(head['gross_profit'], cur)}  ({pct(head['gross_margin'])})"),
        ("Cost to serve", f"{money(head['cost_to_serve'], cur)}  ({pct(head['cts_ratio'])} of revenue)"),
        ("Customer net profit", f"{money(head['net_profit'], cur)}  ({pct(head['net_margin'])})"),
        ("Unallocated pool cost", money(result.unallocated, cur)),
        ("", ""),
        ("Customers", number(head["customers"])),
        ("Below breakeven", f"{pct(head['pct_customers_unprofitable'], 0)} of customers, "
                            f"{pct(head['pct_revenue_unprofitable'], 0)} of revenue"),
        ("Profit destroyed", money(head["profit_destroyed"], cur)),
        ("Whale curve peak", f"{pct(head['peak_profit_pct'], 0)} of net profit at customer "
                             f"{int(head['peak_rank'])} ({pct(head['peak_customers_pct'], 0)} of base)"),
        ("Gross vs net margin", f"{rank_corr:+.2f} Spearman rank correlation"),
    ]
    for label, value in rows:
        print(f"{label:<24}{value}" if label else "")

    print("\nSegments")
    print("-" * 64)
    seg = metrics.segment_summary(metrics.segment(result))
    out = seg.assign(
        revenue=seg["revenue"].map(lambda v: compact(v, cur)),
        net_profit=seg["net_profit"].map(lambda v: compact(v, cur)),
        net_margin=seg["net_margin"].map(pct),
        cts_ratio=seg["cts_ratio"].map(pct),
    )[["segment", "customers", "revenue", "net_profit", "net_margin", "cts_ratio"]]
    print(out.to_string(index=False))
    return 0


def cmd_rates(args) -> int:
    _, _, _, result = _result(args)
    cur = result.currency
    rates = result.rates.assign(
        driver_quantity=lambda d: d["driver_quantity"].map(lambda v: number(v)),
        attributable_cost=lambda d: d["attributable_cost"].map(lambda v: compact(v, cur)),
        rate=lambda d: d["rate"].map(lambda v: money(v, cur, 2)),
    )
    print(rates[["activity", "level", "driver", "driver_quantity",
                 "attributable_cost", "rate"]].to_string(index=False))
    return 0


def cmd_tornado(args) -> int:
    orders, customers, cfg, _ = _result(args)
    rows, base, meta = sensitivity.tornado(orders, customers, cfg, args.kpi)
    cur = cfg.currency
    fmt = (lambda v: pct(v, 1)) if meta["format"] == "percent" else (lambda v: compact(v, cur))
    print(f"KPI: {meta['label']}   base case {fmt(base)}")
    print("-" * 96)
    out = rows.assign(
        low_kpi=rows["low_kpi"].map(fmt),
        high_kpi=rows["high_kpi"].map(fmt),
        swing=rows["swing"].map(fmt),
    )[["label", "base_input", "low_input", "high_input", "low_kpi", "high_kpi", "swing"]]
    print(out.to_string(index=False))
    print("\nSorted by swing: the top row is the first thing worth measuring properly.")
    return 0


def cmd_levers(args) -> int:
    orders, _, cfg, result = _result(args)
    cur = result.currency
    order_costs = levers.order_level_costs(orders, result, cfg)
    if args.segment:
        order_costs = order_costs[order_costs["segment"] == args.segment]
        if order_costs.empty:
            raise SystemExit(f"error: no customers in segment {args.segment!r}")

    head = levers.headline(order_costs)
    scope = args.segment or "whole book"
    print(f"Order-level levers \u00b7 {scope} \u00b7 {int(head['orders']):,} orders")
    print("-" * 78)
    print(f"  revenue per order        {money(head['revenue_per_order'], cur, 2)}")
    print(f"  gross profit per order   {money(head['gross_profit_per_order'], cur, 2)}")
    print(f"  order-level cost         {money(head['cost_per_order'], cur, 2)}")
    print(f"  contribution per order   {money(head['contribution_per_order'], cur, 2)}"
          f"   ({pct(head['pct_orders_below_water'], 0)} of orders below water)")

    sizing = levers.lever_sizing(order_costs, cfg)
    print("\nWhat each activity is worth here")
    print(sizing.assign(
        total=sizing["total"].map(lambda v: money(v, cur)),
        per_order=sizing["per_order"].map(lambda v: money(v, cur, 2)),
        share=sizing["share"].map(lambda v: pct(v, 1)),
    )[["activity", "driver", "total", "per_order", "share"]].to_string(index=False))

    mov = levers.minimum_order_value(order_costs)
    print("\nMinimum order value sweep")
    print(mov.assign(
        threshold=mov["threshold"].map(lambda v: money(v, cur)),
        orders_kept_pct=mov["orders_kept_pct"].map(lambda v: pct(v, 1)),
        revenue_kept_pct=mov["revenue_kept_pct"].map(lambda v: pct(v, 1)),
        contribution_removed=mov["contribution_removed"].map(lambda v: money(v, cur)),
        revenue_forgone=mov["revenue_forgone"].map(lambda v: money(v, cur)),
        contribution_after=mov["contribution_after"].map(lambda v: money(v, cur)),
    ).to_string(index=False))
    print("\nAn MOV that fixes contribution by shedding revenue is not a fix; "
          "read both columns.")
    return 0


def cmd_export(args) -> int:
    _, _, _, result = _result(args)
    segmented = metrics.segment(result)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    segmented.to_csv(out, index=False)
    print(f"{len(segmented):,} customers written to {out}")
    return 0


def cmd_report(args) -> int:
    orders, customers, cfg, result = _result(args)
    rows, base, meta = sensitivity.tornado(orders, customers, cfg, args.kpi)
    html_text = report.build(result, rows, base, meta, orders=orders)
    path = report.write(args.out, html_text)
    print(f"report written to {path.resolve()}  ({path.stat().st_size / 1024:,.0f} KiB)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cts",
        description="Activity-based cost-to-serve engine.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--orders", default=DEFAULTS["orders"])
    parser.add_argument("--customers", default=DEFAULTS["customers"])
    parser.add_argument("--config", default=DEFAULTS["config"])
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("summary", help="headline P&L and segments").set_defaults(func=cmd_summary)
    sub.add_parser("rates", help="derived driver rates").set_defaults(func=cmd_rates)

    tornado = sub.add_parser("tornado", help="one-way sensitivity")
    tornado.add_argument("--kpi", default=None, choices=sorted(metrics.KPIS),
                         help="which headline figure to swing (default: from config)")
    tornado.set_defaults(func=cmd_tornado)

    lev = sub.add_parser("levers", help="order-level lever sizing and MOV sweep")
    lev.add_argument("--segment", default=None,
                     help="restrict to one segment, e.g. Reprice")
    lev.set_defaults(func=cmd_levers)

    export = sub.add_parser("export", help="customer-level P&L to CSV")
    export.add_argument("--out", default="out/customer_pnl.csv")
    export.set_defaults(func=cmd_export)

    rep = sub.add_parser("report", help="self-contained HTML report")
    rep.add_argument("--out", default="out/report.html")
    rep.add_argument("--kpi", default=None, choices=sorted(metrics.KPIS))
    rep.set_defaults(func=cmd_report)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, KeyError, AssertionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
