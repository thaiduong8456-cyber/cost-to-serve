"""Configuration: cost pools, driver parameters, segmentation, assumption ranges.

The config object is immutable-by-convention: `apply_override` returns a deep
copy with one assumption moved, which is what the sensitivity run needs. Nothing
mutates the baseline.
"""

from __future__ import annotations

import copy
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from costtoserve import drivers


@dataclass
class Pool:
    """One activity cost pool read off the P&L."""

    key: str
    label: str
    cost: float
    driver: str
    level: str
    attributable_share: float = 1.0

    def __post_init__(self) -> None:
        declared_level, _ = drivers.resolve(self.driver)
        if declared_level != self.level:
            raise ValueError(
                f"Pool {self.key!r} is configured at {self.level!r} level but driver "
                f"{self.driver!r} is a {declared_level!r}-level driver. A "
                f"customer-sustaining cost pushed to order level overstates the cost "
                f"of large orders; fix the config rather than the driver."
            )
        if not 0.0 <= self.attributable_share <= 1.0:
            raise ValueError(
                f"Pool {self.key!r}: attributable_share must be in [0, 1], "
                f"got {self.attributable_share}"
            )

    @property
    def attributable_cost(self) -> float:
        return self.cost * self.attributable_share

    @property
    def unallocated_cost(self) -> float:
        return self.cost * (1.0 - self.attributable_share)


@dataclass
class Assumption:
    """One analyst judgement, with the range it could defensibly take."""

    key: str
    target: str
    label: str
    low: Any
    base: Any
    high: Any
    why: str = ""

    VALID_KEYS = (
        "pool_cost",
        "zone_factor",
        "driver_swap",
        "attributable_share",
        "cogs_factor",
    )

    def __post_init__(self) -> None:
        if self.key not in self.VALID_KEYS:
            raise ValueError(
                f"Assumption {self.label!r}: unknown key {self.key!r}. "
                f"Valid keys: {self.VALID_KEYS}"
            )


@dataclass
class Segmentation:
    revenue_quantile: float = 0.6
    net_margin_floor: float = 0.0
    labels: dict[str, str] = field(default_factory=dict)


@dataclass
class Config:
    meta: dict[str, Any]
    pools: dict[str, Pool]
    driver_params: dict[str, dict]
    segmentation: Segmentation
    assumptions: list[Assumption]
    kpi: str = "profit_destroyed"
    cogs_factor: float = 1.0

    @property
    def currency(self) -> str:
        return self.meta.get("currency", "GBP")

    def total_pool_cost(self) -> float:
        return sum(p.cost for p in self.pools.values())

    def apply_override(self, assumption: Assumption, value: Any) -> "Config":
        """Return a deep copy of this config with one assumption moved."""
        cfg = copy.deepcopy(self)
        key, target = assumption.key, assumption.target

        if key == "pool_cost":
            cfg._pool(target).cost *= float(value)
        elif key == "attributable_share":
            pool = cfg._pool(target)
            cfg.pools[target] = Pool(
                key=pool.key,
                label=pool.label,
                cost=pool.cost,
                driver=pool.driver,
                level=pool.level,
                attributable_share=float(value),
            )
        elif key == "driver_swap":
            pool = cfg._pool(target)
            cfg.pools[target] = Pool(
                key=pool.key,
                label=pool.label,
                cost=pool.cost,
                driver=str(value),
                level=pool.level,
                attributable_share=pool.attributable_share,
            )
        elif key == "zone_factor":
            zones = cfg.driver_params.setdefault("freight_units", {}).setdefault(
                "zone_factors", {}
            )
            if target not in zones:
                raise KeyError(f"No zone {target!r} to override; have {sorted(zones)}")
            zones[target] = float(value)
        elif key == "cogs_factor":
            cfg.cogs_factor = float(value)
        else:  # pragma: no cover -- guarded by Assumption.__post_init__
            raise ValueError(f"Unhandled assumption key {key!r}")

        return cfg

    def _pool(self, key: str) -> Pool:
        try:
            return self.pools[key]
        except KeyError:
            raise KeyError(
                f"No pool {key!r} to override; have {sorted(self.pools)}"
            ) from None


def load_config(path: str | Path) -> Config:
    raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))

    pools = {
        key: Pool(
            key=key,
            label=spec.get("label", key),
            cost=float(spec["cost"]),
            driver=spec["driver"],
            level=spec["level"],
            attributable_share=float(spec.get("attributable_share", 1.0)),
        )
        for key, spec in raw.get("pools", {}).items()
    }
    if not pools:
        raise ValueError(f"{path}: no [pools.*] defined -- nothing to allocate.")

    sens = raw.get("sensitivity", {})
    assumptions = [Assumption(**a) for a in sens.get("assumptions", [])]

    seg_raw = raw.get("segmentation", {})
    segmentation = Segmentation(
        revenue_quantile=float(seg_raw.get("revenue_quantile", 0.6)),
        net_margin_floor=float(seg_raw.get("net_margin_floor", 0.0)),
        labels=seg_raw.get("labels", {}),
    )

    return Config(
        meta=raw.get("meta", {}),
        pools=pools,
        driver_params=raw.get("drivers", {}),
        segmentation=segmentation,
        assumptions=assumptions,
        kpi=sens.get("kpi", "profit_destroyed"),
    )
