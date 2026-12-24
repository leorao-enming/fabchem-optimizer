"""`optimize(scenario, objective) -> OptimizationResult` (Gate C3, ADR 0005).

The C2 column with its product specifications released, the dehydration flux law and the cost
model are solved as one NLP. IPOPT's answer is only a proposal: its decisions go through a
cold-start `simulate` (which verifies independently), and that result is what is reported.
"""

from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from fabchem import column, dehydration, tea
from fabchem.enthalpy import h_liq, h_nonvolatile, h_vap
from fabchem.flowsheet import simulate
from fabchem.ipa_water import COMPONENTS, MW, NRTL_SETS
from fabchem.scenario import RunResult, Scenario, frozen_c3

DECISIONS = ("distillate_ipa_wt", "bottoms_ipa_wt", "feed_subcooling_K", "product_ipa_wt")
OBJECTIVE_KPI = {
    "tac_with_loss": "tac_with_loss_EUR_yr",
    "tac": "tac_EUR_yr",
    "energy": "total_heating_kW",
}


@dataclass
class OptimizationResult:
    """`status` is "success" only if at least one start ended in a verified, feasible design."""

    status: str
    objective: str
    scenario: dict[str, Any]
    detail: str = ""
    decisions: dict[str, float] = field(default_factory=dict)
    active: list[str] = field(default_factory=list)
    margins: dict[str, float] = field(default_factory=dict)
    baseline: dict[str, Any] = field(default_factory=dict)
    optimum: dict[str, Any] = field(default_factory=dict)
    starts: list[dict[str, Any]] = field(default_factory=list)
    n_verified_starts: int = 0
    objective_range: list[float] = field(default_factory=list)
    distinct_optima: bool = False
    wall_time_s: float = 0.0

    @property
    def ok(self) -> bool:
        return self.status == "success"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _bounds(target_purity: float) -> dict[str, tuple[float, float]]:
    b = frozen_c3()["optimization"]["decision_variables"]
    out = {k: (b[k][0], b[k][1]) for k in DECISIONS[:3]}
    out["product_ipa_wt"] = (target_purity, b["product_ipa_wt"][1])
    return out


def _build(sc: Scenario, objective: str) -> Any:
    from pyomo.environ import Constraint, Expression, Objective, Var, exp, log, minimize

    feed = column.volatile_feed(sc)
    m = column.build(
        sc, column.starting_profile(sc, feed, NRTL_SETS[sc.nrtl_set]), feed, release=True
    )
    fs, last = m.fs, m.fs.stage[sc.n_trays + 1]
    bounds = _bounds(sc.product_ipa_wt)
    fs.w_distillate = Var(initialize=sc.distillate_ipa_wt, bounds=bounds["distillate_ipa_wt"])
    fs.w_bottoms = Var(initialize=sc.bottoms_ipa_wt, bounds=bounds["bottoms_ipa_wt"])
    fs.subcooling.setlb(bounds["feed_subcooling_K"][0])
    fs.subcooling.setub(bounds["feed_subcooling_K"][1])
    lo, hi = bounds["product_ipa_wt"]
    fs.w_product = Var(initialize=lo, bounds=(lo, hi))
    if lo == hi:
        fs.w_product.fix()

    y1 = fs.stage[1].mole_frac_phase_comp
    xn = last.mole_frac_phase_comp

    def mole(w: Any) -> Any:
        a, b = w / MW["ipa"], (1.0 - w) / MW["water"]
        return a / (a + b)

    fs.def_distillate = Constraint(expr=y1["Vap", "ipa"] == mole(fs.w_distillate))
    fs.def_bottoms = Constraint(expr=xn["Liq", "ipa"] / 1e-3 == mole(fs.w_bottoms) / 1e-3)

    d_kg = {c: 3600.0 * fs.distillate * y1["Vap", c] * MW[c] for c in COMPONENTS}
    b_kg = {c: 3600.0 * last.flow_mol_phase["Liq"] * xn["Liq", c] * MW[c] for c in COMPONENTS}
    top = d_kg["ipa"] + d_kg["water"]
    w_d, w_p = 1.0 - fs.w_distillate, 1.0 - fs.w_product
    fs.flux = Var(initialize=8.0, bounds=(0.1, 100.0))
    fs.def_flux = Constraint(
        expr=fs.flux == dehydration.average_flux(w_d, w_p, sc.nrtl_set, exp, log)
    )
    w_perm = dehydration.permeate_water(fs.flux)
    perm = top * (w_d - w_p) / (w_perm - w_p)
    p_kg = {"ipa": perm * (1.0 - w_perm), "water": perm * w_perm}
    r_kg = {c: d_kg[c] - p_kg[c] for c in COMPONENTS}

    def kW(kg: dict[str, Any], T: Any, vapor: bool = False) -> Any:
        h = h_vap if vapor else h_liq
        return sum(kg[c] / MW[c] / 3.6e6 * h(c, T, exp) for c in COMPONENTS)

    cfg = frozen_c3()["dehydrator"]
    T_m, T_cond = cfg["operating_T_K"], cfg["permeate_condensate_T_K"]
    nv = sc.feed_kg_h * sc.nonvolatile_wt
    f_kg = {"ipa": sc.feed_kg_h * sc.ipa_wt, "water": sc.feed_kg_h * sc.water_wt}
    residue = nv / 3.6e6 * (h_nonvolatile(last.temperature) - h_nonvolatile(sc.feed_T_K))
    heating = (
        (kW(f_kg, fs.T_column_feed) - kW(f_kg, sc.feed_T_K))
        + fs.Q_reboiler / 1e3
        + residue
        + (kW(r_kg, T_m) + kW(p_kg, T_m, vapor=True) - kW(d_kg, fs.T_condenser))
    )
    q = {
        "feed_kg_h": sc.feed_kg_h,
        "distillate_kg_h": top,
        "overhead_vapor_kg_h": (fs.reflux_ratio + 1.0) * top,
        "stages": sc.n_trays + 2.0,
        "area_m2": p_kg["water"] / fs.flux,
        "permeate_kg_h": perm,
        "waste_kg_h": perm + b_kg["ipa"] + b_kg["water"] + nv,
        "ipa_lost_kg_h": p_kg["ipa"] + b_kg["ipa"],
        "heating_kW": heating,
        "cooling_water_kW": -fs.Q_condenser / 1e3,
        "chilling_kW": kW(p_kg, T_m, vapor=True) - kW(p_kg, T_cond),
    }
    cost = tea.annual_cost(q, tea.base_values(sc.cost_overrides))
    fs.recovery = Expression(expr=r_kg["ipa"] / f_kg["ipa"])
    fs.min_recovery = Constraint(
        expr=fs.recovery >= frozen_c3()["optimization"]["min_overall_ipa_recovery"]
    )
    value = {
        "tac_with_loss": cost["tac_with_loss_EUR_yr"],
        "tac": cost["tac_EUR_yr"],
        "energy": heating,
    }[objective]
    fs.objective_value = Expression(expr=value)
    fs.obj = Objective(expr=value / (100.0 if objective == "energy" else 1e5), sense=minimize)
    return m


def _solve_from(sc: Scenario, objective: str, start: tuple[float, float, float]) -> dict[str, Any]:
    """One start: NLP, then the independent cold-start simulation of its decisions."""
    from pyomo.environ import value

    xd, xb, sub = start
    t0 = time.perf_counter()
    row: dict[str, Any] = {"start": list(start), "status": "", "detail": ""}
    guess = replace(sc, distillate_ipa_wt=xd, bottoms_ipa_wt=xb, feed_subcooling_K=sub)
    try:
        m = _build(guess, objective)
        row["solver"] = column.solve(m, tol=1e-9)
    except (ValueError, ArithmeticError, RuntimeError) as exc:
        row.update(status="solver_failure", detail=f"{type(exc).__name__}: {exc}")
        row["wall_time_s"] = time.perf_counter() - t0
        return row
    if row["solver"]["termination_condition"] != "optimal":
        row.update(status="solver_failure", detail=row["solver"]["exit_message"])
        row["wall_time_s"] = time.perf_counter() - t0
        return row
    fs = m.fs
    bounds = _bounds(sc.product_ipa_wt)
    raw = (fs.w_distillate, fs.w_bottoms, fs.subcooling, fs.w_product)
    # IPOPT may sit up to 1e-8 outside a bound
    row["decisions"] = {
        k: min(max(value(v), bounds[k][0]), bounds[k][1])
        for k, v in zip(DECISIONS, raw, strict=True)
    }
    row["nlp_objective"] = value(fs.objective_value)
    check = simulate(replace(sc, **row["decisions"]))
    row["simulation"] = check.to_dict()
    row["status"], row["detail"] = _judge(check, row["nlp_objective"], objective, sc)
    if check.ok:
        row["objective"] = check.kpis[OBJECTIVE_KPI[objective]]
    row["wall_time_s"] = time.perf_counter() - t0
    return row


def _judge(run: RunResult, nlp: float, objective: str, sc: Scenario) -> tuple[str, str]:
    if not run.ok:
        return "verification_failure", f"re-simulation: {run.status}: {run.detail}"
    tol = frozen_c3()["tolerances"]
    got = run.kpis[OBJECTIVE_KPI[objective]]
    if abs(nlp / got - 1.0) > tol["nlp_vs_resimulation_relative"]:
        return "verification_failure", f"objective {nlp} in the NLP, {got} re-simulated"
    low = [k for k, v in _margins(run, sc).items() if v < -tol["constraint_mass_fraction"]]
    if low:
        return "verification_failure", "violated: " + ", ".join(low)
    return "success", ""


def _margins(run: RunResult, sc: Scenario) -> dict[str, float]:
    """Distance to each constraint, positive = satisfied."""
    opt = frozen_c3()["optimization"]
    lo, hi = frozen_c3()["dehydrator"]["local_water_wt_range"]
    return {
        "product_purity": run.kpis["product_ipa_wt_pct"] / 100 - sc.product_ipa_wt,
        "ipa_recovery": run.kpis["overall_ipa_recovery_pct"] / 100
        - opt["min_overall_ipa_recovery"],
        "distillate_water_below_flux_range": hi - run.streams["distillate"]["wt_frac"]["water"],
        "product_water_above_flux_range": run.streams["product"]["wt_frac"]["water"] - lo,
        "azeotrope": run.verification["azeotrope_margin_wt_pct"] / 100,
    }


def _active(decisions: dict[str, float], margins: dict[str, float], sc: Scenario) -> list[str]:
    tol = frozen_c3()["tolerances"]["decision_bound_active"]
    out = []
    for k, (lo, hi) in _bounds(sc.product_ipa_wt).items():
        span = max(hi - lo, 1e-12)
        if lo == hi:
            out.append(f"{k} fixed at {lo:g} (specification meets data limit)")
        elif decisions[k] - lo < tol * span:
            out.append(f"{k} at lower bound {lo:g}")
        elif hi - decisions[k] < tol * span:
            out.append(f"{k} at upper bound {hi:g}")
    if margins["ipa_recovery"] < 1e-6:
        out.append("minimum overall IPA recovery")
    return out


def optimize(
    scenario: Scenario,
    objective: str = "tac_with_loss",
    starts: list[list[float]] | None = None,
) -> OptimizationResult:
    """Minimize `objective` for the scenario's feed, tray count, pressure and purity target.
    Never raises for an infeasible or failed case. `starts` defaults to the frozen list."""
    t0 = time.perf_counter()
    res = OptimizationResult("success", objective, scenario.to_dict())
    problems = scenario.problems()
    if scenario.basis != "c3":
        problems.append("optimize needs basis='c3'")
    if scenario.column_spec != "composition":
        problems.append("optimize needs column_spec='composition'")
    if objective not in OBJECTIVE_KPI:
        problems.append(f"unknown objective={objective!r}")
    if scenario.product_ipa_wt > _bounds(0.0)["product_ipa_wt"][1]:
        res.status = "dehydrator_out_of_range"
        res.detail = "purity target above the 99.5 wt% covered by the flux data"
        return res
    if problems:
        res.status, res.detail = "input_out_of_bounds", "; ".join(problems)
        return res

    base = simulate(scenario)
    res.baseline = base.to_dict()
    for s in starts or frozen_c3()["optimization"]["starts"]:
        res.starts.append(_solve_from(scenario, objective, (s[0], s[1], s[2])))
    good = [r for r in res.starts if r["status"] == "success"]
    res.n_verified_starts = len(good)
    if good:
        best = min(good, key=lambda r: r["objective"])
        values = [r["objective"] for r in good]
        res.objective_range = [min(values), max(values)]
        limit = frozen_c3()["optimization"]["same_optimum_relative_tac"]
        res.distinct_optima = max(values) / min(values) - 1.0 > limit
        res.decisions, res.optimum = best["decisions"], best["simulation"]
        res.margins = _margins(RunResult.from_dict(best["simulation"]), scenario)
        res.active = _active(res.decisions, res.margins, scenario)
    else:
        res.status = res.starts[0]["status"]
        res.detail = "no start gave a verified optimum: " + res.starts[0]["detail"]
    res.wall_time_s = time.perf_counter() - t0
    return res
