"""Run engineering validation and write evidence/validation-summary.json.

Checks:
- evidence_pipeline_smoke (mandatory): still the P0 placeholder - proves schema + CI
  wiring only. Optimization checks land in C3.
- c0_flash_spike (NOT mandatory): the ADR 0001 solver-feasibility spike
  (scripts/c0_flash_spike.py). Non-mandatory on purpose: it needs the IDAES binary
  extensions (`idaes get-extensions`), which CI does not install - when IPOPT is
  unavailable the check is recorded as not run, not as a pass. When it does run,
  the solver name/version/termination condition are recorded in the summary's
  `solver` field as ADR 0001 requires. It validates the solver stack only, never
  IPA/water thermodynamics (its NRTL parameters are placeholders).
- c1_tdep_nrtl_check, c1_tdep_init_check (NOT mandatory, same reason): the C1
  T-dependent NRTL property package checked against the independent reference, and its
  initializer on 140 phase states. They verify the implementation; they are not the C1
  VLE gate (that is scripts/c1_nrtl_crosscheck.py and docs/model-basis-memo.md).
- c2_frozen_config, c2_reverification, c2_cold_starts, c2_scenarios, c2_parameter_comparison
  (mandatory, no solver needed): the committed Gate C2 evidence (evidence/c2-*.json) belongs to
  the frozen configuration, and every stored result is verified again from its numbers alone.
- c2_live_baseline (mandatory when IPOPT is available, otherwise recorded as NOT RUN): solves
  the baseline again with both parameter sets and compares it with the committed evidence.
"""

import hashlib
import json
import subprocess
import sys
import tomllib
from datetime import UTC, datetime
from pathlib import Path

try:
    import jsonschema
except ImportError:
    print("jsonschema not installed — run `make setup` first.", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parent.parent
SCHEMA_PATH = ROOT / "evidence" / "validation-summary.schema.json"
OUTPUT_PATH = ROOT / "evidence" / "validation-summary.json"


def git_sha() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


SPIKE_RESULT_PATH = ROOT / "evidence" / "c0-spike-result.json"


def ipopt_version() -> str | None:
    try:
        import idaes  # noqa: F401  (adds the IDAES extensions dir to PATH)
        from pyomo.environ import SolverFactory

        solver = SolverFactory("ipopt")
        if not solver.available(exception_flag=False):
            return None
        return ".".join(str(v) for v in solver.version())
    except Exception:
        return None


def run_flash_spike() -> tuple[dict, dict | None]:
    """Returns (check, solver_record). solver_record is None when the spike did not run."""
    version = ipopt_version()
    if version is None:
        check = {
            "name": "c0_flash_spike",
            "mandatory": False,
            "passed": False,
            "detail": "NOT RUN: ipopt unavailable (run `idaes get-extensions`); see ADR 0001.",
        }
        return check, None

    result = subprocess.run(
        [sys.executable, "scripts/c0_flash_spike.py"], cwd=ROOT, capture_output=True, text=True
    )
    passed = result.returncode == 0
    detail = "ADR 0001 spike (placeholder NRTL; solver feasibility only): "
    solver = {"name": "ipopt", "version": version, "termination_condition": "unknown"}
    try:
        report = json.loads(SPIKE_RESULT_PATH.read_text(encoding="utf-8"))
        final = report["strategy_final_nrtl_direct_scaled_eps"]
        solver["termination_condition"] = final["baseline"]["idaes"]["termination_condition"]
        detail += (
            f"cold start {final['summary']['cold_start_valid']}, "
            f"sweep {final['summary']['sweep_valid']} valid vs independent reference"
        )
    except Exception as exc:
        detail += f"result file unreadable ({type(exc).__name__})"
    return {
        "name": "c0_flash_spike",
        "mandatory": False,
        "passed": passed,
        "detail": detail,
    }, solver


C1_SCRIPTS = (
    ("c1_tdep_nrtl_check", "scripts/c1_tdep_nrtl_check.py", "c1-tdep-nrtl-check.json"),
    ("c1_tdep_init_check", "scripts/c1_tdep_init_check.py", "c1-tdep-init-check.json"),
)


def run_c1_checks(ipopt_available: bool) -> list[dict]:
    """C1 T-dependent NRTL checks. Non-mandatory for the same reason as the spike (they
    need IPOPT, which the fast CI job does not install); recorded as NOT RUN without it."""
    checks = []
    for name, script, result_file in C1_SCRIPTS:
        if not ipopt_available:
            checks.append(
                {
                    "name": name,
                    "mandatory": False,
                    "passed": False,
                    "detail": "NOT RUN: ipopt unavailable (run `idaes get-extensions`).",
                }
            )
            continue
        result = subprocess.run([sys.executable, script], cwd=ROOT, capture_output=True, text=True)
        checks.append(
            {
                "name": name,
                "mandatory": False,
                "passed": result.returncode == 0,
                "detail": f"{script}: {_c1_detail(name, ROOT / 'evidence' / result_file)}",
            }
        )
    return checks


def _c1_detail(name: str, path: Path) -> str:
    try:
        r = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return f"result file unreadable ({type(exc).__name__})"
    if name == "c1_tdep_nrtl_check":
        return (
            f"{r['n_valid']}/{r['n_runs']} runs valid vs independent reference "
            f"(reference + perturbed starts), worst deviation {r['worst_agreement']:.1e}"
        )
    s = r["summary"]
    return (
        f"new initializer {s['new']['valid']}/{s['new']['n']} valid; IDAES initialize() "
        f"{s['idaes_default']['valid']}/{s['idaes_default']['n']} "
        f"({s['idaes_default']['optimal_but_wrong']} optimal-but-wrong)"
    )


def _check(name: str, passed: bool, detail: str, mandatory: bool = True, **extra: float) -> dict:
    return {
        "name": name,
        "mandatory": mandatory,
        "passed": bool(passed),
        "detail": detail,
        **extra,
    }


def _worst(verification: dict) -> float:
    groups = [
        *verification["unit_residuals"].values(),
        verification["overall_residuals"],
        verification["column_stage_residuals"],
    ]
    return max(max(g.values()) for g in groups)


def run_c2_checks(ipopt_available: bool) -> list[dict]:
    """Gate C2, from the committed evidence files plus one live solve per parameter set."""
    from fabchem.flowsheet import simulate
    from fabchem.scenario import FROZEN_PATH, Scenario, frozen
    from fabchem.verify import verify

    cfg = frozen()
    limit = cfg["tolerances"]["balance_normalized"]
    try:
        base, cold, scen, full, comp = (
            json.loads((ROOT / "evidence" / f"c2-{n}.json").read_text(encoding="utf-8"))
            for n in (
                "baseline",
                "cold-starts",
                "scenarios",
                "scenario-results",
                "parameter-comparison",
            )
        )
    except (OSError, ValueError) as exc:
        return [_check("c2_evidence", False, f"unreadable ({exc}); run `make evidence-c2`")]

    digest = "sha256:" + hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    same = all(f["provenance"]["config_hash"] == digest for f in (base, cold, scen, full, comp))
    checks = [_check("c2_frozen_config", same, f"evidence generated from {digest[:23]}...")]

    stored = [
        *base["results"].values(),
        *full["results"].values(),
        *(r for mode in ("design", "rating") for r in comp[mode]["results"].values()),
    ]
    solved = [r for r in stored if r["column"]]
    again = [verify(r, cfg) for r in solved]
    worst = max(_worst(v) for v in again)
    checks.append(
        _check(
            "c2_reverification",
            all(v["passed"] for v in again) and worst < limit,
            f"{sum(v['passed'] for v in again)}/{len(again)} stored solutions pass again, "
            f"from JSON alone; worst normalized mass/component/energy residual {worst:.1e}",
            tolerance=limit,
            observed=worst,
        )
    )

    sets = cold["sets"]
    enough = all(s["n"] == cfg["cold_starts"]["n"] for s in sets.values())
    checks.append(
        _check(
            "c2_cold_starts",
            enough
            and set(sets) == set(cfg["cold_starts"]["sets"])
            and all(s["passed"] and s["n_success"] == s["n"] for s in sets.values()),
            ", ".join(f"{k} {s['n_success']}/{s['n']}" for k, s in sets.items()),
        )
    )

    # Failures are allowed here (they are results); dropping or relabelling a scenario is not.
    s = scen["summary"]
    listed = [r["name"] for r in scen["scenarios"]] == [x["name"] for x in cfg["scenarios"]]
    consistent = all(full["results"][r["name"]]["status"] == r["status"] for r in scen["scenarios"])
    checks.append(
        _check(
            "c2_scenarios",
            listed
            and consistent
            and s["n"] >= 20
            and s["outcomes"]["verification_failure"] == 0
            and s["outcomes"]["success"] == s["n_success"],
            f"{s['n_success']}/{s['n']} succeeded; "
            + ", ".join(f"{k} {v}" for k, v in s["outcomes"].items() if k != "success")
            + f"; median {s['wall_time_s']['all']['median']:.2f} s",
        )
    )

    d = {m: comp[m]["kpis"]["total_heating_kW"]["difference"] for m in ("design", "rating")}
    checks.append(
        _check(
            "c2_parameter_comparison",
            all(x == "success" for m in d for x in comp[m]["status"].values()),
            "Barbieri minus Marzal(100) total heating: "
            + ", ".join(f"{m} {v:+.2f} kW" for m, v in d.items() if v is not None),
        )
    )

    if not ipopt_available:
        checks.append(
            _check("c2_live_baseline", False, "NOT RUN: ipopt unavailable.", mandatory=False)
        )
        return checks
    spread = 0.0
    ok = True
    for key, ref in base["results"].items():
        r = simulate(Scenario.baseline(nrtl_set=key))
        ok = ok and r.ok
        if r.ok:
            spread = max(spread, *(abs(r.kpis[k] / v - 1.0) for k, v in ref["kpis"].items()))
    tol = cfg["tolerances"]["cold_start_kpi_relative_spread"]
    checks.append(
        _check(
            "c2_live_baseline",
            ok and spread < tol,
            f"fresh solve of both baselines vs evidence, worst KPI difference {spread:.1e}",
            tolerance=tol,
            observed=spread,
        )
    )
    return checks


def app_version() -> str:
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    return tomllib.loads(text)["project"]["version"]


def run_c3_checks(ipopt_available: bool) -> list[dict]:
    """The committed C3 evidence: right inputs, verifies again, meets the frozen criteria."""
    from fabchem import tea
    from fabchem.optimize import optimize
    from fabchem.scenario import FROZEN_C3_PATH, Scenario, frozen, frozen_c3
    from fabchem.verify import verify

    try:
        opt, scan, lit, mc = (
            json.loads((ROOT / "evidence" / f"c3-{n}.json").read_text(encoding="utf-8"))
            for n in ("optimization", "scans", "literature", "monte-carlo")
        )
    except (OSError, ValueError) as exc:
        return [_check("c3_evidence", False, f"unreadable ({exc}); run `make evidence-c3`")]
    want = [
        "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest()
        for p in (FROZEN_C3_PATH, tea.BASIS_PATH)
    ]
    got = [
        [f["provenance"][k] for k in ("config_hash", "cost_basis_hash")]
        for f in (opt, scan, lit, mc)
    ]
    checks = [
        _check("c3_frozen_config", all(g == want for g in got), "criteria and cost basis unchanged")
    ]
    cfg, main = frozen_c3()["optimization"], opt["objectives"]["tac_with_loss"]
    stored = [
        run[k]
        for run in (main, opt["parameter_sets"]["barbieri2024"])
        for k in ("baseline", "optimum")
    ] + [lit["check"]["result"]]
    again = [verify(r, frozen(), frozen_c3(), tea.cost_basis()) for r in stored]
    checks.append(
        _check(
            "c3_reverification",
            all(v["passed"] for v in again),
            f"{sum(v['passed'] for v in again)}/{len(again)} stored designs pass again, "
            "including membrane area and cost",
        )
    )
    checks.append(
        _check(
            "c3_multistart",
            len(main["starts"]) == len(cfg["starts"])
            and main["n_verified_starts"] >= cfg["min_verified_starts"]
            and not main["distinct_optima"],
            f"{main['n_verified_starts']}/{len(main['starts'])} starts reach a verified optimum",
        )
    )
    checks.append(_check("c3_monte_carlo", mc["n"] >= 2000, f"n={mc['n']}, seed={mc['seed']}"))
    comparison = lit["check"]["comparison"]
    inside = sum(c["within"] for c in comparison.values())
    checks.append(
        _check(
            "c3_literature",
            inside == len(comparison),
            f"{inside}/{len(comparison)} published quantities within the frozen tolerance",
            mandatory=False,
        )
    )
    if not ipopt_available:
        checks.append(
            _check("c3_live_optimum", False, "NOT RUN: ipopt unavailable.", mandatory=False)
        )
        return checks
    ref = main["optimum"]["kpis"]["tac_with_loss_EUR_yr"]
    o = optimize(Scenario.baseline(basis="c3"), starts=[cfg["starts"][0]])
    off = abs(o.optimum["kpis"]["tac_with_loss_EUR_yr"] / ref - 1.0) if o.ok else float("inf")
    checks.append(
        _check(
            "c3_live_optimum",
            off < 1e-6,
            f"fresh optimization vs evidence: relative cost difference {off:.1e}",
        )
    )
    return checks


def run_case_checks() -> list[dict]:
    """The three frozen cases: manifest valid, made from the current inputs."""
    from reproduce_cases import CASES, config_hash

    schema = json.loads(
        (ROOT / "evidence" / "case-manifest.schema.json").read_text(encoding="utf-8")
    )
    checks = []
    for name in CASES:
        try:
            path = ROOT / "cases" / name / "manifest.json"
            manifest = json.loads(path.read_text(encoding="utf-8"))
            jsonschema.validate(instance=manifest, schema=schema)
            ok = manifest["config_hash"] == config_hash(name)
            detail = f"run {manifest['run_id']}, inputs {'unchanged' if ok else 'CHANGED'}"
        except (OSError, ValueError, jsonschema.ValidationError) as exc:
            ok, detail = False, f"{type(exc).__name__}: {exc}"[:300]
        checks.append(_check("case_" + name.replace("-", "_"), ok, detail))
    return checks


def build_summary() -> dict:
    spike_check, solver = run_flash_spike()
    c1_checks = run_c1_checks(solver is not None)
    c2_checks = run_c2_checks(solver is not None)
    c3_checks = run_c3_checks(solver is not None)
    summary = {
        "run_id": f"validate-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}",
        "timestamp_utc": datetime.now(UTC).isoformat(),
        "git_sha": git_sha(),
        "app_version": app_version(),
        "checks": [
            {
                "name": "evidence_pipeline_smoke",
                "mandatory": True,
                "passed": True,
                "detail": (
                    "P0 placeholder check — schema + CI wiring only, no engineering result yet."
                ),
            },
            spike_check,
            *c1_checks,
            *c2_checks,
            *c3_checks,
            *run_case_checks(),
        ],
        "warnings": [
            "Gate C1: Gate B stays FAIL (docs/c1-gate-evidence.md, owner decision 2026-12-24).",
            "Gate C2 accepted by the owner (2026-12-24), open items kept open. The dehydration "
            "unit is a reduced-order model, not a rigorous adsorption or membrane design. "
            "No optimization or TEA (C3).",
            "NRTL parameters in the C0 spike are unsourced placeholders, not IPA/water data.",
        ],
    }
    if solver is not None:
        summary["solver"] = solver
    return summary


def main() -> int:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    summary = build_summary()
    jsonschema.validate(instance=summary, schema=schema)

    OUTPUT_PATH.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"wrote {OUTPUT_PATH}")

    mandatory_failures = [c for c in summary["checks"] if c["mandatory"] and not c["passed"]]
    if mandatory_failures:
        print(f"FAILED mandatory checks: {mandatory_failures}", file=sys.stderr)
        return 1

    print("all mandatory checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
