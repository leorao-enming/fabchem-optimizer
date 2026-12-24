"""Gate C3 evidence: write evidence/c3-*.json (needs IPOPT).

    python scripts/c3_evidence.py

- c3-optimization.json   baseline and optimum: 3 objectives, 2 NRTL sets, 8 starts each
- c3-scans.json          tray count and column pressure, re-optimized at every point
- c3-literature.json     our model on the published Aspen Plus case; published cost levels
- c3-monte-carlo.json    cost distributions of baseline, optimum and the 12-tray optimum

Exit code 0 only if the frozen criteria hold for the main optimization. A miss in the literature
comparison is recorded and printed; it does not change the exit code (configs/c3/frozen.json).
"""

from __future__ import annotations

import json
import logging
import sys

from c2_evidence import provenance, sha256, write

from fabchem import tea
from fabchem.flowsheet import simulate
from fabchem.optimize import OBJECTIVE_KPI, OptimizationResult, optimize
from fabchem.scenario import FROZEN_C3_PATH, RunResult, Scenario, frozen_c3
from fabchem.uncertainty import monte_carlo

M, B = "marzal1996_100kpa", "barbieri2024"
KHAN = Scenario.baseline(
    basis="c3",
    ipa_wt=0.5,
    water_wt=0.5,
    nonvolatile_wt=0.0,
    feed_T_K=293.15,
    n_trays=8,
    feed_tray=7,
    feed_subcooling_K=30.0,
    column_spec="operation",
    distillate_ipa_wt=None,
    bottoms_ipa_wt=None,
    reflux_ratio=0.67,
    distillate_kg_h=587.0,
)


def compact(o: OptimizationResult, keep_results: bool = False) -> dict:
    """Drop the full simulation of every start, keep its verdict."""
    d = o.to_dict()
    for s in d["starts"]:
        sim = s.pop("simulation", None)
        if sim:
            s["simulation_status"] = sim["status"]
    if not keep_results:
        for k in ("baseline", "optimum"):
            d[k] = {"status": d[k].get("status"), "kpis": d[k].get("kpis")} if d[k] else {}
    return d


def one_at_a_time(o: OptimizationResult, base: Scenario) -> dict[str, float]:
    """Saving when a single optimized decision is applied to the baseline, EUR/yr."""
    ref = simulate(base).kpis["tac_with_loss_EUR_yr"]
    out = {}
    for k, v in o.decisions.items():
        r = simulate(Scenario(**{**base.to_dict(), k: v}))
        out[k] = ref - r.kpis["tac_with_loss_EUR_yr"] if r.ok else float("nan")
    return out


def optimization() -> tuple[dict, OptimizationResult]:
    base = Scenario.baseline(basis="c3")
    out: dict = {"objectives": {}, "parameter_sets": {}}
    main = None
    for name in OBJECTIVE_KPI:
        o = optimize(base, name)
        main = main or o
        out["objectives"][name] = compact(o, keep_results=name == "tac_with_loss")
        print(f"{name}: {o.status}, {o.n_verified_starts}/{len(o.starts)}, {o.decisions}")
    assert main is not None
    out["one_at_a_time_saving_EUR_yr"] = one_at_a_time(main, base)
    o = optimize(Scenario.baseline(basis="c3", nrtl_set=B))
    out["parameter_sets"][B] = compact(o, keep_results=True)
    print(f"{B}: {o.status}, {o.n_verified_starts}/{len(o.starts)}, {o.decisions}")
    cross = simulate(Scenario.baseline(basis="c3", nrtl_set=B, **main.decisions))
    out["marzal_optimum_run_with_barbieri"] = {
        "status": cross.status,
        "detail": cross.detail,
        "kpis": cross.kpis,
    }
    return out, main


def scans() -> dict:
    out: dict = {"trays": [], "pressure": []}
    for n in (8, 10, 12, 16, 20, 25, 30, 40):
        feed_tray = max(2, round(0.75 * n))
        o = optimize(Scenario.baseline(basis="c3", n_trays=n, feed_tray=feed_tray))
        out["trays"].append({"n_trays": n, "feed_tray": feed_tray, **row(o)})
    for P in (60.0, 70.0, 80.0):
        o = optimize(Scenario.baseline(basis="c3", nrtl_set=B, column_pressure_kPa=P))
        out["pressure"].append({"pressure_kPa": P, "nrtl_set": B, **row(o)})
    return out


def row(o: OptimizationResult) -> dict:
    r = {
        "status": o.status,
        "detail": o.detail,
        "n_verified_starts": o.n_verified_starts,
        "distinct_optima": o.distinct_optima,
        "decisions": o.decisions,
        "active": o.active,
        "kpis": o.optimum.get("kpis", {}),
    }
    print("  ", o.status, o.n_verified_starts, r["kpis"].get("tac_with_loss_EUR_yr"))
    return r


def literature() -> dict:
    """Our model at the published operating point. The published plant has no feed preheater,
    so its purchase, and the insurance and maintenance on it, are taken out."""
    cfg = frozen_c3()["literature_check"]
    r = simulate(KHAN)
    out: dict = {"case": cfg["case"], "note": cfg["note"], "status": r.status, "detail": r.detail}
    if not r.ok:
        return out
    c, v = r.cost, tea.base_values()
    pre = c["capital_items"]["preheater"]
    pre_plant = pre / tea.capital_recovery(v["wacc"], v["plant_life"])
    capital = c["capital_EUR_yr"] - pre
    operating = c["operating_EUR_yr"] - v["insurance_maintenance"] * pre_plant
    ours = {
        "distillate_ipa_wt_pct": r.kpis["distillate_ipa_wt_pct"],
        **c["utilities"],
        "membrane_area_m2": r.kpis["membrane_area_m2"],
        "capital_EUR_yr": capital,
        "operating_EUR_yr": operating,
        "lcos_EUR_t": (capital + operating) / (r.kpis["product_kg_h"] * v["operating_hours"] / 1e3),
    }
    out["comparison"] = {
        k: {
            "published": ref,
            "ours": ours[k],
            "relative_difference": ours[k] / ref - 1.0,
            "tolerance": cfg["tolerance_relative"][k],
            "within": abs(ours[k] / ref - 1.0) <= cfg["tolerance_relative"][k],
        }
        for k, ref in cfg["published"].items()
    }
    out["bottoms_ipa_wt_pct"] = r.kpis["bottoms_ipa_wt_pct_volatile_basis"]
    out["result"] = r.to_dict()
    for k, x in out["comparison"].items():
        print(
            f"  {k:24s} {x['published']:>10g} {x['ours']:>12.2f} "
            f"{100 * x['relative_difference']:+6.1f} % {'ok' if x['within'] else 'MISS'}"
        )
    return out


def published_levels() -> list[dict]:
    """Published separation cost per tonne of IPA, restated to 2024 with the CEPCI ratio where
    the price year is known. Different scopes: see `scope`."""
    c = tea.cost_basis()["conversion"]["cepci"]
    up = c["2024"] / c["2004"]
    khan = "Khan et al. 2025, Membranes 15, 224"
    hoof = "Van Hoof et al. 2004, as quoted by Do Thi et al. 2025"
    full = "capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA"
    part = "no labor, insurance or offsites (per Khan et al.)"
    dothi = "Do Thi et al. 2025, Results Eng. 25, 104058"
    no_labor = "capital and utilities only; 99.9 wt% IPA; membrane at 2007 prices; not restated"
    return [
        {"process": "distillation + HybSi pervaporation", "eur_t": 162.0, "source": khan,
         "scope": full, "eur_t_2024": 162.0},
        {"process": "stand-alone HybSi pervaporation", "eur_t": 173.0, "source": khan,
         "scope": full, "eur_t_2024": 173.0},
        {"process": "distillation + pervaporation + distillation", "eur_t": 274.0, "source": khan,
         "scope": full, "eur_t_2024": 274.0},
        {"process": "azeotropic distillation (benzene)", "eur_t": 279.0, "source": khan,
         "scope": full, "eur_t_2024": 279.0},
        {"process": "distillation + ceramic pervaporation", "eur_t": 65.85, "source": hoof,
         "scope": part, "eur_t_2024": 65.85 * up},
        {"process": "azeotropic distillation", "eur_t": 130.04, "source": hoof,
         "scope": part, "eur_t_2024": 130.04 * up},
        {"process": "distillation + PERVAP 4100", "eur_t": 294000 / 4000, "source": dothi,
         "scope": no_labor, "eur_t_2024": 294000 / 4000},
        {"process": "same + second column, heat integrated", "eur_t": 275000 / 4000,
         "source": dothi, "scope": no_labor, "eur_t_2024": 275000 / 4000},
    ]  # fmt: skip


def cost_inputs(run: dict) -> dict[str, float]:
    return {**tea.quantities(run), "product_kg_h": run["streams"]["product"]["total_kg_h"]}


def main() -> int:
    logging.disable(logging.WARNING)
    meta = {
        **provenance(),
        "config_hash": sha256(FROZEN_C3_PATH),
        "cost_basis_hash": sha256(tea.BASIS_PATH),
    }
    if not meta["source_tree_clean"]:
        print("WARNING: src/, scripts/ or configs/ differ from the recorded git_sha")
    opt, main_run = optimization()
    write("c3-optimization.json", {"provenance": meta, **opt})
    write("c3-scans.json", {"provenance": meta, **scans()})
    lit = literature()
    write("c3-literature.json", {"provenance": meta, "check": lit, "levels": published_levels()})
    if not main_run.ok:
        print("main optimization failed:", main_run.detail)
        return 1
    # the tray scan's cheapest count under the nominal stage-cost exponent, to test how firm it is
    short = optimize(Scenario.baseline(basis="c3", n_trays=12, feed_tray=9))
    designs = {
        "baseline": main_run.baseline,
        "optimized": main_run.optimum,
        "optimized_12_trays": short.optimum,
    }
    mc, _ = monte_carlo({k: cost_inputs(r) for k, r in designs.items()})
    write("c3-monte-carlo.json", {"provenance": meta, **mc})
    print(json.dumps(mc["against_baseline"], indent=1))
    best = RunResult.from_dict(main_run.optimum).kpis["tac_with_loss_EUR_yr"]
    cfg = frozen_c3()["optimization"]
    ok = (
        main_run.n_verified_starts >= cfg["min_verified_starts"]
        and best <= main_run.baseline["kpis"]["tac_with_loss_EUR_yr"]
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
