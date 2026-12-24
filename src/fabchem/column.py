"""Equation-oriented preheater + distillation column (ADR 0002).

Stages are numbered from the top: trays 1..N, equilibrium reboiler N+1, total condenser
separate. Each stage is one IDAES state block of `fabchem.nrtl_tdep` holding the mixed
liquid + vapor leaving the stage; this module writes the balances between stages. The
non-volatile residue is handled by the caller (ADR 0002): flows here are IPA and water only.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Any

import numpy as np

from fabchem import enthalpy
from fabchem.ipa_water import COMPONENTS, MW, NRTL_SETS, PC, TC, WAGNER, NRTLSet, bubble, psat
from fabchem.nrtl_start import nrtl_terms
from fabchem.scenario import Scenario, frozen

W_SCALE = 1e-5  # energy balances are written in units of 100 kW


def mole_fraction(w_ipa: float) -> float:
    a, b = w_ipa / MW["ipa"], (1.0 - w_ipa) / MW["water"]
    return a / (a + b)


@dataclass(frozen=True)
class ColumnFeed:
    """Volatile part of the feed."""

    flow: float  # mol/s
    z: float  # IPA mole fraction


def volatile_feed(sc: Scenario) -> ColumnFeed:
    n_ipa = sc.feed_kg_h * sc.ipa_wt / MW["ipa"] / 3600.0
    n_w = sc.feed_kg_h * sc.water_wt / MW["water"] / 3600.0
    return ColumnFeed(n_ipa + n_w, n_ipa / (n_ipa + n_w))


# ------------------------------------------------------------------ starting point


@dataclass(frozen=True)
class Profile:
    reflux: float
    distillate: float  # mol/s
    x_distillate: float
    x: np.ndarray  # liquid leaving stage 1..N+1
    y: np.ndarray  # vapor leaving stage 1..N+1
    T: np.ndarray


def starting_profile(sc: Scenario, feed: ColumnFeed, nrtl: NRTLSet) -> Profile:
    """Constant-molal-overflow stage stepping on the C1 reference equilibrium curve.

    Only a starting point: if the specification cannot be met the closest profile found is
    returned and IPOPT is left to judge the full equations.
    """
    P = sc.column_pressure_kPa * 1e3
    s = np.linspace(0.0, 1.0, 241)
    grid = s**2 * (3 - 2 * s)  # denser at both ends
    eq = [bubble(float(v), P, nrtl) for v in grid]
    t_eq, y_eq = np.array([e[0] for e in eq]), np.array([e[1] for e in eq])
    # Below the azeotrope y(x) is increasing for this pair; inverse by interpolation.
    n = sc.n_trays + 1

    def march(x_d: float, reflux: float, dist: float) -> tuple[np.ndarray, np.ndarray]:
        bott = feed.flow - dist
        x_b = (feed.flow * feed.z - dist * x_d) / bott
        xs, ys = np.empty(n), np.empty(n)
        y = x_d
        for i in range(n):
            ys[i] = y
            xs[i] = x = float(np.interp(y, y_eq, grid))
            if i + 1 < sc.feed_tray:
                y = (reflux * x + x_d) / (reflux + 1.0)
            else:
                vap = (reflux + 1.0) * dist
                y = ((reflux * dist + feed.flow) * x - bott * x_b) / vap
            y = min(max(y, 1e-9), 1.0)
        return xs, ys

    if sc.column_spec == "composition":
        assert sc.distillate_ipa_wt is not None and sc.bottoms_ipa_wt is not None
        x_d, x_b = mole_fraction(sc.distillate_ipa_wt), mole_fraction(sc.bottoms_ipa_wt)
        dist = feed.flow * (feed.z - x_b) / (x_d - x_b)
        lo, hi = 0.05, 50.0
        for _ in range(60):
            mid = math.sqrt(lo * hi)
            if march(x_d, mid, dist)[0][-1] > x_b:
                lo = mid
            else:
                hi = mid
        reflux = hi if hi < 49.0 else 5.0
    else:
        assert sc.reflux_ratio is not None and sc.distillate_kg_h is not None
        reflux = sc.reflux_ratio
        kg_s = sc.distillate_kg_h / 3600.0
        lo, hi = feed.z, 0.999
        for _ in range(60):  # mismatch between stepped and balance bottoms
            x_d = 0.5 * (lo + hi)
            dist = kg_s / (x_d * MW["ipa"] + (1 - x_d) * MW["water"])
            x_b = (feed.flow * feed.z - dist * x_d) / (feed.flow - dist)
            if march(x_d, reflux, dist)[0][-1] > x_b:
                hi = x_d
            else:
                lo = x_d
    xs, ys = march(x_d, reflux, dist)
    xs = np.clip(xs, 1e-7, 1 - 1e-7)
    ys = np.interp(xs, grid, y_eq)
    return Profile(reflux, dist, x_d, xs, ys, np.interp(xs, grid, t_eq))


# ------------------------------------------------------------------ model


def _bubble_expr(x: dict[str, Any], T: Any, P: float, nrtl: NRTLSet) -> Any:
    """sum_i x_i gamma_i Psat_i / P at T, as a Pyomo expression."""
    from pyomo.environ import exp

    tau = {
        ("ipa", "water"): nrtl.a[0] + nrtl.b[0] / T,
        ("water", "ipa"): nrtl.a[1] + nrtl.b[1] / T,
    }
    total = 0.0
    for i, j in (("ipa", "water"), ("water", "ipa")):
        g_ij, g_ji = exp(-nrtl.alpha * tau[i, j]), exp(-nrtl.alpha * tau[j, i])
        ln_g = x[j] ** 2 * (
            tau[j, i] * (g_ji / (x[i] + x[j] * g_ji)) ** 2
            + tau[i, j] * g_ij / (x[j] + x[i] * g_ij) ** 2
        )
        th = 1.0 - T / TC[i]
        a, b, c, d = (WAGNER[(i, k)] for k in "ABCD")
        p_sat = PC[i] * exp((a * th + b * th**1.5 + c * th**3 + d * th**6) / (1.0 - th))
        total += x[i] * exp(ln_g) * p_sat / P
    return total


def _make_two_phase(st: Any) -> None:
    """Replace the smooth bubble/dew switching by T_equilibrium == T (ADR 0002)."""
    from pyomo.environ import Constraint

    for name in (
        "_t1_constraint",
        "_teq_constraint",
        "eq_temperature_bubble",
        "eq_temperature_dew",
    ):
        st.component(name).deactivate()
    st.two_phase = Constraint(expr=st._temperature_equilibrium == st.temperature)


def build(sc: Scenario, start: Profile, feed: ColumnFeed, release: bool = False) -> Any:
    """Build the model with `start` as initial values.

    Square (zero degrees of freedom) unless `release`: then the two product compositions and
    the feed subcooling are left free for the optimizer."""
    from idaes.core import FlowsheetBlock
    from pyomo.environ import (
        ConcreteModel,
        Constraint,
        Expression,
        NonNegativeReals,
        RangeSet,
        Var,
        exp,
    )

    from fabchem import nrtl_tdep

    nrtl = NRTL_SETS[sc.nrtl_set]
    P = sc.column_pressure_kPa * 1e3
    n = sc.n_trays + 1

    m = ConcreteModel()
    m.fs = FlowsheetBlock(dynamic=False)
    m.fs.props = nrtl_tdep.IPAWaterTdepParameterBlock(  # type: ignore[attr-defined]
        activity_coeff_model="NRTL",
        state_vars="FTPz",
        valid_phase=("Liq", "Vap"),
        nrtl_set=nrtl,
    )
    m.fs.stages = RangeSet(1, n)
    m.fs.stage = m.fs.props.build_state_block(m.fs.stages, defined_state=False)

    lo, hi = frozen()["solver"]["reflux_ratio_bounds"]
    t_bounds = (nrtl_tdep.T_LOWER, nrtl_tdep.T_UPPER)
    fs = m.fs
    fs.reflux_ratio = Var(initialize=start.reflux, bounds=(lo, hi))
    fs.distillate = Var(initialize=start.distillate, domain=NonNegativeReals)  # mol/s
    fs.T_condenser = Var(initialize=bubble(start.x_distillate, P, nrtl)[0], bounds=t_bounds)
    t_feed_bubble = bubble(feed.z, P, nrtl)[0]
    fs.T_feed_bubble = Var(initialize=t_feed_bubble, bounds=t_bounds)
    fs.T_column_feed = Var(initialize=t_feed_bubble - sc.feed_subcooling_K, bounds=t_bounds)
    fs.subcooling = Var(initialize=sc.feed_subcooling_K)
    if not release:
        fs.subcooling.fix()
    fs.Q_reboiler = Var(initialize=4e5)  # W, volatile part only
    fs.Q_condenser = Var(initialize=-4e5)  # W, heat added (negative)

    z = {"ipa": feed.z, "water": 1.0 - feed.z}
    liq0 = start.reflux * start.distillate
    vap = (start.reflux + 1.0) * start.distillate
    for i in fs.stages:
        st = fs.stage[i]
        st.pressure.fix(P)
        _init_stage(
            st,
            nrtl,
            float(start.x[i - 1]),
            float(start.y[i - 1]),
            float(start.T[i - 1]),
            feed.flow - start.distillate
            if i == n
            else liq0 + (feed.flow if i >= sc.feed_tray else 0.0),
            vap,
        )
        _make_two_phase(st)

    def x(i: int, c: str) -> Any:
        return fs.stage[i].mole_frac_phase_comp["Liq", c]

    def y(i: int, c: str) -> Any:
        return fs.stage[i].mole_frac_phase_comp["Vap", c]

    def H_liq(i: int) -> Any:
        s = fs.stage[i]
        return s.flow_mol_phase["Liq"] * sum(
            x(i, c) * enthalpy.h_liq(c, s.temperature, exp) for c in COMPONENTS
        )

    def H_vap(i: int) -> Any:
        s = fs.stage[i]
        return s.flow_mol_phase["Vap"] * sum(
            y(i, c) * enthalpy.h_vap(c, s.temperature, exp) for c in COMPONENTS
        )

    # Condenser: total, saturated liquid; reflux and distillate have the composition y_1.
    x_d = {c: y(1, c) for c in COMPONENTS}
    fs.reflux_flow = Expression(expr=fs.reflux_ratio * fs.distillate)
    fs.condenser_total = Constraint(
        expr=fs.stage[1].flow_mol_phase["Vap"] == fs.reflux_flow + fs.distillate
    )
    fs.condenser_bubble = Constraint(expr=_bubble_expr(x_d, fs.T_condenser, P, nrtl) == 1.0)
    h_d = sum(x_d[c] * enthalpy.h_liq(c, fs.T_condenser, exp) for c in COMPONENTS)
    fs.condenser_energy = Constraint(
        expr=W_SCALE * (H_vap(1) + fs.Q_condenser - (fs.reflux_flow + fs.distillate) * h_d) == 0
    )

    # Preheater outlet: saturated liquid at column pressure, minus the specified subcooling.
    fs.feed_bubble = Constraint(expr=_bubble_expr(z, fs.T_feed_bubble, P, nrtl) == 1.0)
    fs.feed_temperature = Constraint(expr=fs.T_column_feed == fs.T_feed_bubble - fs.subcooling)
    h_f = sum(z[c] * enthalpy.h_liq(c, fs.T_column_feed, exp) for c in COMPONENTS)

    def material(_b: Any, i: int, c: str) -> Any:
        s = fs.stage[i]
        inflow = (
            fs.reflux_flow * x_d[c]
            if i == 1
            else (fs.stage[i - 1].flow_mol_phase["Liq"] * x(i - 1, c))
        )
        if i < n:
            inflow += fs.stage[i + 1].flow_mol_phase["Vap"] * y(i + 1, c)
        if i == sc.feed_tray:
            inflow += feed.flow * z[c]
        return inflow == (s.flow_mol_phase["Liq"] * x(i, c) + s.flow_mol_phase["Vap"] * y(i, c))

    fs.material = Constraint(fs.stages, list(COMPONENTS), rule=material)

    def energy(_b: Any, i: int) -> Any:
        inflow = fs.reflux_flow * h_d if i == 1 else H_liq(i - 1)
        inflow += H_vap(i + 1) if i < n else fs.Q_reboiler
        if i == sc.feed_tray:
            inflow += feed.flow * h_f
        return W_SCALE * (inflow - H_liq(i) - H_vap(i)) == 0

    fs.energy = Constraint(fs.stages, rule=energy)

    if release:
        return m
    if sc.column_spec == "composition":
        assert sc.distillate_ipa_wt is not None and sc.bottoms_ipa_wt is not None
        fs.spec_distillate = Constraint(expr=x_d["ipa"] == mole_fraction(sc.distillate_ipa_wt))
        # divided by the target so a ppm-level composition is still held to solver tolerance
        target = mole_fraction(sc.bottoms_ipa_wt)
        fs.spec_bottoms = Constraint(expr=x(n, "ipa") / target == 1.0)
    else:
        fs.reflux_ratio.fix(sc.reflux_ratio)
        fs.spec_distillate = Constraint(
            expr=fs.distillate * sum(x_d[c] * MW[c] for c in COMPONENTS) * 3600.0
            == sc.distillate_kg_h
        )
    return m


def _init_stage(
    st: Any, nrtl: NRTLSet, x1: float, y1: float, T: float, liq: float, vap: float
) -> None:
    x, y = np.array([x1, 1 - x1]), np.array([y1, 1 - y1])
    terms = nrtl_terms(x, T, nrtl)
    ps = psat(T)
    flow = liq + vap
    st.flow_mol.set_value(flow)
    st.temperature.set_value(T)
    st._temperature_equilibrium.set_value(T)
    st._T_nrtl.set_value(T)
    st.flow_mol_phase["Liq"].set_value(liq)
    st.flow_mol_phase["Vap"].set_value(vap)
    for i, c in enumerate(COMPONENTS):
        st.mole_frac_comp[c].set_value((liq * x[i] + vap * y[i]) / flow)
        st.mole_frac_phase_comp["Liq", c].set_value(x[i])
        st.mole_frac_phase_comp["Vap", c].set_value(y[i])
        st.pressure_sat_comp[c].set_value(ps[i])
        st.activity_coeff_comp[c].set_value(float(np.exp(terms["A"][i] + terms["B"][i])))
        st.A[c].set_value(terms["A"][i])
        st.B[c].set_value(terms["B"][i])
        for j, cj in enumerate(COMPONENTS):
            if c != cj:
                st.Gij_coeff[c, cj].set_value(terms["G"][i, j])


def solve(m: Any, tol: float | None = None) -> dict[str, Any]:
    """One IPOPT solve. Loads the solution only if the solver reports optimal, which is
    still not a statement that the answer is right (that is `fabchem.verify`)."""
    import idaes  # noqa: F401  (puts the IDAES extensions directory on PATH)
    from pyomo.common.tee import capture_output
    from pyomo.environ import SolverFactory

    cfg = frozen()["solver"]
    solver = SolverFactory(cfg["name"])
    if not solver.available(exception_flag=False):
        raise RuntimeError("IPOPT not found: run `idaes get-extensions` (docs/adr/0001)")
    solver.options.update({"tol": tol or cfg["tol"], "max_iter": cfg["max_iter"]})
    info: dict[str, Any] = {
        "name": cfg["name"],
        "version": ".".join(str(v) for v in solver.version()),
        "ipopt_iterations": None,
    }
    with capture_output() as log:
        try:
            results = solver.solve(m, tee=True, load_solutions=False)
            info["termination_condition"] = str(results.solver.termination_condition)
            if info["termination_condition"] == "optimal":
                m.solutions.load_from(results)
        except Exception as exc:  # a solver abort is a recorded outcome, not a crash
            info["termination_condition"] = f"error ({type(exc).__name__})"
    match = re.search(r"Number of Iterations\.*:\s*(\d+)", log.getvalue())
    if match:
        info["ipopt_iterations"] = int(match.group(1))
    exit_line = re.search(r"EXIT: (.*)", log.getvalue())
    info["exit_message"] = exit_line.group(1).strip() if exit_line else ""
    return info
