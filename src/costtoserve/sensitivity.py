"""One-way sensitivity: move one judgement at a time, re-run everything.

Allocation results are often presented as if they were measurements. They are
not -- they are the output of a handful of choices about drivers and pool
boundaries. The tornado exists to say, out loud, which of those choices the
answer actually depends on. If the recommendation survives every bar, it is
safe; if it flips inside one bar, the first piece of work is to go and measure
that assumption, not to present the number.
"""

from __future__ import annotations

from dataclasses import dataclass, asdict

import pandas as pd

from costtoserve import engine, metrics
from costtoserve.config import Assumption, Config


@dataclass
class SensitivityRow:
    label: str
    key: str
    target: str
    why: str
    base_input: str
    low_input: str
    high_input: str
    low_kpi: float
    high_kpi: float
    low_delta: float
    high_delta: float
    swing: float


def _kpi_for(
    orders: pd.DataFrame, customers: pd.DataFrame, config: Config, kpi_fn
) -> float:
    return float(kpi_fn(engine.run(orders, customers, config)))


def tornado(
    orders: pd.DataFrame,
    customers: pd.DataFrame,
    config: Config,
    kpi_name: str | None = None,
) -> tuple[pd.DataFrame, float, dict]:
    """Return (rows sorted by swing, base KPI value, KPI metadata)."""
    kpi_name = kpi_name or config.kpi
    kpi_fn, kpi_format, kpi_label = metrics.resolve_kpi(kpi_name)

    base = _kpi_for(orders, customers, config, kpi_fn)

    rows: list[SensitivityRow] = []
    for assumption in config.assumptions:
        low = _run_side(orders, customers, config, assumption, assumption.low, kpi_fn, base)
        high = _run_side(orders, customers, config, assumption, assumption.high, kpi_fn, base)
        rows.append(
            SensitivityRow(
                label=assumption.label,
                key=assumption.key,
                target=assumption.target,
                why=assumption.why,
                base_input=str(assumption.base),
                low_input=str(assumption.low),
                high_input=str(assumption.high),
                low_kpi=low,
                high_kpi=high,
                low_delta=low - base,
                high_delta=high - base,
                swing=abs(high - low),
            )
        )

    df = pd.DataFrame([asdict(r) for r in rows])
    if not df.empty:
        df = df.sort_values("swing", ascending=False).reset_index(drop=True)
    meta = {"name": kpi_name, "format": kpi_format, "label": kpi_label}
    return df, base, meta


def _run_side(orders, customers, config, assumption: Assumption, value, kpi_fn, base):
    if value == assumption.base:
        return base
    return _kpi_for(orders, customers, config.apply_override(assumption, value), kpi_fn)
