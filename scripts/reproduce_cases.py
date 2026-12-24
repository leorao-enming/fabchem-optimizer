"""Rebuild the three frozen case studies (needs IPOPT, about 2 minutes).

    python scripts/reproduce_cases.py [case ...]
    python scripts/reproduce_cases.py --check    solve again, compare with the committed KPIs

Inputs: configs/cases/<case>.json, configs/c3/frozen.json, configs/cost_basis.json. Output per case
in cases/<case>/: results.json, results.csv, manifest.json, figures/*.png, README.md with a
conclusion whose numbers are filled in from the manifest KPIs. Nothing here is edited by hand.
Points that fail stay in the results with their status.
"""

from __future__ import annotations

import csv
import hashlib
import json
import logging
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"
CASES = ("validated-baseline", "baseline-vs-optimized", "stress-scenarios")
KEY = "tac_with_loss_EUR_yr"
MARZAL, BARBIERI = "marzal1996_100kpa", "barbieri2024"


def config_hash(case: str) -> str:
    """Hash of every frozen input of a case."""
    h = hashlib.sha256()
    for p in (
        CONFIGS / "cases" / f"{case}.json",
        CONFIGS / "c2" / "frozen.json",
        CONFIGS / "c3" / "frozen.json",
        CONFIGS / "cost_basis.json",
    ):
        h.update(p.read_bytes())
    return "sha256:" + h.hexdigest()


def case_config(case: str) -> dict[str, Any]:
    return json.loads((CONFIGS / "cases" / f"{case}.json").read_text(encoding="utf-8"))


def scenario(cfg: dict[str, Any], **changes: Any) -> Any:
    from fabchem.scenario import Scenario

    return Scenario.baseline(**{**cfg["scenario"], **changes})


# ------------------------------------------------------------------ case 1
def validated_baseline(cfg: dict[str, Any]) -> dict[str, Any]:
    from fabchem.flowsheet import simulate

    runs = {key: simulate(scenario(cfg, nrtl_set=key)).to_dict() for key in cfg["nrtl_sets"]}
    r, alt = runs[MARZAL], runs[BARBIERI]
    kp = r["kpis"]
    residuals = [x for u in r["verification"]["unit_residuals"].values() for x in u.values()]
    residuals += list(r["verification"]["overall_residuals"].values())
    kpis = {
        **kp,
        "worst_unit_or_overall_residual": max(residuals),
        "azeotrope_margin_wt_pct": r["verification"]["azeotrope_margin_wt_pct"],
        "barbieri_total_heating_kW": alt["kpis"]["total_heating_kW"],
        "barbieri_" + KEY: alt["kpis"][KEY],
        "heating_change_with_barbieri_pct": 100
        * (alt["kpis"]["total_heating_kW"] / kp["total_heating_kW"] - 1),
    }
    rows = [
        {"nrtl_set": k, "quantity": n, "value": v}
        for k, x in runs.items()
        for n, v in x["kpis"].items()
    ]
    text = f"""The baseline turns 1000 kg/h of 40 wt% IPA into {kpis["product_kg_h"]:.1f} kg/h of {kpis["product_ipa_wt_pct"]:.1f} wt% IPA and recovers
{kpis["overall_ipa_recovery_pct"]:.2f} % of the IPA. The column stops at {kpis["distillate_ipa_wt_pct"]:.0f} wt%, {kpis["azeotrope_margin_wt_pct"]:.1f} points below the model azeotrope, and the
membrane removes the rest of the water; heating is {kpis["total_heating_kW"]:.0f} kW ({kpis["heating_MJ_per_kg_ipa"]:.2f} MJ per kg IPA). Mass, component and
energy balances close to {kpis["worst_unit_or_overall_residual"]:.0e} on every unit and overall, which shows closure and not physical accuracy. The
screening-level cost is {kpis[KEY] / 1e3:,.0f} k€/yr including lost IPA, or {kpis["lcos_EUR_t"]:.0f} €/t of product without it. Switching to the
other NRTL set changes heating by {kpis["heating_change_with_barbieri_pct"]:+.1f} %; both sets are used slightly outside their fitted pressure."""
    return {"runs": runs, "kpis": kpis, "rows": rows, "conclusion": text, "lead": r}


# ------------------------------------------------------------------ case 2
def baseline_vs_optimized(cfg: dict[str, Any]) -> dict[str, Any]:
    from fabchem import tea
    from fabchem.optimize import optimize
    from fabchem.uncertainty import monte_carlo

    opts = {
        key: optimize(scenario(cfg, nrtl_set=key), cfg["objective"]) for key in cfg["nrtl_sets"]
    }
    main, alt = opts[MARZAL], opts[BARBIERI]
    if not main.ok or not alt.ok:
        raise SystemExit(f"optimization failed: {main.detail} {alt.detail}")
    b, o = main.baseline, main.optimum
    q = {
        name: {**tea.quantities(r), "product_kg_h": r["streams"]["product"]["total_kg_h"]}
        for name, r in (("baseline", b), ("optimized", o))
    }
    mc, samples = monte_carlo(q)
    vs = mc["against_baseline"]["optimized"]
    d = {n: mc["designs"][n][KEY] for n in q}
    kpis: dict[str, Any] = {}
    for n in b["kpis"]:
        kpis["baseline_" + n], kpis["optimized_" + n] = b["kpis"][n], o["kpis"][n]
    for name in q:
        for p in ("p5", "p50", "p95", "mean"):
            kpis[f"mc_{name}_{p}_EUR_yr"] = d[name][p]
        for p in ("p5", "p50", "p95"):
            kpis[f"mc_{name}_lcos_{p}_EUR_t"] = mc["designs"][name]["lcos_EUR_t"][p]
    saving = b["kpis"][KEY] - o["kpis"][KEY]
    kpis.update(
        saving_EUR_yr=saving,
        saving_pct=100 * saving / b["kpis"][KEY],
        saving_from_lost_ipa_EUR_yr=b["kpis"]["ipa_loss_EUR_yr"] - o["kpis"]["ipa_loss_EUR_yr"],
        heating_change_kW=o["kpis"]["total_heating_kW"] - b["kpis"]["total_heating_kW"],
        barbieri_saving_EUR_yr=alt.baseline["kpis"][KEY] - alt.optimum["kpis"][KEY],
        barbieri_minus_marzal_optimum_EUR_yr=alt.optimum["kpis"][KEY] - o["kpis"][KEY],
        verified_starts=main.n_verified_starts,
        n_starts=len(main.starts),
        optimum_range_EUR_yr=main.objective_range[1] - main.objective_range[0],
        mc_overlap=vs["overlap"],
        mc_probability_cheaper=vs["probability_cheaper_same_draw"],
        mc_saving_p5_EUR_yr=vs["saving_EUR_yr"]["p5"],
        mc_saving_p50_EUR_yr=vs["saving_EUR_yr"]["p50"],
        mc_saving_p95_EUR_yr=vs["saving_EUR_yr"]["p95"],
        **{"decision_" + k: v for k, v in main.decisions.items()},
    )
    rows = [
        {
            "quantity": n,
            "baseline": v,
            "optimized": o["kpis"][n],
            "difference": o["kpis"][n] - v,
        }
        for n, v in b["kpis"].items()
    ]
    text = f"""On the same feed, tray count and cost basis the optimizer lowers the cost including lost IPA by {saving / 1e3:.1f} k€/yr
({kpis["saving_pct"]:.1f} %), from {b["kpis"][KEY] / 1e3:.0f} to {o["kpis"][KEY] / 1e3:.0f} k€/yr. Of that, {kpis["saving_from_lost_ipa_EUR_yr"] / 1e3:.1f} k€/yr is IPA that
is no longer lost; heating falls by {-kpis["heating_change_kW"]:.1f} kW because the column makes a leaner distillate
({o["kpis"]["distillate_ipa_wt_pct"]:.1f} wt%) and the membrane does more. The bottoms composition and the feed subcooling end on bounds we chose, and the
product purity sits exactly on its specification. {main.n_verified_starts} of {len(main.starts)} starting points reach the same verified optimum; the other did not converge.
Cost uncertainty ({d["optimized"]["p5"] / 1e3:.0f} to {d["optimized"]["p95"] / 1e3:.0f} k€/yr, 5-95 %) is much wider than the saving and the two distributions overlap by {100 * vs["overlap"]:.0f} %, but on
equal assumptions the optimized design is cheaper in {100 * vs["probability_cheaper_same_draw"]:.0f} % of {mc["n"]} draws."""
    return {
        "optimizations": {k: x.to_dict() for k, x in opts.items()},
        "monte_carlo": mc,
        "kpis": kpis,
        "rows": rows,
        "conclusion": text,
        "lead": o,
        "samples": samples,
    }


# ------------------------------------------------------------------ case 3
def point(cfg: dict[str, Any], **changes: Any) -> dict[str, Any]:
    """One stress point: baseline decisions kept, and re-optimized."""
    from fabchem.flowsheet import simulate
    from fabchem.optimize import optimize

    sc = scenario(cfg, **changes)
    kept, best = simulate(sc), optimize(sc, cfg["objective"], cfg["starts"])
    names = (KEY, "lcos_EUR_t", "total_heating_kW", "membrane_area_m2", "product_kg_h")
    return {
        "kept_status": kept.status,
        "kept_detail": kept.detail,
        **{"kept_" + n: kept.kpis.get(n) if kept.ok else None for n in names},
        "optimized_status": best.status,
        "optimized_detail": best.detail,
        "verified_starts": best.n_verified_starts,
        **{"optimized_" + n: best.optimum["kpis"][n] if best.ok else None for n in names},
        **{"decision_" + k: v for k, v in best.decisions.items()},
        "active": "; ".join(best.active),
    }


def changes_for(name: str, x: float) -> dict[str, Any]:
    if name == "feed_ipa_wt":
        return {"ipa_wt": x, "water_wt": round(1.0 - 0.02 - x, 10)}
    if name == "product_ipa_wt":
        return {name: x}
    return {"cost_overrides": {name: x}}


def tornado(design: dict[str, Any]) -> list[dict[str, Any]]:
    from fabchem import tea

    q, base = tea.quantities(design), tea.base_values()
    out = []
    for name, d in tea.cost_basis()["distributions"].items():
        if name == "note":
            continue
        lo, hi = (d.get("tri") or d["uniform"])[0], (d.get("tri") or d["uniform"])[-1]
        cost = [tea.annual_cost(q, {**base, name: v})["tac_with_loss_EUR_yr"] for v in (lo, hi)]
        out.append(
            {
                "parameter": name,
                "low": lo,
                "high": hi,
                "cost_at_low": cost[0],
                "cost_at_high": cost[1],
            }
        )
    return sorted(out, key=lambda r: -abs(r["cost_at_high"] - r["cost_at_low"]))


def stress_scenarios(cfg: dict[str, Any]) -> dict[str, Any]:
    from fabchem.flowsheet import simulate
    from fabchem.optimize import optimize

    rows = [
        {"sweep": name, "x": x, **point(cfg, **changes_for(name, x))}
        for name, s in cfg["sweeps"].items()
        for x in s["values"]
    ]
    surface = []
    for x in cfg["response_surface"]["feed_ipa_wt"]:
        for price in cfg["response_surface"]["steam_price"]:
            sc = scenario(
                cfg, **changes_for("feed_ipa_wt", x), cost_overrides={"steam_price": price}
            )
            o = optimize(sc, cfg["objective"], cfg["starts"])
            surface.append(
                {
                    "feed_ipa_wt": x,
                    "steam_price": price,
                    "status": o.status,
                    "lcos_EUR_t": o.optimum["kpis"]["lcos_EUR_t"] if o.ok else None,
                }
            )
    grid = []
    for x in cfg["feasibility_map"]["feed_ipa_wt"]:
        for d in cfg["feasibility_map"]["distillate_ipa_wt"]:
            r = simulate(scenario(cfg, **changes_for("feed_ipa_wt", x), distillate_ipa_wt=d))
            grid.append(
                {"feed_ipa_wt": x, "distillate_ipa_wt": d, "status": r.status, "detail": r.detail}
            )
    base = optimize(scenario(cfg), cfg["objective"], cfg["starts"])
    swing = tornado(base.optimum)
    at = {(r["sweep"], r["x"]): r for r in rows}
    lcos = "optimized_lcos_EUR_t"
    counts: dict[str, int] = {}
    for g in grid:
        counts[g["status"]] = counts.get(g["status"], 0) + 1
    feeds = [r for r in rows if r["sweep"] == "feed_ipa_wt" and r["optimized_status"] == "success"]
    lean, rich = feeds[0], feeds[-1]
    s_lo, s_hi = at["steam_price", 10.0], at["steam_price", 105.0]
    gain = {
        name: max(
            r["kept_" + KEY] - r["optimized_" + KEY]
            for r in rows
            if r["sweep"] == name and r["kept_status"] == r["optimized_status"] == "success"
        )
        for name in cfg["sweeps"]
    }
    unsettled = sum("maxIter" in g["detail"] for g in grid)
    no_surface = sum(r["status"] != "success" for r in surface)
    kpis = {
        "map_iteration_limit": unsettled,
        "surface_points_without_result": no_surface,
        "steam_low_lcos_EUR_t": s_lo[lcos],
        "steam_high_lcos_EUR_t": s_hi[lcos],
        "steam_low_heating_kW": s_lo["optimized_total_heating_kW"],
        "steam_high_heating_kW": s_hi["optimized_total_heating_kW"],
        "feed_leanest_solved_ipa_wt": lean["x"],
        "feed_leanest_lcos_EUR_t": lean[lcos],
        "feed_richest_solved_ipa_wt": rich["x"],
        "feed_richest_lcos_EUR_t": rich[lcos],
        "purity_99_lcos_EUR_t": at["product_ipa_wt", 0.99][lcos],
        "purity_99_5_lcos_EUR_t": at["product_ipa_wt", 0.995][lcos],
        "largest_tornado_parameter": swing[0]["parameter"],
        "largest_tornado_swing_EUR_yr": abs(swing[0]["cost_at_high"] - swing[0]["cost_at_low"]),
        "sweep_points": len(rows),
        "sweep_points_optimized": sum(r["optimized_status"] == "success" for r in rows),
        "map_points": len(grid),
        **{"map_" + k: v for k, v in counts.items()},
        **{f"largest_reoptimization_gain_{k}_EUR_yr": v for k, v in gain.items()},
    }
    text = f"""Raising the steam price from 10 to 105 €/t raises the optimized separation cost from {s_lo[lcos]:.0f} to {s_hi[lcos]:.0f} €/t, but heating only moves
from {s_lo["optimized_total_heating_kW"]:.0f} to {s_hi["optimized_total_heating_kW"]:.0f} kW: the energy demand is set by the separation and there is little left to trade. Feed composition matters as much: from
{100 * rich["x"]:.0f} to {100 * lean["x"]:.0f} wt% IPA in the feed the cost rises from {rich[lcos]:.0f} to {lean[lcos]:.0f} €/t, because fixed cost is spread over less product. Relaxing the
purity from 99.5 to 99.0 wt% saves {at["product_ipa_wt", 0.995][lcos] - at["product_ipa_wt", 0.99][lcos]:.1f} €/t; above 99.5 wt% the model refuses to answer because the flux data end there. In
the feasibility map {len(grid) - counts.get("success", 0)} of {len(grid)} points have no valid result: targets beyond the azeotrope cannot be reached, and lean targets fail because
even the lowest reflux gives a richer distillate. Of these, {unsettled} ended at the iteration limit and were not proven infeasible, though they lie in
the same two regions. {no_surface} of {len(surface)} response-surface points also has no verified optimum and is shown as missing."""
    return {
        "sweeps": rows,
        "response_surface": surface,
        "feasibility_map": grid,
        "tornado": swing,
        "kpis": kpis,
        "rows": rows,
        "conclusion": text,
        "lead": base.optimum,
    }


RUN = {
    "validated-baseline": validated_baseline,
    "baseline-vs-optimized": baseline_vs_optimized,
    "stress-scenarios": stress_scenarios,
}
CAPTIONS = {
    "stream-diagram.png": "Baseline flowsheet, 1000 kg/h feed, Marzal 1996 set. The column stops below the azeotrope; the membrane finishes the job.",
    "column-profile.png": "Temperature and liquid composition by stage, baseline. Stage 1 is the top tray, stage 21 the reboiler.",
    "cost-breakdown.png": "Annual cost by item, baseline, 2024 EUR. Steam, labor and the membrane modules dominate.",
    "cost-change.png": "Change of each annual cost item from baseline to optimum, same feed and prices. Less lost IPA is the largest gain.",
    "monte-carlo.png": "Annual cost including lost IPA for both fixed designs, 5000 common draws, seed 20261224. The distributions overlap almost completely.",
    "saving-distribution.png": "Saving on equal draws, 5000 draws, seed 20261224. Its sign is firm, its size is not.",
    "sensitivity.png": "Separation cost against steam price, feed composition and product purity, re-optimized and with baseline decisions. Purity stops at 99.5 wt%.",
    "tornado.png": "Annual cost of the optimized design with one cost parameter at a time at the ends of its range. Membrane life has the widest effect.",
    "response-surface.png": "Re-optimized separation cost, EUR/t, over feed composition and steam price. A lean feed costs more than expensive steam.",
    "feasibility-map.png": "Outcome of simulate() over feed composition and distillate target, other decisions at baseline. Only the middle band has a valid design.",
}  # fmt: skip


def write_case(name: str, out: dict[str, Any], wall: float) -> None:
    from c2_evidence import _git, sha256
    from case_figures import FIGURES

    import fabchem
    from fabchem import tea

    folder = ROOT / "cases" / name
    (folder / "figures").mkdir(parents=True, exist_ok=True)
    keep = {
        k: v for k, v in out.items() if k not in ("rows", "conclusion", "lead", "samples", "kpis")
    }
    (folder / "results.json").write_text(json.dumps(keep, indent=1) + "\n", encoding="utf-8")
    cols = list(dict.fromkeys(k for r in out["rows"] for k in r))
    with (folder / "results.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols, lineterminator="\n")
        w.writeheader()
        w.writerows(out["rows"])

    now, sha = datetime.now(UTC), _git("rev-parse", "HEAD")
    warnings = list(out["lead"]["warnings"])
    if _git("status", "--porcelain", "--", "src", "scripts", "configs"):
        warnings.append("src/, scripts/ or configs/ had uncommitted changes")
    solver = out["lead"]["solver"]
    manifest: dict[str, Any] = {
        "run_id": f"{name}-{now.strftime('%Y%m%dT%H%M%SZ')}",
        "case_name": name,
        "timestamp_utc": now.isoformat(),
        "git_sha": sha,
        "app_version": fabchem.__version__,
        "dependency_lock_hash": sha256(ROOT / "requirements.lock"),
        "config_hash": config_hash(name),
        "solver": {k: solver[k] for k in ("name", "version", "termination_condition")},
        "wall_time_s": round(wall, 2),
        "warnings": warnings,
        "kpis": out["kpis"],
    }
    if "monte_carlo" in out:
        text = json.dumps(tea.cost_basis()["distributions"], sort_keys=True).encode()
        manifest["monte_carlo"] = {
            "n_samples": out["monte_carlo"]["n"],
            "distribution_assumptions_hash": "sha256:" + hashlib.sha256(text).hexdigest(),
        }
    (folder / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", encoding="utf-8")

    pictures = FIGURES[name](out, folder / "figures")
    lines = [
        f"# {name}",
        "",
        f"Generated by `make cases` (run `{manifest['run_id']}`). Do not edit.",
        "",
        f"Input: `configs/cases/{name}.json`. Numbers: `manifest.json` (KPIs), `results.json`, "
        "`results.csv`.",
        "",
        "## Conclusion",
        "",
        " ".join(out["conclusion"].split()),
        "",
        "## Figures",
        "",
    ]
    for p in pictures:
        lines += [f"![{p}](figures/{p})", "", f"*{CAPTIONS[p]}*", ""]
    lines += ["## Warnings", "", *(f"- {x}" for x in warnings), ""]
    (folder / "README.md").write_text("\n".join(lines), encoding="utf-8")


# Counts of solves that end at the iteration limit. They depend on the machine, so they are printed but do
# not decide the comparison (ADR 0006). Do not add a KPI here without a new decision of the owner.
REPORT_ONLY = ("verified_starts", "map_iteration_limit", "surface_points_without_result")


def compare(name: str, kpis: dict[str, Any], tol: float = 1e-5) -> bool:
    """Fresh KPIs against the committed manifest. Residuals are compared with their limit.

    KPIs in REPORT_ONLY are printed when they differ. `verified_starts` must still reach the frozen C3 minimum.
    """
    path = ROOT / "cases" / name / "manifest.json"
    old = json.loads(path.read_text(encoding="utf-8"))["kpis"]
    criteria = json.loads((ROOT / "configs/c3/frozen.json").read_text(encoding="utf-8"))
    minimum = criteria["optimization"]["min_verified_starts"]
    reported = []
    bad = [f"{k}: only in one of the two" for k in old.keys() ^ kpis.keys()]
    for k in old.keys() & kpis.keys():
        a, b = old[k], kpis[k]
        if k == "worst_unit_or_overall_residual":
            ok = b < 1e-6
        elif k == "optimum_range_EUR_yr":
            ok = b < 1.0  # EUR/yr; solver noise, zero up to rounding
        elif k in REPORT_ONLY:
            ok = k != "verified_starts" or b >= minimum
            if a != b:
                reported.append(f"{k}: committed {a}, now {b}")
        elif isinstance(a, float) and isinstance(b, float):
            ok = abs(a - b) <= tol * max(abs(a), 1e-3)
        else:
            ok = a == b
        if not ok:
            bad.append(f"{k}: committed {a}, now {b}")
    print(f"{name}: {len(old)} KPIs, {len(bad)} differ")
    for line in sorted(bad):
        print("  ", line)
    for line in sorted(reported):
        print("   reported only (ADR 0006):", line)
    return not bad


def main() -> int:
    logging.disable(logging.WARNING)
    import idaes  # noqa: F401  (puts the solver on the path)
    from pyomo.environ import SolverFactory

    if not SolverFactory("ipopt").available(exception_flag=False):
        print("IPOPT is not available: run `idaes get-extensions` first", file=sys.stderr)
        return 1
    check = "--check" in sys.argv
    names = [a for a in sys.argv[1:] if a != "--check"] or list(CASES)
    same = True
    for name in names:
        t0 = time.perf_counter()
        out = RUN[name](case_config(name))
        if check:
            same &= compare(name, out["kpis"])
            continue
        write_case(name, out, time.perf_counter() - t0)
        print(f"{name}: {time.perf_counter() - t0:.0f} s")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
