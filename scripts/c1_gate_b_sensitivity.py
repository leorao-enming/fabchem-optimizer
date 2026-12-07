"""Recheck the frozen Gate B and compare the two C1 parameter sources.

Gate B inputs and thresholds stay in the original, unchanged cross-check.
This script compares an independent scalar NRTL/bisection implementation
point by point against that implementation. The two-set envelope is a
parameter sensitivity, not an uncertainty interval or a new gate.
"""

from __future__ import annotations

import json
from math import exp
from statistics import fmean

from c1_nrtl_crosscheck import MAD_T_LIMIT, MAD_Y_LIMIT, bubble, load, psat_wagner, tau_marzal

from fabchem.ipa_water import BARBIERI_2024, MARZAL_1996_60, MW, NRTLSet, psat

AGREEMENT_T_K = 1e-8
AGREEMENT_Y = 1e-9
GRID = tuple(i / 100 for i in range(1, 100))


def _bisect(f, lo: float, hi: float) -> float:
    fl, fh = f(lo), f(hi)
    if fl * fh >= 0:
        raise ValueError(f"root not bracketed: {lo}, {hi}")
    for _ in range(48):
        mid = (lo + hi) / 2
        fm = f(mid)
        if fl * fm <= 0:
            hi = mid
        else:
            lo, fl = mid, fm
    return (lo + hi) / 2


def scalar_bubble(x_ipa: float, pressure_pa: float, params: NRTLSet) -> tuple[float, float]:
    """General NRTL summation (not the original closed-form binary expression)."""
    x = (x_ipa, 1 - x_ipa)

    def partials(t: float) -> tuple[float, float]:
        tau12, tau21 = params.tau(t)
        tau = ((0.0, tau12), (tau21, 0.0))
        g = tuple(tuple(exp(-params.alpha * v) for v in row) for row in tau)
        denom = [sum(x[k] * g[k][j] for k in range(2)) for j in range(2)]
        col = [sum(x[k] * tau[k][j] * g[k][j] for k in range(2)) / denom[j] for j in range(2)]
        ln = [
            col[i] + sum(x[j] * g[i][j] * (tau[i][j] - col[j]) / denom[j] for j in range(2))
            for i in range(2)
        ]
        vap = psat(t)
        return x[0] * exp(ln[0]) * float(vap[0]), x[1] * exp(ln[1]) * float(vap[1])

    temp = _bisect(lambda t: sum(partials(t)) - pressure_pa, 300.0, 400.0)
    return temp, partials(temp)[0] / pressure_pa


def _gate_b() -> dict:
    rows = load("barbieri2024_60kpa.csv")
    if not rows or any(p != 60 for p, *_ in rows):
        raise ValueError("unexpected Gate B pressure or empty benchmark")
    deltas, residuals = [], []
    for p, t_obs, x, y_obs in rows:
        t_ref, y_ref = bubble(x, p * 1000, tau_marzal(60), MARZAL_1996_60.alpha, psat_wagner)
        t_new, y_new = scalar_bubble(x, p * 1000, MARZAL_1996_60)
        deltas.append((abs(t_new - t_ref), abs(y_new - y_ref)))
        residuals.append((abs(t_new - t_obs), abs(y_new - y_obs)))
    dt, dy = (max(v) for v in zip(*deltas, strict=True))
    mt, my = (fmean(v) for v in zip(*residuals, strict=True))
    return {
        "n_interior": len(rows),
        "mad_t_K": mt,
        "mad_y_ipa": my,
        "limit_t_K": MAD_T_LIMIT,
        "limit_y_ipa": MAD_Y_LIMIT,
        "verdict": "PASS" if mt <= MAD_T_LIMIT and my <= MAD_Y_LIMIT else "FAIL",
        "independent_agrees": dt <= AGREEMENT_T_K and dy <= AGREEMENT_Y,
        "max_reference_delta_t_K": dt,
        "max_reference_delta_y_ipa": dy,
    }


def _sensitivity(pressure_kpa: int) -> dict:
    p = pressure_kpa * 1000.0
    a, b = BARBIERI_2024, MARZAL_1996_60
    rows = [(x, scalar_bubble(x, p, a), scalar_bubble(x, p, b)) for x in GRID]
    for _, (t_a, y_a), (t_b, y_b) in rows:
        if not (300 < t_a < 400 and 300 < t_b < 400 and 0 < y_a < 1 and 0 < y_b < 1):
            raise ValueError("nonphysical sensitivity prediction")

    azeos = {}
    for params in (a, b):
        x = _bisect(lambda x, params=params: scalar_bubble(x, p, params)[1] - x, 0.4, 0.95)
        t, _ = scalar_bubble(x, p, params)
        wt = x * MW["ipa"] / (x * MW["ipa"] + (1 - x) * MW["water"])
        azeos[params.key] = {"x_ipa": x, "T_K": t, "wt_pct_ipa": 100 * wt}

    td = [(abs(t_a - t_b), x) for x, (t_a, _), (t_b, _) in rows]
    yd = [(abs(y_a - y_b), x) for x, (_, y_a), (_, y_b) in rows]
    return {
        "pressure_kpa": pressure_kpa,
        "marzal_extrapolation": pressure_kpa != 60,
        "n_grid": len(rows),
        "max_abs_delta_T_K": max(td)[0],
        "max_delta_T_at_x": max(td)[1],
        "max_abs_delta_y_ipa": max(yd)[0],
        "max_delta_y_at_x": max(yd)[1],
        "azeotropes": azeos,
    }


def main() -> int:
    verified = _gate_b()
    report = {"gate_b": verified, "sensitivity": [_sensitivity(p) for p in (60, 80)]}
    print(json.dumps(report, indent=2))
    # A reproduced Gate B failure is evidence, not a verification command failure.
    return 0 if verified["independent_agrees"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
