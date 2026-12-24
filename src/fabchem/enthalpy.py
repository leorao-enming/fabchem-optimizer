"""Molar enthalpies of IPA and water (ADR 0002), zero = pure liquid at 298.15 K.

Every function takes the exponential to use as an argument, so the same expression serves
floats (`math.exp`) and Pyomo variables (`pyomo.environ.exp`). No excess enthalpy, no
pressure dependence. `fabchem.verify` does not import this module: it has its own version.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

T_REF = 298.15  # K

# NIST WebBook SRD 69, saturated water, kJ/mol at (283.15, 343.15, 403.15) K
_WATER_T = (283.15, 343.15, 403.15)
_WATER_LIQ = (0.757024, 5.27965, 9.84325)
_WATER_VAP = (45.3842, 47.3098, 49.0030)

# IPA: Majer & Svoboda 1985 heat of vaporization (298-380 K); TRC 1997 ideal-gas Cp
IPA_DHVAP_RANGE = (298.0, 380.0)
_IPA_A, _IPA_ALPHA, _IPA_BETA, _IPA_TC = 53.38e3, -0.708, 0.6538, 508.3
_IPA_CP_298, _IPA_CP_400 = 89.32, 112.15

# Non-volatile residue: heat capacity of liquid water at 298.15 K (upper bound, ADR 0002)
CP_NONVOLATILE = 75.3326 / 18.01528e-3  # J/(kg K)


def _quadratic(T: Any, values: tuple[float, float, float]) -> Any:
    t0, t1, t2 = _WATER_T
    f0, f1, f2 = values
    d1 = (f1 - f0) / (t1 - t0)
    d2 = ((f2 - f1) / (t2 - t1) - d1) / (t2 - t0)
    return 1e3 * (f0 + (T - t0) * (d1 + d2 * (T - t1)))


_WATER_ZERO = _quadratic(T_REF, _WATER_LIQ)


def ipa_dhvap(T: Any, exp: Callable[[Any], Any]) -> Any:
    tr = T / _IPA_TC
    return _IPA_A * exp(-_IPA_ALPHA * tr) * (1 - tr) ** _IPA_BETA


def _ipa_gas_sensible(T: Any) -> Any:
    slope = (_IPA_CP_400 - _IPA_CP_298) / (400.0 - T_REF)
    return _IPA_CP_298 * (T - T_REF) + 0.5 * slope * (T - T_REF) ** 2


def h_vap(comp: str, T: Any, exp: Callable[[Any], Any]) -> Any:
    """Vapor molar enthalpy [J/mol]."""
    if comp == "water":
        return _quadratic(T, _WATER_VAP) - _WATER_ZERO
    import math

    return ipa_dhvap(T_REF, math.exp) + _ipa_gas_sensible(T)


def h_liq(comp: str, T: Any, exp: Callable[[Any], Any]) -> Any:
    """Liquid molar enthalpy [J/mol]."""
    if comp == "water":
        return _quadratic(T, _WATER_LIQ) - _WATER_ZERO
    return h_vap("ipa", T, exp) - ipa_dhvap(T, exp)


def h_nonvolatile(T: Any) -> Any:
    """Residue enthalpy [J/kg]."""
    return CP_NONVOLATILE * (T - T_REF)
