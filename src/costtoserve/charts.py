"""Hand-built SVG charts.

Every chart here is plain SVG with data attributes for the hover layer, so the
report has no runtime dependency on a charting library. Shared conventions:

  * ``--series-1`` (blue) is the single-series colour and the "favourable" pole.
  * ``--series-neg`` (red) is the opposite pole. Blue/red are used ONLY where
    the sign of a number means something; never to tell two categories apart.
  * Bars are capped at 24px, rounded 4px at the data end and square at the
    baseline. Marks that float off a running balance have no baseline, so they
    are rounded on both ends.
  * Gridlines are solid hairlines; reference lines are 1.5px dashed in the
    secondary ink and carry their own name and number.
"""

from __future__ import annotations

import json
from dataclasses import dataclass

import pandas as pd

from costtoserve.fmt import compact, esc, money, number, pct

BAR_MAX = 24.0
CORNER = 4.0
GAP = 2.0


@dataclass(frozen=True)
class Box:
    """Plot area inside the SVG viewBox."""

    width: float
    height: float
    left: float
    right: float
    top: float
    bottom: float

    @property
    def x0(self) -> float:
        return self.left

    @property
    def x1(self) -> float:
        return self.width - self.right

    @property
    def y0(self) -> float:
        return self.top

    @property
    def y1(self) -> float:
        return self.height - self.bottom

    @property
    def plot_w(self) -> float:
        return self.x1 - self.x0

    @property
    def plot_h(self) -> float:
        return self.y1 - self.y0


def _lin(value: float, d0: float, d1: float, r0: float, r1: float) -> float:
    if d1 == d0:
        return r0
    return r0 + (value - d0) / (d1 - d0) * (r1 - r0)


def _nice_axis(lo: float, hi: float, target_ticks: int = 5) -> tuple[float, float, float]:
    """Return (min, max, step) rounded to a human step covering [lo, hi]."""
    import math

    if hi == lo:
        hi = lo + 1.0
    raw = (hi - lo) / target_ticks
    magnitude = 10 ** math.floor(math.log10(abs(raw))) if raw else 1.0
    for multiple in (1, 2, 2.5, 5, 10):
        step = magnitude * multiple
        if step >= raw:
            break
    return math.floor(lo / step) * step, math.ceil(hi / step) * step, step


def _bar_path(x: float, y: float, w: float, h: float, round_corners: str) -> str:
    """Rectangle rounded on one side only.

    round_corners: 'top' | 'bottom' | 'left' | 'right' | 'all' | 'none'
    """
    r = min(CORNER, w / 2, h / 2) if w > 0 and h > 0 else 0.0
    if r <= 0 or round_corners == "none":
        return f"M{x:.2f},{y:.2f}h{w:.2f}v{h:.2f}h{-w:.2f}Z"
    if round_corners == "top":
        return (f"M{x:.2f},{y + h:.2f}V{y + r:.2f}a{r:.2f},{r:.2f} 0 0 1 {r:.2f},{-r:.2f}"
                f"h{w - 2 * r:.2f}a{r:.2f},{r:.2f} 0 0 1 {r:.2f},{r:.2f}V{y + h:.2f}Z")
    if round_corners == "bottom":
        return (f"M{x:.2f},{y:.2f}V{y + h - r:.2f}a{r:.2f},{r:.2f} 0 0 0 {r:.2f},{r:.2f}"
                f"h{w - 2 * r:.2f}a{r:.2f},{r:.2f} 0 0 0 {r:.2f},{-r:.2f}V{y:.2f}Z")
    if round_corners == "right":
        return (f"M{x:.2f},{y:.2f}h{w - r:.2f}a{r:.2f},{r:.2f} 0 0 1 {r:.2f},{r:.2f}"
                f"v{h - 2 * r:.2f}a{r:.2f},{r:.2f} 0 0 1 {-r:.2f},{r:.2f}H{x:.2f}Z")
    if round_corners == "left":
        return (f"M{x + w:.2f},{y:.2f}H{x + r:.2f}a{r:.2f},{r:.2f} 0 0 0 {-r:.2f},{r:.2f}"
                f"v{h - 2 * r:.2f}a{r:.2f},{r:.2f} 0 0 0 {r:.2f},{r:.2f}H{x + w:.2f}Z")
    return (f"M{x + r:.2f},{y:.2f}h{w - 2 * r:.2f}a{r:.2f},{r:.2f} 0 0 1 {r:.2f},{r:.2f}"
            f"v{h - 2 * r:.2f}a{r:.2f},{r:.2f} 0 0 1 {-r:.2f},{r:.2f}h{-(w - 2 * r):.2f}"
            f"a{r:.2f},{r:.2f} 0 0 1 {-r:.2f},{-r:.2f}v{-(h - 2 * r):.2f}"
            f"a{r:.2f},{r:.2f} 0 0 1 {r:.2f},{-r:.2f}Z")


def _fit(text: str, limit: int) -> str:
    """Truncate a row label rather than let it bleed out of the chart.

    A clipped or overflowing label is worse than a shortened one, and the full
    text is always in the table view.
    """
    text = str(text)
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "\u2026"


def _svg_open(box: Box, label: str, desc: str) -> str:
    return (
        f'<svg class="chart" viewBox="0 0 {box.width:.0f} {box.height:.0f}" '
        f'role="img" aria-label="{esc(label)}" preserveAspectRatio="xMidYMid meet">'
        f"<title>{esc(label)}</title><desc>{esc(desc)}</desc>"
    )


def _gridlines_y(box: Box, lo: float, hi: float, step: float, fmt) -> str:
    out: list[str] = []
    value = lo
    while value <= hi + step / 1000:
        y = _lin(value, lo, hi, box.y1, box.y0)
        out.append(
            f'<line class="grid" x1="{box.x0:.1f}" x2="{box.x1:.1f}" '
            f'y1="{y:.1f}" y2="{y:.1f}"/>'
        )
        out.append(
            f'<text class="tick tick-y" x="{box.x0 - 10:.1f}" y="{y + 4:.1f}" '
            f'text-anchor="end">{esc(fmt(value))}</text>'
        )
        value += step
    return "".join(out)


# --- 1. whale curve ---------------------------------------------------------

def whale_curve(curve: pd.DataFrame, peak: dict, currency: str, chart_id: str) -> str:
    box = Box(width=920, height=400, left=58, right=28, top=26, bottom=52)
    ymax = max(1.0, peak["peak_profit_pct"])
    lo, hi, step = _nice_axis(0.0, ymax, 5)
    lo = 0.0

    def X(frac: float) -> float:
        return _lin(frac, 0.0, 1.0, box.x0, box.x1)

    def Y(frac: float) -> float:
        return _lin(frac, lo, hi, box.y1, box.y0)

    xs = curve["pct_customers"].to_numpy()
    ys = curve["pct_of_net_profit"].to_numpy()
    pts = [(X(x), Y(y)) for x, y in zip(xs, ys)]
    line = "M" + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
    area = (
        f"M{pts[0][0]:.2f},{Y(0):.2f}L"
        + "L".join(f"{x:.2f},{y:.2f}" for x, y in pts)
        + f"L{pts[-1][0]:.2f},{Y(0):.2f}Z"
    )

    parts = [_svg_open(
        box,
        "Cumulative profit by customer (whale curve)",
        "Customers ranked best to worst by net profit; the line shows cumulative "
        "net profit as a percentage of the company total.",
    )]
    parts.append(_gridlines_y(box, lo, hi, step, lambda v: pct(v, 0)))

    # x ticks
    for frac in (0.0, 0.2, 0.4, 0.6, 0.8, 1.0):
        parts.append(
            f'<text class="tick" x="{X(frac):.1f}" y="{box.y1 + 22:.1f}" '
            f'text-anchor="middle">{esc(pct(frac, 0))}</text>'
        )
    parts.append(
        f'<text class="axis-title" x="{(box.x0 + box.x1) / 2:.1f}" '
        f'y="{box.y1 + 44:.1f}" text-anchor="middle">Customers, ranked by net profit '
        f'(best to worst)</text>'
    )

    # reference line at 100%
    y100 = Y(1.0)
    parts.append(
        f'<line class="reference" x1="{box.x0:.1f}" x2="{box.x1:.1f}" '
        f'y1="{y100:.1f}" y2="{y100:.1f}"/>'
        f'<text class="reference-label" x="{box.x1 - 6:.1f}" y="{y100 + 19:.1f}" '
        f'text-anchor="end">Company net profit = 100%</text>'
    )

    parts.append(f'<path class="area" d="{area}"/>')
    parts.append(f'<path class="series-line" d="{line}"/>')
    parts.append(f'<line class="baseline" x1="{box.x0:.1f}" x2="{box.x1:.1f}" '
                 f'y1="{Y(0):.1f}" y2="{Y(0):.1f}"/>')

    # peak marker, direct-labelled (the one point the chart is about)
    px, py = X(peak["peak_customers_pct"]), Y(peak["peak_profit_pct"])
    anchor = "end" if peak["peak_customers_pct"] > 0.6 else "start"
    dx = -12 if anchor == "end" else 12
    parts.append(f'<circle class="marker" cx="{px:.2f}" cy="{py:.2f}" r="5"/>')
    parts.append(
        f'<text class="point-label" x="{px + dx:.1f}" y="{py - 14:.1f}" '
        f'text-anchor="{anchor}">{esc(pct(peak["peak_profit_pct"], 0))} of profit '
        f'at customer {peak["peak_rank"]}</text>'
    )

    hover_points = [
        {
            "x": round(X(r.pct_customers), 2),
            "y": round(Y(r.pct_of_net_profit), 2),
            "name": r.customer_name,
            "rank": int(r.rank),
            "cum": compact(r.cum_net_profit, currency),
            "cumpct": pct(r.pct_of_net_profit, 1),
            "own": money(r.net_profit, currency),
        }
        for r in curve.itertuples()
    ]
    parts.append(
        f'<rect class="hover-surface" data-chart="{chart_id}" x="{box.x0:.1f}" '
        f'y="{box.y0:.1f}" width="{box.plot_w:.1f}" height="{box.plot_h:.1f}"/>'
        f'<line class="crosshair" x1="0" x2="0" y1="{box.y0:.1f}" y2="{box.y1:.1f}" '
        f'style="display:none"/>'
        f'<circle class="crosshair-dot" r="5" style="display:none"/>'
    )
    parts.append("</svg>")
    payload = (
        f'<script type="application/json" id="{chart_id}-data">'
        f"{json.dumps(hover_points)}</script>"
    )
    return "".join(parts) + payload


# --- 2. profit by decile ----------------------------------------------------

def profit_deciles(deciles: pd.DataFrame, currency: str) -> str:
    box = Box(width=920, height=330, left=72, right=24, top=26, bottom=56)
    values = deciles["net_profit"].to_numpy()
    lo, hi, step = _nice_axis(min(values.min(), 0.0), max(values.max(), 0.0), 5)

    def Y(v: float) -> float:
        return _lin(v, lo, hi, box.y1, box.y0)

    band = box.plot_w / len(deciles)
    bar_w = min(BAR_MAX, band - GAP * 2)

    parts = [_svg_open(
        box,
        "Net profit by customer decile",
        "Customers ranked by net profit and split into ten equal-sized groups; "
        "blue bars make money, red bars lose it.",
    )]
    parts.append(_gridlines_y(box, lo, hi, step, lambda v: compact(v, currency)))
    zero = Y(0.0)

    for i, row in enumerate(deciles.itertuples()):
        cx = box.x0 + band * (i + 0.5)
        x = cx - bar_w / 2
        value = float(row.net_profit)
        y = min(Y(value), zero)
        h = abs(Y(value) - zero)
        positive = value >= 0
        tip = (
            f"Decile {row.decile} · {row.customers} customers"
            f"\nNet profit {money(value, currency)}"
            f"\nRevenue {money(row.revenue, currency)}"
            f"\nCost to serve {money(row.cost_to_serve, currency)}"
            f"\nNet margin {pct(row.net_margin)}"
        )
        parts.append(
            f'<path class="bar {"pos" if positive else "neg"}" '
            f'd="{_bar_path(x, y, bar_w, max(h, 1.0), "top" if positive else "bottom")}" '
            f'tabindex="0" role="listitem" data-tip="{esc(tip)}" '
            f'aria-label="{esc(tip)}"/>'
        )
        parts.append(
            f'<text class="tick" x="{cx:.1f}" y="{box.y1 + 22:.1f}" '
            f'text-anchor="middle">{row.decile}</text>'
        )
        if i in (0, len(deciles) - 1):  # label the extremes only
            label_y = y - 10 if positive else y + h + 18
            parts.append(
                f'<text class="point-label" x="{cx:.1f}" y="{label_y:.1f}" '
                f'text-anchor="middle">{esc(compact(value, currency))}</text>'
            )

    parts.append(
        f'<line class="baseline" x1="{box.x0:.1f}" x2="{box.x1:.1f}" '
        f'y1="{zero:.1f}" y2="{zero:.1f}"/>'
    )
    parts.append(
        f'<text class="axis-title" x="{(box.x0 + box.x1) / 2:.1f}" '
        f'y="{box.y1 + 46:.1f}" text-anchor="middle">Decile '
        f'(1 = most profitable {deciles["customers"].iloc[0]} customers)</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


# --- 3. margin bridge -------------------------------------------------------

def margin_bridge(
    bridge: pd.DataFrame, currency: str, start_label: str | None = None
) -> str:
    """Horizontal waterfall.

    `start_label` slices the cascade to begin at a subtotal. Revenue dwarfs every
    activity pool, so plotting the full revenue-to-net bridge leaves the pools
    unreadable; the full bridge still ships in the table view.
    """
    if start_label is not None:
        matches = bridge.index[bridge["label"] == start_label]
        if len(matches) == 0:
            raise KeyError(
                f"No bridge row labelled {start_label!r}; have "
                f"{bridge['label'].tolist()}"
            )
        bridge = bridge.loc[matches[0]:].reset_index(drop=True)
    row_h, label_w = 34.0, 178.0
    box = Box(
        width=920,
        height=row_h * len(bridge) + 76,
        left=label_w,
        right=104,
        top=26,
        bottom=44,
    )
    span_lo = min(0.0, bridge[["start", "end"]].min().min())
    span_hi = max(bridge[["start", "end"]].max().max(), bridge["value"].max())
    lo, hi, step = _nice_axis(span_lo, span_hi, 4)

    def X(v: float) -> float:
        return _lin(v, lo, hi, box.x0, box.x1)

    parts = [_svg_open(
        box,
        "Margin bridge: revenue to customer net profit",
        "Each activity cost pool is subtracted from gross profit in size order.",
    )]
    value = lo
    while value <= hi + step / 1000:
        x = X(value)
        parts.append(
            f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{box.y0:.1f}" '
            f'y2="{box.y1:.1f}"/>'
            f'<text class="tick" x="{x:.1f}" y="{box.y1 + 22:.1f}" '
            f'text-anchor="middle">{esc(compact(value, currency))}</text>'
        )
        value += step

    bar_h = min(BAR_MAX, row_h - 12)
    prev_y_end = None
    for i, row in enumerate(bridge.itertuples()):
        cy = box.y0 + row_h * (i + 0.5)
        y = cy - bar_h / 2
        is_decrement = row.kind == "decrement"
        if is_decrement:
            x_from, x_to = X(row.end), X(row.start)
            corners = "all"  # floats off the running balance: no baseline, no square end
        else:
            x_from, x_to = X(0.0), X(row.value)
            corners = "right"
        x = min(x_from, x_to)
        w = max(abs(x_to - x_from), 1.5)

        tip = (
            f"{row.label}\n{money(row.value, currency)}"
            + (f"\nRunning balance {money(row.end, currency)}" if is_decrement else "")
        )
        css = "neg" if is_decrement else ("subtotal" if row.kind == "subtotal" else "pos")
        parts.append(
            f'<path class="bar {css}" d="{_bar_path(x, y, w, bar_h, corners)}" '
            f'tabindex="0" data-tip="{esc(tip)}" aria-label="{esc(tip)}"/>'
        )
        parts.append(
            f'<text class="row-label{" strong" if row.kind != "decrement" else ""}" '
            f'x="{box.x0 - 12:.1f}" y="{cy + 4:.1f}" text-anchor="end">'
            f'{esc(_fit(row.label, 26))}</text>'
        )
        parts.append(
            f'<text class="value-label" x="{box.x1 + 10:.1f}" y="{cy + 4:.1f}">'
            f'{esc(compact(row.value, currency))}</text>'
        )
        # connector from the previous bar's landing point
        if prev_y_end is not None:
            parts.append(
                f'<line class="connector" x1="{X(prev_y_end[0]):.1f}" '
                f'x2="{X(prev_y_end[0]):.1f}" y1="{prev_y_end[1]:.1f}" '
                f'y2="{y:.1f}"/>'
            )
        prev_y_end = (row.end, y + bar_h)

    parts.append(
        f'<line class="baseline" x1="{X(0):.1f}" x2="{X(0):.1f}" y1="{box.y0:.1f}" '
        f'y2="{box.y1:.1f}"/>'
    )
    parts.append("</svg>")
    return "".join(parts)


# --- 4. tornado -------------------------------------------------------------

def tornado(
    rows: pd.DataFrame,
    base: float,
    kpi_meta: dict,
    currency: str,
    lower_is_better: bool,
) -> str:
    row_h, label_w = 46.0, 288.0
    box = Box(
        width=920,
        height=row_h * len(rows) + 88,
        left=label_w,
        right=92,
        top=38,
        bottom=46,
    )
    is_pct = kpi_meta["format"] == "percent"
    fmt = (lambda v: pct(v, 1)) if is_pct else (lambda v: compact(v, currency))

    values = pd.concat([rows["low_kpi"], rows["high_kpi"], pd.Series([base])])
    pad = (values.max() - values.min()) * 0.12 or 1.0
    lo, hi, step = _nice_axis(values.min() - pad, values.max() + pad, 5)

    def X(v: float) -> float:
        return _lin(v, lo, hi, box.x0, box.x1)

    parts = [_svg_open(
        box,
        f"Sensitivity of {kpi_meta['label'].lower()} to each assumption",
        "Each bar is the full range the figure takes when that one assumption is "
        "moved across its plausible range and the whole model re-run.",
    )]
    value = lo
    while value <= hi + step / 1000:
        x = X(value)
        parts.append(
            f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{box.y0:.1f}" '
            f'y2="{box.y1:.1f}"/>'
            f'<text class="tick" x="{x:.1f}" y="{box.y1 + 22:.1f}" '
            f'text-anchor="middle">{esc(fmt(value))}</text>'
        )
        value += step

    bar_h = min(BAR_MAX, row_h - 20)
    xb = X(base)
    for i, row in enumerate(rows.itertuples()):
        cy = box.y0 + row_h * (i + 0.5)
        y = cy - bar_h / 2
        for side, kpi_value, input_value in (
            ("low", row.low_kpi, row.low_input),
            ("high", row.high_kpi, row.high_input),
        ):
            xv = X(kpi_value)
            if abs(xv - xb) < 0.75:
                continue
            left = min(xv, xb)
            w = abs(xv - xb)
            # Polarity, not identity: does this corner help or hurt?
            better = (kpi_value < base) if lower_is_better else (kpi_value > base)
            inner_gap = GAP if w > GAP * 2 else 0.0
            x = left + (inner_gap if xv > xb else 0.0)
            tip = (
                f"{row.label}\n{esc(side)} case: {input_value}"
                f"\n{kpi_meta['label']} {fmt(kpi_value)}"
                f"\nvs base {fmt(base)}"
                f"\n{row.why}"
            )
            parts.append(
                f'<path class="bar {"pos" if better else "neg"}" '
                f'd="{_bar_path(x, y, max(w - inner_gap, 1.5), bar_h, "right" if xv > xb else "left")}" '
                f'tabindex="0" data-tip="{esc(tip)}" aria-label="{esc(tip)}"/>'
            )
            anchor = "start" if xv > xb else "end"
            dx = 8 if xv > xb else -8
            parts.append(
                f'<text class="value-label" x="{xv + dx:.1f}" y="{cy + 4:.1f}" '
                f'text-anchor="{anchor}">{esc(fmt(kpi_value))}</text>'
            )

        parts.append(
            f'<text class="row-label strong" x="{box.x0 - 14:.1f}" y="{cy:.1f}" '
            f'text-anchor="end">{esc(_fit(row.label, 34))}</text>'
        )
        parts.append(
            f'<text class="row-sublabel" x="{box.x0 - 14:.1f}" y="{cy + 15:.1f}" '
            f'text-anchor="end">{esc(row.low_input)} ↔ {esc(row.high_input)} '
            f'(base {esc(row.base_input)})</text>'
        )

    parts.append(
        f'<line class="reference" x1="{xb:.1f}" x2="{xb:.1f}" y1="{box.y0 - 12:.1f}" '
        f'y2="{box.y1:.1f}"/>'
        f'<text class="reference-label" x="{xb:.1f}" y="{box.y0 - 18:.1f}" '
        f'text-anchor="middle">Base case {esc(fmt(base))}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


# --- tables -----------------------------------------------------------------

def table(df: pd.DataFrame, columns: list[tuple[str, str, object]], caption: str = "") -> str:
    """Render a table view. `columns` is [(source, heading, formatter), ...]."""
    head = "".join(f"<th scope=\"col\">{esc(h)}</th>" for _, h, _ in columns)
    body: list[str] = []
    for row in df.itertuples():
        cells = []
        for source, _, formatter in columns:
            raw = getattr(row, source)
            text = formatter(raw) if formatter else raw
            numeric = formatter not in (None, esc)
            cells.append(f"<td class=\"{'num' if numeric else ''}\">{esc(text)}</td>")
        body.append("<tr>" + "".join(cells) + "</tr>")
    cap = f"<caption>{esc(caption)}</caption>" if caption else ""
    return (
        f'<div class="table-wrap"><table>{cap}<thead><tr>{head}</tr></thead>'
        f"<tbody>{''.join(body)}</tbody></table></div>"
    )


# --- 5. ranked bars (single series) -----------------------------------------

def ranked_bars(
    df: pd.DataFrame,
    label_col: str,
    value_col: str,
    currency: str,
    sublabel_col: str | None = None,
    tip_col: str | None = None,
) -> str:
    """One series, ranked, horizontal. Nominal categories, so one colour for all.

    Colouring each bar darker-where-bigger would double-encode length as hue and
    burn the only free channel on information the bar already carries.
    """
    row_h, label_w = 34.0, 178.0
    box = Box(
        width=920,
        height=row_h * len(df) + 70,
        left=label_w,
        right=104,
        top=20,
        bottom=44,
    )
    lo, hi, step = _nice_axis(0.0, float(df[value_col].max()), 4)

    def X(v: float) -> float:
        return _lin(v, lo, hi, box.x0, box.x1)

    parts = [_svg_open(
        box,
        "Order-level cost by activity",
        "Total order-level cost carried by this slice of the book, by activity.",
    )]
    value = lo
    while value <= hi + step / 1000:
        x = X(value)
        parts.append(
            f'<line class="grid" x1="{x:.1f}" x2="{x:.1f}" y1="{box.y0:.1f}" '
            f'y2="{box.y1:.1f}"/>'
            f'<text class="tick" x="{x:.1f}" y="{box.y1 + 22:.1f}" '
            f'text-anchor="middle">{esc(compact(value, currency))}</text>'
        )
        value += step

    bar_h = min(BAR_MAX, row_h - 12)
    for i, row in enumerate(df.itertuples()):
        cy = box.y0 + row_h * (i + 0.5)
        y = cy - bar_h / 2
        value = float(getattr(row, value_col))
        w = max(X(value) - X(0.0), 1.5)
        tip = str(getattr(row, tip_col)) if tip_col else (
            f"{getattr(row, label_col)}\n{money(value, currency)}"
        )
        parts.append(
            f'<path class="bar pos" d="{_bar_path(X(0.0), y, w, bar_h, "right")}" '
            f'tabindex="0" data-tip="{esc(tip)}" aria-label="{esc(tip)}"/>'
        )
        parts.append(
            f'<text class="row-label" x="{box.x0 - 12:.1f}" '
            f'y="{cy + (0 if sublabel_col is None else -2):.1f}" text-anchor="end">'
            f'{esc(_fit(str(getattr(row, label_col)), 26))}</text>'
        )
        if sublabel_col is not None:
            parts.append(
                f'<text class="row-sublabel" x="{box.x0 - 12:.1f}" y="{cy + 13:.1f}" '
                f'text-anchor="end">{esc(getattr(row, sublabel_col))}</text>'
            )
        parts.append(
            f'<text class="value-label" x="{box.x1 + 10:.1f}" y="{cy + 4:.1f}">'
            f'{esc(compact(value, currency))}</text>'
        )

    parts.append(
        f'<line class="baseline" x1="{X(0):.1f}" x2="{X(0):.1f}" y1="{box.y0:.1f}" '
        f'y2="{box.y1:.1f}"/>'
    )
    parts.append("</svg>")
    return "".join(parts)
