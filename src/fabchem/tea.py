"""Screening-level cost model (ADR 0005). All values come from `configs/cost_basis.json`.

`annual_cost` works on floats and on Pyomo expressions: the optimizer and the reported result
use the same equations, and `fabchem.verify` recomputes them separately.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

BASIS_PATH = Path(__file__).resolve().parents[2] / "configs" / "cost_basis.json"

# What the cost model needs to know about a design. kg/h, kW, m2.
QUANTITIES = (
    "feed_kg_h",
    "distillate_kg_h",
    "overhead_vapor_kg_h",
    "stages",
    "area_m2",
    "permeate_kg_h",
    "waste_kg_h",
    "ipa_lost_kg_h",
    "heating_kW",
    "cooling_water_kW",
    "chilling_kW",
)


@lru_cache(maxsize=1)
def cost_basis() -> dict[str, Any]:
    """The versioned cost basis. Treat as read-only."""
    return json.loads(BASIS_PATH.read_text(encoding="utf-8"))


def base_values(overrides: Mapping[str, float] | None = None) -> dict[str, float]:
    return {**{k: v["value"] for k, v in cost_basis()["values"].items()}, **(overrides or {})}


def capital_recovery(rate: Any, years: Any) -> Any:
    return rate / (1.0 - (1.0 + rate) ** (-years))


def vacuum_pump(area: Any) -> tuple[Any, float]:
    """(air leak in kg/h, permeate pressure in torr): source Eq. 2."""
    from fabchem.scenario import frozen_c3

    torr = frozen_c3()["dehydrator"]["vacuum_kPa"] * 760.0 / 101.325
    ln_p = math.log(torr)
    volume_ft3 = cost_basis()["vacuum"]["module_volume_m3_per_m2"] * area * 35.3147
    lb_h = 5.0 + (0.0298 + 0.03088 * ln_p - 0.0005733 * ln_p**2) * volume_ft3**0.66
    return lb_h * 0.45359237, torr


def annual_cost(q: Mapping[str, Any], v: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Itemized annual cost in EUR/yr. `v`: a full set of values, default the cost basis."""
    v = v or base_values()
    eq = cost_basis()["equipment"]

    def scaled(name: str, capacity: Any) -> Any:
        e = eq[name]
        return e["cost"] * (capacity / e["capacity"]) ** e["exponent"] * e["install"]

    area = q["area_m2"] / v["flux_factor"]
    leak, torr = vacuum_pump(area)
    kPa = torr * 101.325 / 760.0
    column = (v["column_fixed"] + v["column_per_vapor"] * q["overhead_vapor_kg_h"]) * (
        q["stages"] / 10.0
    ) ** v["column_stage_exponent"]
    installed = {
        "column": column * eq["column"]["install"],
        "preheater": scaled("heater", q["feed_kg_h"]) if q["feed_kg_h"] else 0.0,
        "feed_pump": scaled("pump", q["distillate_kg_h"]),
        "dehydrator_heater": scaled("heater", q["distillate_kg_h"]),
        "interstage_heater": scaled("interstage_heater", q["permeate_kg_h"]),
        "permeate_condenser": scaled("permeate_condenser", q["permeate_kg_h"]),
        "membrane_modules": v["module_price"] * area * eq["module"]["install"],
        "vacuum_pump": scaled("vacuum_pump", leak / kPa),
        "chiller": scaled("chiller", q["chilling_kW"]),
    }
    to_plant = (
        (1.0 + v["offsites"]) * (1.0 + v["engineering"] + v["contingency"]) * v["capex_factor"]
    )
    plant = {k: c * to_plant for k, c in installed.items()}
    long, chill, short = (
        capital_recovery(v["wacc"], v[k]) for k in ("plant_life", "chiller_life", "membrane_life")
    )
    capital = {k: c * long for k, c in plant.items()}
    capital["chiller"] = plant["chiller"] * chill
    share = v["membrane_share"]
    capital["membrane_modules"] = plant["membrane_modules"] * (share * short + (1 - share) * long)

    h = v["operating_hours"]
    size = leak / 0.45359237 / torr  # lb/h/torr
    power_kW = q["chilling_kW"] / v["chiller_cop"] + 3.974 * size**0.963
    use = {
        "steam_t_yr": q["heating_kW"] * 3.6 * h / v["steam_latent"],
        "electricity_MWh_yr": power_kW * h / 1e3,
        "cooling_water_m3_yr": q["cooling_water_kW"] * 3.6 * h / v["cooling_water_heat"],
    }
    # a lower flux at the same separation needs more area, which passes more IPA
    extra_ipa = _ipa_flux() * (area - q["area_m2"])
    operating = {
        "steam": use["steam_t_yr"] * v["steam_price"],
        "electricity": use["electricity_MWh_yr"] * v["electricity_price"],
        "cooling_water": use["cooling_water_m3_yr"] * v["cooling_water_price"],
        "waste": q["waste_kg_h"] / 1e3 * h * v["waste_price"],
        "labor": v["labor"],
        "insurance_maintenance": v["insurance_maintenance"] * sum(plant.values()),
    }
    out: dict[str, Any] = {
        "capital_items": capital,
        "operating_items": operating,
        "utilities": use,
        "plant_cost_EUR": sum(plant.values()),
        "capital_EUR_yr": sum(capital.values()),
        "operating_EUR_yr": sum(operating.values()),
        "ipa_loss_EUR_yr": (q["ipa_lost_kg_h"] + extra_ipa) / 1e3 * h * v["ipa_price"],
    }
    out["tac_EUR_yr"] = out["capital_EUR_yr"] + out["operating_EUR_yr"]
    out["tac_with_loss_EUR_yr"] = out["tac_EUR_yr"] + out["ipa_loss_EUR_yr"]
    return out


def _ipa_flux() -> float:
    from fabchem.scenario import frozen_c3

    return frozen_c3()["dehydrator"]["ipa_flux_kg_m2_h"]


def quantities(result: Mapping[str, Any]) -> dict[str, float]:
    """Cost-model inputs from a RunResult dictionary."""
    s, d, col = result["streams"], result["duties_kW"], result["column"]
    dist = s["distillate"]["total_kg_h"]
    return {
        "feed_kg_h": s["feed"]["total_kg_h"],
        "distillate_kg_h": dist,
        "overhead_vapor_kg_h": (col["reflux_ratio"] + 1.0) * dist,
        "stages": len(col["stages"]) + 1.0,  # trays, reboiler, condenser
        "area_m2": result["dehydrator"]["area_m2"],
        "permeate_kg_h": s["permeate_condensate"]["total_kg_h"],
        "waste_kg_h": s["permeate_condensate"]["total_kg_h"] + s["bottoms"]["total_kg_h"],
        "ipa_lost_kg_h": s["permeate_condensate"]["kg_h"]["ipa"] + s["bottoms"]["kg_h"]["ipa"],
        "heating_kW": sum(
            d[k]
            for k in (
                "preheater",
                "reboiler",
                "dehydrator_feed_heater",
                "dehydrator_interstage_heat",
            )
        ),
        "cooling_water_kW": -d["condenser"],
        "chilling_kW": -d["permeate_condenser"],
    }
