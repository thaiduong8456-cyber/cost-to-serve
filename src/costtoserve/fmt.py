"""Number and text formatting shared by the report and the CLI."""

from __future__ import annotations

import html

CURRENCY_SYMBOL = {"GBP": "£", "USD": "$", "EUR": "€", "JPY": "¥"}
_SCALES = ((1e9, "bn"), (1e6, "M"), (1e3, "k"))


def symbol(currency: str) -> str:
    return CURRENCY_SYMBOL.get(currency, currency + " ")


def money(value: float, currency: str = "GBP", dp: int = 0) -> str:
    """Full precision, with thousands separators: -£1,234,567."""
    sign = "-" if value < 0 else ""
    return f"{sign}{symbol(currency)}{abs(value):,.{dp}f}"


def compact(value: float, currency: str = "GBP") -> str:
    """Display scale for headline figures: £35.9M, -£627k, £412."""
    sign = "-" if value < 0 else ""
    magnitude = abs(value)
    for cut, suffix in _SCALES:
        if magnitude >= cut:
            scaled = magnitude / cut
            dp = 1 if scaled < 100 else 0
            return f"{sign}{symbol(currency)}{scaled:,.{dp}f}{suffix}"
    return f"{sign}{symbol(currency)}{magnitude:,.0f}"


def pct(value: float, dp: int = 1) -> str:
    return f"{value * 100:.{dp}f}%"


def number(value: float, dp: int = 0) -> str:
    return f"{value:,.{dp}f}"


def esc(text: object) -> str:
    return html.escape(str(text), quote=True)
