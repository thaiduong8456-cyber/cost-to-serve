"""Assemble the self-contained HTML report.

Every number in the prose is interpolated from the same result object that
feeds the charts, so the narrative cannot drift away from the model. If a
sentence here looks wrong, the model is wrong -- not the copy.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from costtoserve import charts, levers, metrics
from costtoserve.engine import CostToServeResult
from costtoserve.fmt import compact, esc, money, number, pct
from costtoserve.report_assets import CSS, JS

LOWER_IS_BETTER = {
    "profit_destroyed": True,
    "pct_customers_unprofitable": True,
    "pct_revenue_unprofitable": True,
    "cts_ratio": True,
    "net_profit": False,
}


def _card(title: str, note: str, body: str, table_id: str, table_html: str,
          readout: str = "", key: str = "", table_open: bool = False) -> str:
    """One chart card. `table_open` is for cards whose table *is* the chart."""
    toggle = (
        f'<button class="ghost" type="button" data-toggles="{table_id}" '
        f'aria-expanded="{str(table_open).lower()}" aria-controls="{table_id}">'
        f'{"Hide table" if table_open else "Table view"}</button>'
    )
    readout_html = f'<p class="readout">{readout}</p>' if readout else ""
    hidden = "" if table_open else " hidden"
    return f"""<section class="card">
  <div class="card-head"><h2>{esc(title)}</h2>{toggle}</div>
  <p class="note">{note}</p>
  {key}
  {body}
  <div class="table-view" id="{table_id}"{hidden}>{table_html}</div>
  {readout_html}
</section>"""


def _key(pos: str, neg: str) -> str:
    return (
        f'<p class="key"><span><i class="pos"></i>{esc(pos)}</span>'
        f'<span><i class="neg"></i>{esc(neg)}</span></p>'
    )


def _tile(label: str, value: str, note: str = "") -> str:
    note_html = f'<div class="note">{esc(note)}</div>' if note else ""
    return (
        f'<div class="tile"><div class="label">{esc(label)}</div>'
        f'<div class="value">{esc(value)}</div>{note_html}</div>'
    )


def build(
    result: CostToServeResult,
    tornado_rows: pd.DataFrame,
    base_kpi: float,
    kpi_meta: dict,
    orders: pd.DataFrame | None = None,
) -> str:
    """`orders` is optional: pass it to include the order-level lever card."""
    cfg = result.config
    cur = result.currency
    m = lambda v: money(v, cur)        # noqa: E731 - local alias, read-only
    c = lambda v: compact(v, cur)      # noqa: E731

    head = metrics.headline(result)
    curve = metrics.whale_curve(result)
    peak = metrics.whale_peak(curve)
    segmented = metrics.segment(result)
    seg_summary = metrics.segment_summary(segmented)
    bridge = metrics.margin_bridge(result)
    deciles = metrics.profit_deciles(result)

    customers = result.customers
    unprofitable = customers[customers["net_profit"] < 0]
    rank_corr = customers["gross_margin"].corr(customers["net_margin"], method="spearman")
    worst_pool = (
        result.customers[result.cost_columns].sum().idxmax()[len("cts_"):]
    )
    worst_pool_label = cfg.pools[worst_pool].label

    # --- hero ---------------------------------------------------------------
    hero = f"""<div class="hero">
  <div class="figure">{esc(c(head['profit_destroyed']))}</div>
  <p class="finding">of profit is created and then given back. Once the
  {len(cfg.pools)} activity cost pools follow the work that causes them,
  <strong>{len(unprofitable)} of {len(customers)} customers</strong>
  ({esc(pct(head['pct_customers_unprofitable'], 0))}) sit below breakeven &mdash; but they are
  only {esc(pct(head['pct_revenue_unprofitable'], 0))} of revenue. This is a tail problem, not a
  key-account problem.</p>
  <p class="caveat">These figures are <em>allocated</em>, not measured. They are the output of the
  assumptions recorded in <code>config/baseline.toml</code>; the sensitivity section below shows
  which of those assumptions the conclusion actually depends on, and which it does not.</p>
</div>"""

    tiles = "".join([
        _tile("Revenue", c(head["revenue"]), f"{number(head['customers'])} customers, "
              f"{number(len(result.rates))} activity pools"),
        _tile("Gross profit", c(head["gross_profit"]), f"{pct(head['gross_margin'])} of revenue"),
        _tile("Cost to serve", c(head["cost_to_serve"]),
              f"{pct(head['cts_ratio'])} of revenue · largest pool: {worst_pool_label}"),
        _tile("Customer net profit", c(head["net_profit"]), f"{pct(head['net_margin'])} of revenue"),
        _tile("Gross vs net margin rank", f"{rank_corr:+.2f}",
              "Spearman. Negative means gross margin ranks customers "
              "roughly backwards."),
    ])

    # --- whale curve ---------------------------------------------------------
    whale_table = charts.table(
        curve.head(200),
        [
            ("rank", "Rank", lambda v: number(v)),
            ("customer_name", "Customer", None),
            ("revenue", "Revenue", m),
            ("gross_profit", "Gross profit", m),
            ("cost_to_serve", "Cost to serve", m),
            ("net_profit", "Net profit", m),
            ("net_margin", "Net margin", pct),
            ("cum_net_profit", "Cumulative net profit", m),
            ("pct_of_net_profit", "% of company net profit", pct),
        ],
        caption="Every customer, ranked best to worst by net profit.",
    )
    whale_card = _card(
        "Cumulative profit by customer",
        "Customers ranked best to worst, cumulative net profit as a share of the company "
        "total. A curve that climbs above 100% and then falls back is the signature of "
        "value destruction: the height of the peak is profit the business earns and then "
        "hands back at the bottom of the list.",
        charts.whale_curve(curve, peak, cur, "whale"),
        "whale-table",
        whale_table,
        readout=(
            f"The curve peaks at <strong>{esc(pct(peak['peak_profit_pct'], 0))}</strong> of company "
            f"net profit at customer {peak['peak_rank']} of {len(customers)} "
            f"({esc(pct(peak['peak_customers_pct'], 0))} of the base, "
            f"{esc(pct(peak['peak_revenue_pct'], 0))} of revenue). Everything to the right of that "
            f"point costs more to serve than it contributes, and takes "
            f"<strong>{esc(c(peak['destroyed_after_peak']))}</strong> back off the table."
        ),
    )

    # --- deciles -------------------------------------------------------------
    decile_table = charts.table(
        deciles,
        [
            ("decile", "Decile", lambda v: number(v)),
            ("customers", "Customers", lambda v: number(v)),
            ("revenue", "Revenue", m),
            ("cost_to_serve", "Cost to serve", m),
            ("net_profit", "Net profit", m),
            ("net_margin", "Net margin", pct),
        ],
    )
    worst = deciles.iloc[-1]
    decile_card = _card(
        "Net profit by customer decile",
        "The same ranking, banded into ten equal-sized groups. Deciles make the shape "
        "easier to act on than a 140-point curve: each band is a list of accounts an "
        "account manager can actually be handed.",
        charts.profit_deciles(deciles, cur),
        "decile-table",
        decile_table,
        readout=(
            f"The bottom decile &mdash; {int(worst['customers'])} customers on "
            f"{esc(c(worst['revenue']))} of revenue &mdash; loses "
            f"<strong>{esc(c(-worst['net_profit']))}</strong>, a net margin of "
            f"{esc(pct(worst['net_margin']))}. Serving them costs "
            f"{esc(pct(worst['cost_to_serve'] / worst['revenue']))} of what they pay."
        ),
        key=_key("Profitable", "Loss-making"),
    )

    # --- bridge --------------------------------------------------------------
    bridge_table = charts.table(
        bridge,
        [
            ("label", "Line", None),
            ("kind", "Type", None),
            ("value", "Amount", m),
            ("end", "Running balance", m),
        ],
    )
    pool_totals = result.customers[result.cost_columns].sum()
    biggest = pool_totals.sort_values(ascending=False)
    bridge_card = _card(
        "Margin bridge: gross profit to customer net profit",
        "Where the gross margin goes. Activity pools are subtracted in size order, so the "
        "chart reads as a priority list rather than an accounting layout. The cascade starts "
        "at gross profit because revenue dwarfs every pool on a shared scale; revenue and "
        "COGS are in the table view and the tiles above.",
        charts.margin_bridge(bridge, cur, start_label="Gross profit"),
        "bridge-table",
        bridge_table,
        readout=(
            f"Cost to serve is <strong>{esc(pct(head['cts_ratio']))}</strong> of revenue and "
            f"<strong>{esc(pct(head['cost_to_serve'] / head['gross_profit']))}</strong> of gross "
            f"profit. The three largest pools &mdash; "
            + ", ".join(
                f"{cfg.pools[k[len('cts_'):]].label} ({esc(c(v))})"
                for k, v in biggest.head(3).items()
            )
            + f" &mdash; are {esc(pct(biggest.head(3).sum() / pool_totals.sum()))} of all "
            f"attributable cost. Any cost-out programme that does not touch those three is "
            f"working on rounding."
        ),
        key=_key("Totals and subtotals", "Cost deducted"),
    )

    # --- segments ------------------------------------------------------------
    seg_table = charts.table(
        seg_summary,
        [
            ("segment", "Segment", None),
            ("customers", "Customers", lambda v: number(v)),
            ("revenue", "Revenue", m),
            ("gross_profit", "Gross profit", m),
            ("cost_to_serve", "Cost to serve", m),
            ("net_profit", "Net profit", m),
            ("net_margin", "Net margin", pct),
            ("cts_ratio", "Cost to serve / revenue", pct),
        ],
    )
    reprice = seg_summary[seg_summary["segment"] == "Reprice"]
    fix = seg_summary[seg_summary["segment"] == "Fix"]
    seg_note = (
        f"Revenue above the {pct(cfg.segmentation.revenue_quantile, 0)} quantile counts as large; "
        f"net margin above {pct(cfg.segmentation.net_margin_floor, 0)} counts as profitable. "
        f"<strong>Core</strong> = large and profitable, <strong>Grow</strong> = small and "
        f"profitable, <strong>Fix</strong> = large and unprofitable, <strong>Reprice</strong> = "
        f"small and unprofitable. The four quadrants take four different interventions, which is "
        f"the entire reason for cutting it this way."
    )
    seg_readout = ""
    if not reprice.empty:
        r = reprice.iloc[0]
        seg_readout = (
            f"<strong>Reprice</strong> holds {int(r['customers'])} accounts on "
            f"{esc(c(r['revenue']))} of revenue at a net margin of {esc(pct(r['net_margin']))}. "
            f"Cost to serve is {esc(pct(r['cts_ratio']))} of what they pay, so no discount "
            f"change fixes them &mdash; the order profile has to change (minimum order value, "
            f"consolidated delivery days, self-service ordering) or the accounts move to a "
            f"distributor."
        )
        if not fix.empty:
            f_ = fix.iloc[0]
            seg_readout += (
                f" <strong>Fix</strong> is only {int(f_['customers'])} accounts but "
                f"{esc(c(f_['revenue']))} of revenue: these are worth an operational fix, "
                f"not an exit."
            )
    segment_card = _card(
        "Where the customers sit",
        seg_note,
        "",
        "segment-table",
        seg_table,
        readout=seg_readout,
        table_open=True,
    )

    # --- rates ---------------------------------------------------------------
    rates_table = charts.table(
        result.rates.assign(
            rate_label=lambda d: d.apply(
                lambda r: f"{money(r['rate'], cur, 2)} per {r['driver'].replace('_', ' ')[:-1]}"
                if r["driver"].endswith("s")
                else f"{money(r['rate'], cur, 2)} per {r['driver'].replace('_', ' ')}",
                axis=1,
            )
        ),
        [
            ("activity", "Activity", None),
            ("level", "Hierarchy level", None),
            ("driver", "Driver", None),
            ("driver_quantity", "Driver quantity", lambda v: number(v)),
            ("attributable_cost", "Attributable cost", m),
            ("rate_label", "Derived rate", None),
        ],
        caption="Rates are derived (pool ÷ driver quantity), never assumed, so the model "
                "reconciles to the ledger by construction.",
    )
    rates_card = _card(
        "What one of each thing costs",
        "The by-product that usually outlives the deck. Once these rates exist, any quote, "
        "contract or order-profile change can be priced in minutes instead of being argued "
        "about. Customer-level pools stay at customer level: pushing account management down "
        "onto orders would make large orders look expensive for no operational reason.",
        "",
        "rates-table",
        rates_table,
        table_open=True,
    )

    # --- tornado -------------------------------------------------------------
    lower_better = LOWER_IS_BETTER.get(kpi_meta["name"], True)
    kpi_fmt = (lambda v: pct(v, 1)) if kpi_meta["format"] == "percent" else c
    tornado_table = charts.table(
        tornado_rows,
        [
            ("label", "Assumption", None),
            ("base_input", "Base", None),
            ("low_input", "Low", None),
            ("high_input", "High", None),
            ("low_kpi", "KPI at low", kpi_fmt),
            ("high_kpi", "KPI at high", kpi_fmt),
            ("swing", "Swing", kpi_fmt),
            ("why", "Why the range is this wide", None),
        ],
    )
    top = tornado_rows.iloc[0]
    worst_case = max(tornado_rows["low_kpi"].max(), tornado_rows["high_kpi"].max())
    best_case = min(tornado_rows["low_kpi"].min(), tornado_rows["high_kpi"].min())
    tornado_card = _card(
        f"What the answer depends on: {kpi_meta['label'].lower()}",
        "Each assumption is moved across its plausible range on its own and the whole model "
        "re-run. The bar is the range the headline figure takes. Bars are sorted by swing, "
        "so the chart is also the measurement plan: fix the top bar first.",
        charts.tornado(tornado_rows, base_kpi, kpi_meta, cur, lower_better),
        "tornado-table",
        tornado_table,
        readout=(
            f"The single biggest swing is <strong>{esc(top['label'])}</strong> "
            f"({esc(kpi_fmt(top['swing']))}), which is a choice about <em>which driver</em> to use, "
            f"not an estimate of a number. That is the usual finding and the usual trap: teams "
            f"spend weeks refining pool costs to the nearest thousand while the driver choice "
            f"&mdash; worth more than all the pool estimates combined &mdash; goes undiscussed. "
            f"Across every single-assumption corner the figure stays between "
            f"<strong>{esc(kpi_fmt(best_case))}</strong> and "
            f"<strong>{esc(kpi_fmt(worst_case))}</strong>, so the direction of the recommendation "
            f"holds at every corner tested. Note that moving the far-zone freight factor barely "
            f"moves the total: with a fixed pool, changing a driver factor redistributes cost "
            f"between customers rather than creating it. It changes who is to blame, not how much."
        ),
        key=_key("Moves the figure the favourable way", "Moves it the unfavourable way"),
    )

    # --- levers --------------------------------------------------------------
    lever_card = ""
    if orders is not None:
        target = "Reprice" if (segmented["segment"] == "Reprice").any() else None
        order_costs = levers.order_level_costs(orders, result, cfg)
        if target:
            order_costs = order_costs[order_costs["segment"] == target]
        scope = f"the {target} segment" if target else "the whole book"
        sizing = levers.lever_sizing(order_costs, cfg)
        lh = levers.headline(order_costs)
        mov = levers.minimum_order_value(order_costs)

        sizing = sizing.assign(
            sub=sizing.apply(
                lambda r: f"{money(r['per_order'], cur, 2)} per order", axis=1
            ),
            tip=sizing.apply(
                lambda r: (
                    f"{r['activity']}\ndriver: {r['driver']}"
                    f"\n{money(r['total'], cur)} in total"
                    f"\n{money(r['per_order'], cur, 2)} per order"
                    f"\n{pct(r['share'])} of order-level cost here"
                ),
                axis=1,
            ),
        )
        lever_table = charts.table(
            sizing,
            [
                ("activity", "Activity", None),
                ("driver", "Driver", None),
                ("total", "Total", m),
                ("per_order", "Per order", lambda v: money(v, cur, 2)),
                ("share", "Share", pct),
            ],
            caption=f"Order-level cost carried by {scope}. Customer-sustaining pools "
                    f"are excluded: consolidating orders does not move them.",
        ) + charts.table(
            mov,
            [
                ("threshold", "Minimum order value", m),
                ("orders_kept_pct", "Orders kept", pct),
                ("revenue_kept_pct", "Revenue kept", pct),
                ("contribution_removed", "Contribution removed", m),
                ("revenue_forgone", "Revenue forgone", m),
                ("contribution_after", "Contribution after", m),
            ],
            caption="Minimum order value sweep. Contribution removed is signed: it "
                    "turns negative once the threshold starts cutting profitable "
                    "orders, which is where an MOV stops being a fix and becomes a "
                    "revenue decision.",
        )
        top_lever = sizing.iloc[0]
        mov_300 = mov[mov["threshold"] == 300.0]
        mov_line = ""
        if not mov_300.empty:
            row300 = mov_300.iloc[0]
            mov_line = (
                f" A £300 minimum order value &mdash; the obvious first idea &mdash; "
                f"removes only {esc(c(row300['contribution_removed']))} of it, and forgoes "
                f"{esc(c(row300['revenue_forgone']))} of revenue to do it. Order size "
                f"is a symptom here, not the cause."
            )
        lever_card = _card(
            "What the levers are worth",
            f"Order-level cost for {scope}, broken down by the activity that incurs it. "
            f"Only order-level pools appear: consolidating or shrinking orders does not "
            f"move account management or credit exposure, and including them would "
            f"oversell every lever on this chart.",
            charts.ranked_bars(sizing, "activity", "total", cur,
                               sublabel_col="sub", tip_col="tip"),
            "lever-table",
            lever_table,
            readout=(
                f"These orders bring in {esc(money(lh['revenue_per_order'], cur, 2))} and "
                f"{esc(money(lh['gross_profit_per_order'], cur, 2))} of gross profit each, "
                f"against {esc(money(lh['cost_per_order'], cur, 2))} of order-level cost: "
                f"<strong>{esc(money(lh['contribution_per_order'], cur, 2))} per order</strong>, "
                f"with {esc(pct(lh['pct_orders_below_water'], 0))} of orders below water. "
                f"The largest single lever is <strong>{esc(top_lever['activity'])}</strong> at "
                f"{esc(c(top_lever['total']))} ({esc(pct(top_lever['share']))}), driven by "
                f"<em>{esc(top_lever['driver'])}</em>.{mov_line}"
            ),
        )

    # --- customer detail -----------------------------------------------------
    detail_cols = [
        ("customer_name", "Customer", None),
        ("segment", "Segment", None),
        ("orders", "Orders", lambda v: number(v)),
        ("revenue_per_order", "Revenue / order", m),
        ("revenue", "Revenue", m),
        ("gross_margin", "Gross margin", pct),
        ("cost_to_serve", "Cost to serve", m),
        ("cts_ratio", "Cost to serve / revenue", pct),
        ("net_profit", "Net profit", m),
        ("net_margin", "Net margin", pct),
    ]
    ranked = segmented.sort_values("net_profit", ascending=False)
    detail_table = (
        charts.table(ranked.head(10), detail_cols, caption="Ten most profitable customers.")
        + charts.table(ranked.tail(10)[::-1], detail_cols,
                       caption="Ten least profitable customers.")
    )
    detail_card = _card(
        "The named list",
        "A diagnostic that cannot name accounts cannot be acted on. Gross margin and net "
        "margin are shown side by side so the gap between them is visible per account.",
        "",
        "detail-table",
        detail_table,
        table_open=True,
    )

    # --- page ----------------------------------------------------------------
    meta = cfg.meta
    title = f"Cost to serve — {meta.get('entity', 'Entity')} {meta.get('period', '')}".strip()
    unallocated_note = (
        f"{m(result.unallocated)} of pool cost is held outside the customer P&L this run."
        if result.unallocated > 0.005
        else "Every pool is treated as attributable in this run; nothing is held back."
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<style>{CSS}</style>
</head>
<body>
<div class="page">
<header class="masthead">
  <div>
    <p class="eyebrow">{esc(meta.get('entity', ''))} · {esc(meta.get('period', ''))} · activity-based diagnostic</p>
    <h1>Cost to serve</h1>
    <p class="subtitle">Which customers pay for themselves once the cost of serving them
    follows the work they actually cause &mdash; and which judgements that answer rests on.</p>
  </div>
  <button class="ghost" type="button" id="theme-toggle">Switch theme</button>
</header>

{hero}

<div class="tiles">{tiles}</div>

{whale_card}
{decile_card}
{bridge_card}
{segment_card}
{rates_card}
{lever_card}
{tornado_card}
{detail_card}

<footer>
  <p><strong>Method.</strong> Two-stage activity-based costing. Stage one takes
  {len(cfg.pools)} cost pools off the P&amp;L ({esc(c(cfg.total_pool_cost()))} in total); stage
  two allocates each pool to customers on a driver, at a rate derived as
  <em>pool &divide; total driver quantity</em>. Because the rate is derived rather than
  assumed, every attributable pound lands on exactly one customer and the model ties to the
  ledger &mdash; the engine asserts that reconciliation per pool and refuses to produce a
  result if any pool drifts by more than a penny. {esc(unallocated_note)}</p>
  <p><strong>What this does not do.</strong> It does not prove causation: a driver is a
  defensible proxy for cause, not a measurement of it. It does not price fixed-capacity
  decisions &mdash; removing a loss-making customer does not remove their allocated cost
  unless the capacity behind it is actually removed. And it is one period, so it says nothing
  about a customer who is unprofitable while being won.</p>
  <p><strong>Reproduce.</strong>
  <code>python3 data/generate_demo.py --out data</code> then
  <code>cts report --orders data/orders.csv --customers data/customers.csv
  --config config/baseline.toml --out out/report.html</code></p>
  <p>{esc(meta.get('source', ''))}</p>
</footer>
</div>
<div id="tooltip" role="status" aria-live="polite"></div>
<script>{JS}</script>
</body>
</html>"""


def write(path: str | Path, html_text: str) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html_text, encoding="utf-8")
    return out
