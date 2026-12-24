"""Molar enthalpies of IPA and water (ADR 0002, ADR 0004). Zero: pure liquid, 298.15 K.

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

# IPA liquid heat capacity, J/mol/K: cubic through the recommended saturation values of
# Zabransky et al. at these temperatures (ADR 0004; within 0.33 % of them over 280-405 K)
_IPA_CP_T = (280.0, 320.0, 360.0, 405.0)
_IPA_CP = (141.829, 173.206, 205.951, 233.880)

# IPA: Majer & Svoboda 1985 heat of vaporization (298-380 K)
IPA_DHVAP_RANGE = (298.0, 380.0)
_IPA_A, _IPA_ALPHA, _IPA_BETA, _IPA_TC = 53.38e3, -0.708, 0.6538, 508.3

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


def _divided_differences(xs: tuple[float, ...], ys: tuple[float, ...]) -> list[float]:
    c = list(ys)
    for k in range(1, len(xs)):
        for i in range(len(xs) - 1, k - 1, -1):
            c[i] = (c[i] - c[i - 1]) / (xs[i] - xs[i - k])
    return c


def _power_coefficients() -> tuple[float, ...]:
    """Coefficients of Cp in powers of (T - T_REF), lowest first."""
    newton = _divided_differences(_IPA_CP_T, _IPA_CP)
    poly = [newton[-1]]
    for k in range(len(newton) - 2, -1, -1):  # poly * (u + T_REF - T_k) + newton[k]
        shift = T_REF - _IPA_CP_T[k]
        poly = [
            (poly[i] * shift if i < len(poly) else 0.0) + (poly[i - 1] if i else newton[k])
            for i in range(len(poly) + 1)
        ]
    return tuple(poly)


_IPA_CP_POLY = _power_coefficients()


def _ipa_liquid(T: Any) -> Any:
    u = T - T_REF
    return sum(c * u ** (i + 1) / (i + 1) for i, c in enumerate(_IPA_CP_POLY))


def h_vap(comp: str, T: Any, exp: Callable[[Any], Any]) -> Any:
    """Vapor molar enthalpy [J/mol]."""
    if comp == "water":
        return _quadratic(T, _WATER_VAP) - _WATER_ZERO
    return _ipa_liquid(T) + ipa_dhvap(T, exp)


def h_liq(comp: str, T: Any, exp: Callable[[Any], Any]) -> Any:
    """Liquid molar enthalpy [J/mol]."""
    if comp == "water":
        return _quadratic(T, _WATER_LIQ) - _WATER_ZERO
    return _ipa_liquid(T)


def h_nonvolatile(T: Any) -> Any:
    """Residue enthalpy [J/kg]."""
    return CP_NONVOLATILE * (T - T_REF)
