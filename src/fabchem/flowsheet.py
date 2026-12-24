"""Baseline IPA/water flowsheet: `simulate(scenario) -> RunResult` (Gate C2).

feed -> preheater -> distillation -> near-azeotropic distillate + water-rich bottoms;
distillate -> feed heater -> REDUCED-ORDER dehydration -> 99.5 wt% IPA + permeate.

Preheater and column are solved simultaneously (`fabchem.column`). The dehydration section is
downstream with no recycle, so it is evaluated explicitly afterwards. It is a split block with
tabulated literature performance (ADR 0003), NOT a rigorous adsorption or membrane design.

"success" requires IPOPT to report optimal AND `fabchem.verify` to accept the finished result.
"""

from __future__ import annotations

import math
import time
from typing import Any

from fabchem import column, dehydration, tea
from fabchem.enthalpy import CP_NONVOLATILE, IPA_DHVAP_RANGE, h_liq, h_nonvolatile, h_vap
from fabchem.ipa_water import COMPONENTS, MW, NRTL_SETS
from fabchem.scenario import RunResult, Scenario, frozen, frozen_c3
from fabchem.verify import verify

DEHYDRATOR_LABEL = (
    "reduced-order separator (literature pervaporation split, ADR 0003); "
    "not a rigorous adsorption or membrane design"
)
DEHYDRATOR_LABEL_C3 = (
    "reduced-order separator (fitted pervaporation flux law, ADR 0005); "
    "not a rigorous adsorption or membrane design"
)
PV_PRESSURE_KPA = 600.0  # source raises the feed to 6 bar; pump work not modelled


class DehydratorOutOfRange(ValueError):
    """Feed or product composition outside the tabulated performance data."""


def _stream(phase: str, T: float, P_kPa: float, ipa: float, water: float, nv: float = 0.0) -> dict:
    total = ipa + water + nv
    kg = {"ipa": ipa, "water": water, "nonvolatile": nv}
    return {
        "phase": phase,
        "T_K": T,
        "P_kPa": P_kPa,
        "total_kg_h": total,
        "kg_h": kg,
        "wt_frac": {k: v / total for k, v in kg.items()},
    }


def _enthalpy_kW(s: dict) -> float:
    f = h_vap if s["phase"] == "vapor" else h_liq
    kg = s["kg_h"]
    watts = sum(kg[c] / MW[c] / 3600.0 * f(c, s["T_K"], math.exp) for c in COMPONENTS)
    return (watts + kg["nonvolatile"] / 3600.0 * h_nonvolatile(s["T_K"])) / 1e3


def permeate_water_fraction(feed_water: float, case: str, mode: str) -> tuple[float, bool]:
    """(permeate water mass fraction, extrapolated?) from the source's Table 9."""
    cfg = frozen()["dehydrator"]
    xs, ys = cfg["cases"][case]["feed_water_wt"], cfg["cases"][case]["permeate_water_wt"]
    slack = cfg["range_edge_slack"]
    if xs[0] - slack <= feed_water <= xs[-1] + slack:
        inside, w = True, min(max(feed_water, xs[0]), xs[-1])
    else:
        inside, w = False, feed_water
        lo, hi = cfg["flagged_extrapolation_feed_water_wt"]
        if mode != "flag" or len(xs) < 2 or not lo <= w <= hi:
            raise DehydratorOutOfRange(
                f"distillate water {100 * w:.2f} wt% outside the tabulated "
                f"{100 * xs[0]:g}-{100 * xs[-1]:g} wt% ({case})"
            )
    if len(xs) == 1:
        return ys[0], False
    k = 0
    while k < len(xs) - 2 and w > xs[k + 1]:
        k += 1
    return ys[k] + (ys[k + 1] - ys[k]) * (w - xs[k]) / (xs[k + 1] - xs[k]), not inside


def _flux_law(sc: Scenario, w_d: float, w_p: float) -> tuple[float, float]:
    """(average water flux, permeate water mass fraction) for basis "c3" (ADR 0005)."""
    lo, hi = frozen_c3()["dehydrator"]["local_water_wt_range"]
    if w_p < lo * (1 - 1e-9) or w_d > hi or w_p >= w_d:
        raise DehydratorOutOfRange(
            f"water {100 * w_d:.2f} -> {100 * w_p:.2f} wt% outside the {100 * lo:g}-{100 * hi:g} "
            "wt% covered by the flux data"
        )
    flux = dehydration.average_flux(w_d, w_p, sc.nrtl_set, math.exp, math.log)
    return flux, dehydration.permeate_water(flux)


def _dehydrate(sc: Scenario, res: RunResult) -> bool:
    """Add the dehydration streams and duties. Returns True if extrapolated."""
    cfg = frozen()["dehydrator"]
    if sc.basis == "c2" and (
        abs((1.0 - sc.product_ipa_wt) - cfg["product_water_wt"]) > cfg["range_edge_slack"]
    ):
        raise DehydratorOutOfRange(
            f"product {100 * sc.product_ipa_wt:g} wt% IPA: performance data exist only for "
            f"{100 * (1 - cfg['product_water_wt']):g} wt%"
        )
    d = res.streams["distillate"]
    ipa, water = d["kg_h"]["ipa"], d["kg_h"]["water"]
    w_d, w_p = water / (ipa + water), 1.0 - sc.product_ipa_wt
    flux, extrapolated = None, False
    if sc.basis == "c3":
        flux, w_perm = _flux_law(sc, w_d, w_p)
    else:
        w_perm, extrapolated = permeate_water_fraction(
            w_d, sc.pervaporation_case, sc.dehydrator_out_of_range
        )
    perm = (ipa + water) * (w_d - w_p) / (w_perm - w_p)
    perm_ipa, perm_w = perm * (1.0 - w_perm), perm * w_perm
    if flux is not None:
        res.dehydrator = {"water_flux_kg_m2_h": flux, "area_m2": perm_w / flux}
    T, T_cond = cfg["operating_T_K"], cfg["cases"][sc.pervaporation_case]["permeate_condensate_T_K"]
    p_vac = float(sc.pervaporation_case.removesuffix("mbar")) / 10.0
    s = res.streams
    s["dehydrator_feed"] = _stream("liquid", T, PV_PRESSURE_KPA, ipa, water)
    s["product"] = _stream("liquid", T, PV_PRESSURE_KPA, ipa - perm_ipa, water - perm_w)
    s["permeate_vapor"] = _stream("vapor", T, p_vac, perm_ipa, perm_w)
    s["permeate_condensate"] = _stream("liquid", T_cond, p_vac, perm_ipa, perm_w)
    h = {k: _enthalpy_kW(v) for k, v in s.items()}
    res.duties_kW["dehydrator_feed_heater"] = h["dehydrator_feed"] - h["distillate"]
    res.duties_kW["dehydrator_interstage_heat"] = (
        h["product"] + h["permeate_vapor"] - h["dehydrator_feed"]
    )
    res.duties_kW["permeate_condenser"] = h["permeate_condensate"] - h["permeate_vapor"]
    return extrapolated


def _extract_column(m: Any, sc: Scenario, res: RunResult) -> None:
    from pyomo.environ import value

    fs, P = m.fs, sc.column_pressure_kPa
    feed = column.volatile_feed(sc)
    nv = sc.feed_kg_h * sc.nonvolatile_wt
    f_ipa, f_w = sc.feed_kg_h * sc.ipa_wt, sc.feed_kg_h * sc.water_wt

    stages = []
    for i in fs.stages:
        st = fs.stage[i]
        stages.append(
            {
                "stage": int(i),
                "T_K": value(st.temperature),
                "liquid_kmol_h": 3.6 * value(st.flow_mol_phase["Liq"]),
                "vapor_kmol_h": 3.6 * value(st.flow_mol_phase["Vap"]),
                "x": {c: value(st.mole_frac_phase_comp["Liq", c]) for c in COMPONENTS},
                "y": {c: value(st.mole_frac_phase_comp["Vap", c]) for c in COMPONENTS},
            }
        )
    dist, T_d, T_f = (value(v) for v in (fs.distillate, fs.T_condenser, fs.T_column_feed))
    d_kg = {c: 3600.0 * dist * stages[0]["y"][c] * MW[c] for c in COMPONENTS}
    bot = stages[-1]
    b_kg = {c: 1e3 * bot["liquid_kmol_h"] * bot["x"][c] * MW[c] for c in COMPONENTS}

    s = res.streams
    s["feed"] = _stream("liquid", sc.feed_T_K, 101.325, f_ipa, f_w, nv)
    s["column_feed"] = _stream("liquid", T_f, P, f_ipa, f_w, nv)
    s["distillate"] = _stream("liquid", T_d, P, d_kg["ipa"], d_kg["water"])
    s["bottoms"] = _stream("liquid", bot["T_K"], P, b_kg["ipa"], b_kg["water"], nv)

    # Residue travels with the feed and leaves with the bottoms (ADR 0002): its sensible heat
    # from the column feed to the bottoms temperature is supplied by the reboiler.
    q_residue = nv / 3600.0 * CP_NONVOLATILE * (bot["T_K"] - T_f) / 1e3
    res.duties_kW["preheater"] = _enthalpy_kW(s["column_feed"]) - _enthalpy_kW(s["feed"])
    res.duties_kW["reboiler"] = value(fs.Q_reboiler) / 1e3 + q_residue
    res.duties_kW["condenser"] = value(fs.Q_condenser) / 1e3
    res.column = {
        "feed_tray": sc.feed_tray,
        "feed_kmol_h": 3.6 * feed.flow,
        "reflux_ratio": value(fs.reflux_ratio),
        "distillate_kmol_h": 3.6 * dist,
        "T_condenser_K": T_d,
        "reboiler_duty_volatile_kW": value(fs.Q_reboiler) / 1e3,
        "stages": stages,
    }


def _applicability(sc: Scenario, res: RunResult, dehydrator: bool) -> dict[str, Any]:
    rng = frozen()["nrtl_applicability"][sc.nrtl_set]
    p_lo, p_hi = rng["pressure_kPa"]
    t_lo, t_hi = rng["temperature_K"]
    temps = [s["T_K"] for s in res.column["stages"]]
    P = sc.column_pressure_kPa
    out_p, out_t = not p_lo <= P <= p_hi, [t for t in temps if not t_lo <= t <= t_hi]
    return {
        "nrtl_set": sc.nrtl_set,
        "fitted_pressure_kPa": [p_lo, p_hi],
        "fitted_temperature_K": [t_lo, t_hi],
        "column_pressure_kPa": P,
        "column_temperature_K": [min(temps), max(temps)],
        "pressure_extrapolated": out_p,
        "temperature_extrapolated": bool(out_t),
        "stages_outside_temperature_range": len(out_t),
        "vle_extrapolated": bool(out_p or out_t),
        "dehydrator_extrapolated": dehydrator,
    }


def _column_kpis(res: RunResult) -> None:
    s = res.streams
    f, d = s["feed"]["kg_h"]["ipa"], s["distillate"]["kg_h"]["ipa"]
    res.kpis.update(
        distillate_ipa_wt_pct=100 * s["distillate"]["wt_frac"]["ipa"],
        bottoms_ipa_wt_pct_volatile_basis=100
        * s["bottoms"]["kg_h"]["ipa"]
        / (s["bottoms"]["kg_h"]["ipa"] + s["bottoms"]["kg_h"]["water"]),
        column_ipa_recovery_pct=100 * d / f,
        reflux_ratio=res.column["reflux_ratio"],
        column_heating_kW=res.duties_kW["preheater"] + res.duties_kW["reboiler"],
    )


def _overall_kpis(res: RunResult) -> None:
    s, q = res.streams, res.duties_kW
    heat = sum(v for v in q.values() if v > 0)
    prod = s["product"]
    res.kpis.update(
        product_ipa_wt_pct=100 * prod["wt_frac"]["ipa"],
        product_kg_h=prod["total_kg_h"],
        overall_ipa_recovery_pct=100 * prod["kg_h"]["ipa"] / s["feed"]["kg_h"]["ipa"],
        dehydrator_ipa_recovery_pct=100 * prod["kg_h"]["ipa"] / s["distillate"]["kg_h"]["ipa"],
        total_heating_kW=heat,
        total_cooling_kW=-sum(v for v in q.values() if v < 0),
        heating_MJ_per_kg_ipa=3.6 * heat / prod["kg_h"]["ipa"],
    )


def _add_cost(res: RunResult) -> None:
    q = tea.quantities(res.to_dict())
    v = tea.base_values(res.scenario["cost_overrides"])
    c = res.cost = {"basis": tea.cost_basis()["name"], "quantities": q, **tea.annual_cost(q, v)}
    ipa_t_yr = res.streams["product"]["total_kg_h"] * v["operating_hours"] / 1e3
    res.kpis.update(
        membrane_area_m2=res.dehydrator["area_m2"],
        capital_EUR_yr=c["capital_EUR_yr"],
        operating_EUR_yr=c["operating_EUR_yr"],
        ipa_loss_EUR_yr=c["ipa_loss_EUR_yr"],
        tac_EUR_yr=c["tac_EUR_yr"],
        tac_with_loss_EUR_yr=c["tac_with_loss_EUR_yr"],
        lcos_EUR_t=c["tac_EUR_yr"] / ipa_t_yr,
    )


def simulate(scenario: Scenario) -> RunResult:
    """Run one scenario from a cold start. Never raises for an infeasible or failed case."""
    t0 = time.perf_counter()
    res = RunResult(status="success", scenario=scenario.to_dict())
    _run(scenario, res)
    res.wall_time_s = time.perf_counter() - t0
    return res


def _run(sc: Scenario, res: RunResult) -> None:
    problems = sc.problems()
    if problems:
        res.status, res.detail = "input_out_of_bounds", "; ".join(problems)
        return

    feed = column.volatile_feed(sc)
    try:
        start = column.starting_profile(sc, feed, NRTL_SETS[sc.nrtl_set])
        m = column.build(sc, start, feed)
    except (ValueError, ArithmeticError, RuntimeError) as exc:
        res.status, res.detail = "solver_failure", f"initialization: {type(exc).__name__}: {exc}"
        return
    res.solver = column.solve(m)
    if res.solver["termination_condition"] != "optimal":
        res.status = "solver_failure"
        res.detail = f"IPOPT: {res.solver['termination_condition']} ({res.solver['exit_message']})"
        return

    _extract_column(m, sc, res)
    _column_kpis(res)
    extrapolated = False
    try:
        extrapolated = _dehydrate(sc, res)
        _overall_kpis(res)
        if sc.basis == "c3":
            _add_cost(res)
        label = DEHYDRATOR_LABEL_C3 if sc.basis == "c3" else DEHYDRATOR_LABEL
        res.warnings.append(f"Dehydration unit: {label}.")
        res.warnings.append(
            f"IPA heat of vaporization extrapolated from {IPA_DHVAP_RANGE[1]:g} K to "
            f"{frozen()['dehydrator']['operating_T_K']:g} K in the dehydration unit."
        )
    except DehydratorOutOfRange as exc:
        res.status, res.detail = "dehydrator_out_of_range", str(exc)

    res.applicability = _applicability(sc, res, extrapolated)
    if res.applicability["vle_extrapolated"]:
        res.warnings.append(f"NRTL set {sc.nrtl_set} is used outside its fitted range.")
    if extrapolated:
        res.warnings.append("Dehydration performance extrapolated below 15 wt% feed water.")

    res.verification = verify(res.to_dict(), frozen(), frozen_c3(), tea.cost_basis())
    if not res.verification["passed"]:
        failed = [c["name"] for c in res.verification["checks"] if not c["passed"]]
        res.detail = "; ".join([*filter(None, [res.detail]), "failed: " + ", ".join(failed)])
        res.status = "verification_failure"
