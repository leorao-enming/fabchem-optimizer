"""Service-layer data types: `Scenario` in, `RunResult` out (Overview 5.2).

Limits, tolerances and the scenario list come from `configs/c2/frozen.json`, which was
committed before the first flowsheet run.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field, fields
from functools import lru_cache
from pathlib import Path
from typing import Any

FROZEN_PATH = Path(__file__).resolve().parents[2] / "configs" / "c2" / "frozen.json"
FROZEN_C3_PATH = Path(__file__).resolve().parents[2] / "configs" / "c3" / "frozen.json"


@lru_cache(maxsize=1)
def frozen() -> dict[str, Any]:
    """The frozen Gate C2 configuration. Treat as read-only."""
    return json.loads(FROZEN_PATH.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def frozen_c3() -> dict[str, Any]:
    """The frozen Gate C3 configuration. Treat as read-only."""
    return json.loads(FROZEN_C3_PATH.read_text(encoding="utf-8"))


def tea_override_problems(overrides: dict[str, float]) -> list[str]:
    from fabchem.tea import base_values  # tea reads this module's configuration

    out = [f"unknown cost value {k!r}" for k in overrides if k not in base_values()]
    return out + [f"cost value {k}={v} is negative" for k, v in overrides.items() if not v >= 0]


@dataclass(frozen=True)
class Scenario:
    """One operating point. Mass fractions are of the total feed for the feed, and
    non-volatile-free for column products. `Scenario.baseline()` is the frozen baseline."""

    feed_kg_h: float
    ipa_wt: float
    water_wt: float
    nonvolatile_wt: float
    feed_T_K: float
    column_pressure_kPa: float
    nrtl_set: str
    n_trays: int
    feed_tray: int  # counted from the top, 1-based
    feed_subcooling_K: float
    column_spec: str  # "composition" or "operation"
    distillate_ipa_wt: float | None
    bottoms_ipa_wt: float | None
    reflux_ratio: float | None
    distillate_kg_h: float | None
    product_ipa_wt: float
    pervaporation_case: str
    dehydrator_out_of_range: str = "reject"  # "flag" only for the parameter comparison
    basis: str = "c2"  # "c2": tabulated dehydration, no cost; "c3": flux law and cost
    cost_overrides: dict[str, float] = field(default_factory=dict)  # values of cost_basis.json

    @classmethod
    def baseline(cls, **overrides: Any) -> Scenario:
        return cls(**{**frozen()["baseline"], **overrides})

    def problems(self) -> list[str]:
        """Reasons this input is outside the frozen bounds (empty if acceptable)."""
        if self.basis not in ("c2", "c3"):
            return [f"unknown basis={self.basis!r}"]
        out = []
        cfg = frozen_c3() if self.basis == "c3" else frozen()
        for name, (lo, hi) in cfg["scenario_bounds"].items():
            v = getattr(self, name)
            if v is None:
                continue
            if not lo <= v <= hi:  # also catches NaN
                out.append(f"{name}={v} outside [{lo}, {hi}]")
        if not abs(self.ipa_wt + self.water_wt + self.nonvolatile_wt - 1.0) <= 1e-9:
            out.append("feed mass fractions do not sum to 1")
        if not 1 < self.feed_tray <= self.n_trays:
            out.append(f"feed_tray={self.feed_tray} outside 2..{self.n_trays}")
        if self.nrtl_set not in frozen()["nrtl_applicability"]:
            out.append(f"nrtl_set={self.nrtl_set!r} has no frozen applicability range")
        if self.pervaporation_case not in frozen()["dehydrator"]["cases"]:
            out.append(f"unknown pervaporation_case={self.pervaporation_case!r}")
        out += tea_override_problems(self.cost_overrides)
        if self.basis == "c3":
            if self.nrtl_set not in cfg["dehydrator"]["parameters"]:
                out.append(f"no flux law for nrtl_set={self.nrtl_set!r}")
            if self.pervaporation_case != "20mbar" or self.dehydrator_out_of_range != "reject":
                out.append("basis 'c3' supports only 20mbar and dehydrator_out_of_range='reject'")
        if self.dehydrator_out_of_range not in ("reject", "flag"):
            out.append("dehydrator_out_of_range must be 'reject' or 'flag'")
        if self.column_spec == "composition":
            if self.distillate_ipa_wt is None or self.bottoms_ipa_wt is None:
                out.append("composition spec needs distillate_ipa_wt and bottoms_ipa_wt")
        elif self.column_spec == "operation":
            r, d = self.reflux_ratio, self.distillate_kg_h
            lo, hi = frozen()["solver"]["reflux_ratio_bounds"]
            if r is None or not lo <= r <= hi:
                out.append(f"operation spec needs reflux_ratio in [{lo}, {hi}]")
            if d is None or not 0 < d < self.feed_kg_h * (1 - self.nonvolatile_wt):
                out.append("operation spec needs 0 < distillate_kg_h < volatile feed")
        else:
            out.append(f"unknown column_spec={self.column_spec!r}")
        return out

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class RunResult:
    """Outcome of `simulate`. `status` is "success" or one of the frozen failure types.

    `streams`, `duties_kW`, `column` and `kpis` hold whatever was computed before a failure
    (for example the column, when only the dehydration unit is out of range).
    """

    status: str
    scenario: dict[str, Any]
    detail: str = ""
    streams: dict[str, dict[str, Any]] = field(default_factory=dict)
    duties_kW: dict[str, float] = field(default_factory=dict)
    column: dict[str, Any] = field(default_factory=dict)
    dehydrator: dict[str, float] = field(default_factory=dict)
    cost: dict[str, Any] = field(default_factory=dict)
    kpis: dict[str, float] = field(default_factory=dict)
    applicability: dict[str, Any] = field(default_factory=dict)
    solver: dict[str, Any] = field(default_factory=dict)
    verification: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    wall_time_s: float = 0.0

    @property
    def ok(self) -> bool:
        return self.status == "success"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> RunResult:
        return cls(**{f.name: d[f.name] for f in fields(cls) if f.name in d})
