"""Gate C2 evidence: run the frozen cases and write evidence/c2-*.json.

    python scripts/c2_evidence.py          # everything (needs IPOPT)
    python scripts/c2_evidence.py --one    # internal: one scenario from stdin, JSON to stdout

Files (committed, unlike other evidence):
- c2-baseline.json              baseline with both parameter sets: streams, duties, residuals
- c2-cold-starts.json           10 fresh Python processes per parameter set
- c2-scenarios.json             frozen scenario list: outcome, KPIs, timing; summary statistics
- c2-scenario-results.json      the full result of every scenario (compact), for re-verification
- c2-parameter-comparison.json  design mode and rating mode (configs/c2/frozen.json)

Exit code 0 only if both baselines succeed, all cold starts succeed and agree, and no scenario
ended in verification_failure. Failed and infeasible scenarios are recorded as they are.
"""

from __future__ import annotations

import hashlib
import json
import logging
import math
import platform
import statistics
import subprocess
import sys
import time
from collections import Counter
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path

from fabchem.enthalpy import h_liq
from fabchem.flowsheet import DEHYDRATOR_LABEL, simulate
from fabchem.ipa_water import MW
from fabchem.scenario import FROZEN_PATH, RunResult, Scenario, frozen

ROOT = Path(__file__).resolve().parent.parent
EVIDENCE = ROOT / "evidence"


def sha256(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], cwd=ROOT, text=True).strip()


def provenance() -> dict:
    return {
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "git_sha": _git("rev-parse", "HEAD"),
        "source_tree_clean": not _git("status", "--porcelain", "--", "src", "scripts", "configs"),
        "config_hash": sha256(FROZEN_PATH),
        "dependency_lock_hash": sha256(ROOT / "requirements.lock"),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "pyomo": version("pyomo"),
        "idaes": version("idaes-pse"),
    }


def write(name: str, payload: dict, compact: bool = False) -> None:
    text = json.dumps(payload, separators=(",", ":")) if compact else json.dumps(payload, indent=1)
    (EVIDENCE / name).write_text(text + "\n", encoding="utf-8")
    print(f"wrote evidence/{name}")


def worst_residual(r: RunResult) -> float | None:
    v = r.verification
    if not v:
        return None
    groups = [*v["unit_residuals"].values(), v["overall_residuals"], v["column_stage_residuals"]]
    return max(max(g.values()) for g in groups)


def ipa_cp_check(r: RunResult) -> dict:
    """Size of the known weakness of the IPA liquid enthalpy above its correlation range:
    dehydrator feed heating with the model against a constant measured heat capacity."""
    cp = 180.3  # J/mol/K, mean 21-81 C, Swietoslawski & Zielenkiewicz 1958 (NIST WebBook)
    cold, hot = r.streams["distillate"], r.streams["dehydrator_feed"]
    dT = hot["T_K"] - cold["T_K"]
    dh = h_liq("ipa", hot["T_K"], math.exp) - h_liq("ipa", cold["T_K"], math.exp)
    excess = hot["kg_h"]["ipa"] / MW["ipa"] / 3600.0 * (dh - cp * dT) / 1e3
    return {
        "measured_mean_cp_J_mol_K": cp,
        "model_mean_cp_J_mol_K": dh / dT,
        "T_range_K": [cold["T_K"], hot["T_K"]],
        "excess_heating_kW": excess,
        "excess_pct_of_total_heating": 100 * excess / r.kpis["total_heating_kW"],
    }


def cold_start(sc: Scenario) -> tuple[RunResult, float]:
    """Run in a new interpreter that is given the scenario and nothing else."""
    t0 = time.perf_counter()
    p = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--one"],
        input=json.dumps(sc.to_dict()),
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    wall = time.perf_counter() - t0
    if p.returncode != 0:
        return RunResult("solver_failure", sc.to_dict(), detail=p.stderr[-500:]), wall
    return RunResult.from_dict(json.loads(p.stdout.splitlines()[-1])), wall


def run_cold_starts() -> dict:
    cfg = frozen()["cold_starts"]
    limit = frozen()["tolerances"]["cold_start_kpi_relative_spread"]
    out: dict = {"definition": cfg["definition"], "spread_limit": limit, "sets": {}}
    for key in cfg["sets"]:
        runs = [cold_start(Scenario.baseline(nrtl_set=key)) for _ in range(cfg["n"])]
        ok = [r for r, _ in runs if r.ok]
        spread = None
        if len(ok) == len(runs):
            spread = max(
                (max(v) - min(v)) / abs(statistics.fmean(v))
                for v in ([r.kpis[k] for r in ok] for k in ok[0].kpis)
            )
        out["sets"][key] = {
            "n": len(runs),
            "n_success": len(ok),
            "max_kpi_relative_spread": spread,
            "passed": spread is not None and spread < limit,
            "runs": [
                {
                    "status": r.status,
                    "termination_condition": r.solver.get("termination_condition"),
                    "ipopt_iterations": r.solver.get("ipopt_iterations"),
                    "verification_passed": r.verification.get("passed", False),
                    "worst_balance_residual": worst_residual(r),
                    "simulate_s": r.wall_time_s,
                    "process_s": wall,
                }
                for r, wall in runs
            ],
        }
        print(f"cold starts {key}: {len(ok)}/{len(runs)}, KPI spread {spread}")
    return out


def run_scenarios() -> tuple[dict, dict]:
    rows, full = [], {}
    simulate(Scenario.baseline())  # discarded: IDAES import time is not solve time
    for spec in frozen()["scenarios"]:
        r = simulate(Scenario.baseline(**spec["overrides"]))
        full[spec["name"]] = r.to_dict()
        rows.append(
            {
                "name": spec["name"],
                "overrides": spec["overrides"],
                "expected": spec["expected"],
                "status": r.status,
                "as_expected": r.status == spec["expected"],
                "detail": r.detail,
                "termination_condition": r.solver.get("termination_condition"),
                "ipopt_iterations": r.solver.get("ipopt_iterations"),
                "worst_balance_residual": worst_residual(r),
                "vle_extrapolated": r.applicability.get("vle_extrapolated"),
                "wall_time_s": r.wall_time_s,
                "kpis": r.kpis,
            }
        )
        if r.status == "solver_failure" and r.scenario["column_spec"] == "composition":
            rows[-1]["diagnosis"] = diagnose_spec(Scenario(**r.scenario))
        print(f"  {spec['name']:26s} {r.status:24s} {r.wall_time_s:6.2f} s  {r.detail}")

    def dist(times: list[float]) -> dict:
        q = statistics.quantiles(times, n=20, method="inclusive") if len(times) > 1 else times * 19
        return {
            "n": len(times),
            "min": min(times),
            "median": statistics.median(times),
            "p95": q[18],
            "max": max(times),
        }

    status = Counter(r["status"] for r in rows)
    summary = {
        "n": len(rows),
        "n_success": status["success"],
        "success_rate": status["success"] / len(rows),
        "outcomes": {k: status.get(k, 0) for k in ("success", *frozen()["failure_types"])},
        "n_as_expected": sum(r["as_expected"] for r in rows),
        "wall_time_s": {
            "all": dist([r["wall_time_s"] for r in rows]),
            "success": dist([r["wall_time_s"] for r in rows if r["status"] == "success"]),
        },
        "timing_note": "single process, one warm-up run discarded; model build + solve + check",
    }
    return {"summary": summary, "scenarios": rows}, full


def diagnose_spec(sc: Scenario) -> dict:
    """Why did a composition-specified column fail? At the distillate flow that the overall
    balance dictates, run the column at both frozen reflux bounds. If the target lies outside
    the distillate compositions reached there, the specification is infeasible within the
    bounds and the failure is not an initialization problem. Informational: it never changes
    the recorded status."""
    assert sc.distillate_ipa_wt is not None and sc.bottoms_ipa_wt is not None
    volatile = sc.feed_kg_h * (1.0 - sc.nonvolatile_wt)
    ipa = sc.feed_kg_h * sc.ipa_wt
    d = (ipa - volatile * sc.bottoms_ipa_wt) / (sc.distillate_ipa_wt - sc.bottoms_ipa_wt)
    reached = {}
    for bound in frozen()["solver"]["reflux_ratio_bounds"]:
        fields = {
            **sc.to_dict(),
            "column_spec": "operation",
            "distillate_ipa_wt": None,
            "bottoms_ipa_wt": None,
            "reflux_ratio": bound,
            "distillate_kg_h": d,
        }
        r = simulate(Scenario(**fields))
        reached[f"reflux_{bound:g}"] = {
            "status": r.status,
            "column_verified": r.verification.get("passed", False),
            "distillate_ipa_wt_pct": r.kpis.get("distillate_ipa_wt_pct"),
            "detail": r.detail,
        }
    target = 100 * sc.distillate_ipa_wt
    low, high = reached.values()  # purity rises with reflux at fixed distillate flow
    if low["column_verified"] and target < low["distillate_ipa_wt_pct"]:
        reason = "below the leanest distillate this column gives (lowest reflux)"
    elif high["column_verified"] and target > high["distillate_ipa_wt_pct"]:
        reason = "above the richest distillate this column gives (highest reflux)"
    else:
        reason = "not shown infeasible"
    return {
        "target_distillate_ipa_wt_pct": target,
        "distillate_kg_h": d,
        "at_reflux_bounds": reached,
        "conclusion": reason,
    }


COMPARED = (
    "reflux_ratio",
    "distillate_ipa_wt_pct",
    "bottoms_ipa_wt_pct_volatile_basis",
    "column_ipa_recovery_pct",
    "product_ipa_wt_pct",
    "product_kg_h",
    "overall_ipa_recovery_pct",
    "column_heating_kW",
    "total_heating_kW",
    "total_cooling_kW",
    "heating_MJ_per_kg_ipa",
)


def compare(design: dict[str, RunResult]) -> dict:
    ref_key, alt_key = frozen()["parameter_comparison"]["sets"]
    ref = design[ref_key]
    rating_input = {
        "column_spec": "operation",
        "distillate_ipa_wt": None,
        "bottoms_ipa_wt": None,
        "reflux_ratio": ref.kpis["reflux_ratio"],
        "distillate_kg_h": ref.streams["distillate"]["total_kg_h"],
        "dehydrator_out_of_range": "flag",
    }
    rating = {
        k: simulate(Scenario.baseline(nrtl_set=k, **rating_input)) for k in (ref_key, alt_key)
    }
    out: dict = {"definition": frozen()["parameter_comparison"], "rating_input": rating_input}
    for mode, runs in (("design", design), ("rating", rating)):
        a, b = runs[ref_key], runs[alt_key]
        out[mode] = {
            "status": {k: r.status for k, r in runs.items()},
            "detail": {k: r.detail for k, r in runs.items()},
            "kpis": {
                m: {
                    ref_key: a.kpis.get(m),
                    alt_key: b.kpis.get(m),
                    "difference": b.kpis[m] - a.kpis[m] if m in a.kpis and m in b.kpis else None,
                }
                for m in COMPARED
            },
            "azeotrope_wt_pct": {
                k: 100 * r.verification["azeotrope"]["wt_ipa"]
                for k, r in runs.items()
                if r.verification
            },
            "applicability": {k: r.applicability for k, r in runs.items()},
            "results": {k: r.to_dict() for k, r in runs.items()},
        }
    return out


def main() -> int:
    logging.disable(logging.WARNING)
    if sys.argv[1:] == ["--one"]:
        print(json.dumps(simulate(Scenario(**json.loads(sys.stdin.read()))).to_dict()))
        return 0

    meta = provenance()
    if not meta["source_tree_clean"]:
        print("WARNING: src/, scripts/ or configs/ differ from the recorded git_sha")
    keys = frozen()["parameter_comparison"]["sets"]
    design = {k: simulate(Scenario.baseline(nrtl_set=k)) for k in keys}
    write(
        "c2-baseline.json",
        {
            "provenance": meta,
            "dehydrator": DEHYDRATOR_LABEL,
            "ipa_cp_check": {k: ipa_cp_check(r) for k, r in design.items() if r.ok},
            "results": {k: r.to_dict() for k, r in design.items()},
        },
    )
    if not all(r.ok for r in design.values()):
        print("baseline failed:", {k: (r.status, r.detail) for k, r in design.items()})
        return 1
    cold = run_cold_starts()
    write("c2-cold-starts.json", {"provenance": meta, **cold})
    scen, full = run_scenarios()
    write("c2-scenarios.json", {"provenance": meta, **scen})
    write("c2-scenario-results.json", {"provenance": meta, "results": full}, compact=True)
    write("c2-parameter-comparison.json", {"provenance": meta, **compare(design)})
    print(json.dumps(scen["summary"], indent=1))
    ok = (
        all(s["passed"] for s in cold["sets"].values())
        and scen["summary"]["outcomes"]["verification_failure"] == 0
    )
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
