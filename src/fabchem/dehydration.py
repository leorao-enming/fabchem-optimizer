"""Fitted water-flux law for the reduced-order dehydration unit (ADR 0005, basis "c3").

The functions take `exp` and `log` as arguments and work on floats and Pyomo expressions.
One membrane at 130 C and 20 mbar: a reduced-order model, not a membrane design.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from fabchem.ipa_water import MW, NRTL_SETS, psat
from fabchem.scenario import frozen_c3

# 16-point Gauss-Legendre rule on [-1, 1], positive half: (node, weight)
_GAUSS = (
    (0.09501250983763744, 0.1894506104550685),
    (0.2816035507792589, 0.1826034150449236),
    (0.4580167776572274, 0.1691565193950025),
    (0.6178762444026438, 0.1495959888165767),
    (0.7554044083550030, 0.1246289712555339),
    (0.8656312023878318, 0.0951585116824928),
    (0.9445750230732326, 0.0622535239386479),
    (0.9894009349916499, 0.0271524594117541),
)


def water_partial_pressure_kPa(w_water: Any, nrtl_set: str, exp: Callable[[Any], Any]) -> Any:
    """x gamma Psat of water at the membrane temperature, from its mass fraction."""
    p = NRTL_SETS[nrtl_set]
    T = frozen_c3()["dehydrator"]["operating_T_K"]
    n_w, n_i = w_water / MW["water"], (1.0 - w_water) / MW["ipa"]
    xw = n_w / (n_w + n_i)
    xi = 1.0 - xw
    t_iw, t_wi = p.a[0] + p.b[0] / T, p.a[1] + p.b[1] / T
    g_iw, g_wi = math.exp(-p.alpha * t_iw), math.exp(-p.alpha * t_wi)
    ln_gamma = xi**2 * (t_iw * (g_iw / (xw + xi * g_iw)) ** 2 + t_wi * g_wi / (xi + xw * g_wi) ** 2)
    return xw * exp(ln_gamma) * float(psat(T)[1]) / 1e3


def local_flux(w_water: Any, nrtl_set: str, exp: Any, log: Any) -> Any:
    """Water flux, kg/m2/h, at a local water mass fraction."""
    cfg = frozen_c3()["dehydrator"]
    p = cfg["parameters"][nrtl_set]
    driving = water_partial_pressure_kPa(w_water, nrtl_set, exp) - cfg["vacuum_kPa"]
    return p["Q5"] * exp(p["n"] * log(w_water / 0.05)) * driving


def average_flux(w_in: Any, w_out: Any, nrtl_set: str, exp: Any, log: Any) -> Any:
    """Water removed / area for plug flow from w_in to w_out at constant IPA."""
    half, mid = 0.5 * log(w_in / w_out), 0.5 * log(w_in * w_out)
    area = 0.0  # per kg/h of IPA; integration variable ln w, d(w/(1-w)) = w/(1-w)^2 d ln w
    for node, weight in _GAUSS:
        for s in (-node, node):
            w = exp(mid + half * s)
            area += weight * half * w / (1.0 - w) ** 2 / local_flux(w, nrtl_set, exp, log)
    return (w_in / (1.0 - w_in) - w_out / (1.0 - w_out)) / area


def permeate_water(flux: Any) -> Any:
    """Water mass fraction of the permeate."""
    return flux / (flux + frozen_c3()["dehydrator"]["ipa_flux_kg_m2_h"])
