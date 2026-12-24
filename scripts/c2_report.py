"""Write the Gate C2 numbers into docs and README from evidence/c2-*.json.

    python scripts/c2_report.py           # rewrite the generated blocks
    python scripts/c2_report.py --check   # exit 1 if any block differs from the evidence

Only text between `<!-- c2:NAME -->` and `<!-- /c2:NAME -->` is touched.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FILES = (ROOT / "docs" / "c2-gate-evidence.md", ROOT / "README.md")
M, B = "marzal1996_100kpa", "barbieri2024"

LABELS = {
    "reflux_ratio": ("Reflux ratio", 4),
    "distillate_ipa_wt_pct": ("Distillate IPA, wt%", 3),
    "bottoms_ipa_wt_pct_volatile_basis": ("Bottoms IPA, wt% (residue-free)", 4),
    "column_ipa_recovery_pct": ("Column IPA recovery, %", 3),
    "product_ipa_wt_pct": ("Product IPA, wt%", 3),
    "product_kg_h": ("Product, kg/h", 2),
    "overall_ipa_recovery_pct": ("Overall IPA recovery, %", 3),
    "column_heating_kW": ("Preheater + reboiler, kW", 2),
    "total_heating_kW": ("Total heating, kW", 2),
    "total_cooling_kW": ("Total cooling, kW", 2),
    "heating_MJ_per_kg_ipa": ("Heating, MJ per kg IPA product", 3),
}


def load(name: str) -> dict:
    return json.loads((ROOT / "evidence" / f"c2-{name}.json").read_text(encoding="utf-8"))


def table(head: list[str], rows: list[list[str]]) -> str:
    align = ["---"] + ["---:"] * (len(head) - 1)
    return "\n".join("| " + " | ".join(r) + " |" for r in [head, align, *rows])


def streams(res: dict) -> str:
    rows = []
    for name, s in res["streams"].items():
        kg = s["kg_h"]
        rows.append(
            [
                name,
                s["phase"],
                f"{s['T_K'] - 273.15:.2f}",
                f"{s['P_kPa']:.6g}",
                f"{s['total_kg_h']:.3f}",
                *(f"{kg[c]:.3f}" for c in ("ipa", "water", "nonvolatile")),
                f"{100 * s['wt_frac']['ipa']:.3f}",
            ]
        )
    head = ["Stream", "Phase", "T, C", "P, kPa", "kg/h", "IPA", "Water", "Residue", "IPA wt%"]
    return table(head, rows)


def residuals(res: dict) -> str:
    v = res["verification"]
    groups = {
        **v["unit_residuals"],
        "every column stage + condenser (worst)": v["column_stage_residuals"],
        "**whole flowsheet**": v["overall_residuals"],
    }
    cols = ("total_mass", "ipa", "water", "nonvolatile", "energy")
    rows = [[k, *(f"{g[c]:.1e}" if c in g else "-" for c in cols)] for k, g in groups.items()]
    return table(["Unit", "Total mass", "IPA", "Water", "Residue", "Energy"], rows)


def comparison(mode: dict) -> str:
    rows = []
    for k, (label, nd) in LABELS.items():
        r = mode["kpis"][k]
        diff = round(r["difference"], nd) + 0.0  # +0.0 turns -0.0 into 0.0
        rows.append([label, f"{r[M]:.{nd}f}", f"{r[B]:.{nd}f}", f"{diff:+.{nd}f}"])
    az = mode["azeotrope_wt_pct"]
    rows.append(
        ["Model azeotrope, wt% IPA", f"{az[M]:.2f}", f"{az[B]:.2f}", f"{az[B] - az[M]:+.2f}"]
    )
    return table(["Quantity", "Marzal 1996 (100 kPa)", "Barbieri 2024", "Difference"], rows)


def applicability(comp: dict) -> str:
    rows = []
    for mode in ("design", "rating"):
        for key in (M, B):
            a = comp[mode]["applicability"][key]
            fp, ft, ct = (
                a["fitted_pressure_kPa"],
                a["fitted_temperature_K"],
                a["column_temperature_K"],
            )
            what = [
                n
                for n, f in (
                    ("pressure", a["pressure_extrapolated"]),
                    (
                        f"temperature ({a['stages_outside_temperature_range']} of 21 stages)",
                        a["temperature_extrapolated"],
                    ),
                    ("dehydrator feed water", a["dehydrator_extrapolated"]),
                )
                if f
            ]
            rows.append(
                [
                    f"{mode}, {key}",
                    f"{fp[0]:g}-{fp[1]:g}" if fp[0] != fp[1] else f"{fp[0]:g}",
                    f"{ft[0]:.2f}-{ft[1]:.2f}",
                    f"{a['column_pressure_kPa']:g}",
                    f"{ct[0]:.2f}-{ct[1]:.2f}",
                    "**extrapolated:** " + ", ".join(what) if what else "inside",
                ]
            )
    return table(["Run", "Fitted kPa", "Fitted K", "Column kPa", "Column K", "Status"], rows)


def cold_starts(c: dict) -> str:
    rows = []
    for k, s in c["sets"].items():
        t = sorted(r["process_s"] for r in s["runs"])
        rows.append(
            [
                k,
                f"{s['n_success']}/{s['n']}",
                "/".join(str(n) for n in sorted({r["ipopt_iterations"] for r in s["runs"]})),
                f"{max(r['worst_balance_residual'] for r in s['runs']):.1e}",
                f"{s['max_kpi_relative_spread']:.1e}",
                f"{t[0]:.2f}-{t[-1]:.2f}",
            ]
        )
    head = ["Set", "Verified", "IPOPT iterations", "Worst residual", "KPI spread", "Process s"]
    return table(head, rows)


def scenarios(s: dict) -> str:
    rows = []
    for r in s["scenarios"]:
        k = r["kpis"]
        rows.append(
            [
                r["name"],
                r["status"] + ("" if r["as_expected"] else " (**not as predicted**)"),
                f"{k['reflux_ratio']:.3f}" if "reflux_ratio" in k else "-",
                f"{k['overall_ipa_recovery_pct']:.2f}" if "overall_ipa_recovery_pct" in k else "-",
                f"{k['heating_MJ_per_kg_ipa']:.3f}" if "heating_MJ_per_kg_ipa" in k else "-",
                {True: "yes", False: "no", None: "-"}[r["vle_extrapolated"]],
                f"{r['wall_time_s']:.2f}",
            ]
        )
    head = ["Scenario", "Outcome", "Reflux", "Recovery %", "MJ/kg IPA", "VLE extrap.", "s"]
    return table(head, rows)


def summary(s: dict) -> str:
    x, t = s["summary"], s["summary"]["wall_time_s"]
    lines = [
        f"- Success: {x['n_success']}/{x['n']} ({100 * x['success_rate']:.1f} %). "
        f"Outcome as predicted beforehand: {x['n_as_expected']}/{x['n']}.",
        "- Failures: "
        + ", ".join(f"`{k}` {v}" for k, v in x["outcomes"].items() if k != "success")
        + ".",
    ]
    for label, k in (("all", "all"), ("successful", "success")):
        d = t[k]
        lines.append(
            f"- Wall time, {label} ({d['n']}): min {d['min']:.2f} s, median {d['median']:.2f} s, "
            f"p95 {d['p95']:.2f} s, max {d['max']:.2f} s."
        )
    fails = [r for r in s["scenarios"] if r["status"] != "success"]
    lines += [f"- `{r['name']}`: {r['detail']}" for r in fails]
    return "\n".join(lines)


def diagnosis(s: dict) -> str:
    rows = []
    for r in s["scenarios"]:
        if "diagnosis" not in r:
            continue
        d = r["diagnosis"]
        cells = [
            f"{v['distillate_ipa_wt_pct']:.2f}"
            + ("" if v["column_verified"] else " (rejected by verifier)")
            for v in d["at_reflux_bounds"].values()
        ]
        rows.append(
            [r["name"], f"{d['target_distillate_ipa_wt_pct']:.2f}", *cells, d["conclusion"]]
        )
    head = ["Scenario", "Target wt% IPA", "At reflux 0.05", "At reflux 50", "Target is"]
    return table(head, rows)


def readme(base: dict, cold: dict, scen: dict, comp: dict) -> str:
    k, v = base["results"][M]["kpis"], base["results"][M]["verification"]
    x = scen["summary"]
    d = comp["design"]["kpis"]["total_heating_kW"]
    groups = [*v["unit_residuals"].values(), v["overall_residuals"], v["column_stage_residuals"]]
    worst = max(max(g.values()) for g in groups)
    starts = ", ".join(f"{s['n_success']}/{s['n']}" for s in cold["sets"].values())
    return "\n".join(
        [
            f"- Baseline (Marzal 1996 set, 1 atm): {k['product_kg_h']:.1f} kg/h at "
            f"{k['product_ipa_wt_pct']:.1f} wt% IPA, overall IPA recovery "
            f"{k['overall_ipa_recovery_pct']:.2f} %, {k['total_heating_kW']:.1f} kW heating "
            f"({k['heating_MJ_per_kg_ipa']:.2f} MJ per kg IPA).",
            f"- Worst normalized mass/component/energy residual over units, column stages and the "
            f"whole flowsheet: {worst:.1e} (limit 1e-6).",
            f"- Cold starts: {starts} for the two parameter sets. "
            f"Scenarios: {x['n_success']}/{x['n']} succeed; the others are kept as failures.",
            f"- Switching to the Barbieri 2024 set changes total heating by "
            f"{d['difference']:+.1f} kW ({100 * d['difference'] / d[M]:+.1f} %). At 1 atm both "
            "sets are outside their fitted pressure, so both runs are labelled extrapolated.",
        ]
    )


def blocks() -> dict[str, str]:
    base, cold, scen, comp = map(
        load, ("baseline", "cold-starts", "scenarios", "parameter-comparison")
    )
    res = base["results"]
    p = base["provenance"]
    cp = base["ipa_cp_check"][M]
    duties = [[k, *(f"{res[s]['duties_kW'][k]:.3f}" for s in (M, B))] for k in res[M]["duties_kW"]]
    margins = [
        [
            k,
            f"{r['kpis']['distillate_ipa_wt_pct']:.2f}",
            f"{100 * r['verification']['azeotrope']['wt_ipa']:.2f}",
            f"{r['verification']['azeotrope_margin_wt_pct']:.2f}",
        ]
        for k, r in res.items()
    ]
    return {
        "provenance": f"Generated at commit `{p['git_sha'][:12]}` (source tree clean: "
        f"{'yes' if p['source_tree_clean'] else 'NO'}), {p['timestamp_utc'][:10]}, "
        f"{p['platform']}, "
        f"Python {p['python']}, Pyomo {p['pyomo']}, IDAES {p['idaes']}, IPOPT "
        f"{res[M]['solver']['version']}. Frozen config `{p['config_hash'][:23]}...`.",
        "streams": streams(res[M]),
        "duties": table(["Duty, kW (negative = removed)", "Marzal 1996", "Barbieri 2024"], duties),
        "residuals": residuals(res[M]),
        "residuals-barbieri": residuals(res[B]),
        "azeotrope": table(
            ["Baseline", "Distillate wt% IPA", "Model azeotrope wt% IPA", "Margin"], margins
        ),
        "cp-check": f"Between {cp['T_range_K'][0]:.1f} and {cp['T_range_K'][1]:.1f} K the model's "
        f"mean IPA liquid heat capacity is {cp['model_mean_cp_J_mol_K']:.0f} J/mol/K; the measured "
        f"mean for 21-81 C is {cp['measured_mean_cp_J_mol_K']:.1f}. Using the measured value would "
        f"lower the dehydrator feed heating by {cp['excess_heating_kW']:.1f} kW "
        f"({cp['excess_pct_of_total_heating']:.1f} % of total heating).",
        "cold": cold_starts(cold),
        "design": comparison(comp["design"]),
        "rating": comparison(comp["rating"]),
        "applicability": applicability(comp),
        "scenario-summary": summary(scen),
        "scenarios": scenarios(scen),
        "diagnosis": diagnosis(scen),
        "readme": readme(base, cold, scen, comp),
    }


def render(text: str, values: dict[str, str]) -> str:
    def sub(m: re.Match[str]) -> str:
        return f"<!-- c2:{m[1]} -->\n{values[m[1]]}\n<!-- /c2:{m[1]} -->"

    return re.sub(r"<!-- c2:([\w-]+) -->\n.*?<!-- /c2:\1 -->", sub, text, flags=re.S)


def stale() -> list[str]:
    values = blocks()
    return [
        str(f.relative_to(ROOT))
        for f in FILES
        if render(f.read_text(encoding="utf-8"), values) != f.read_text(encoding="utf-8")
    ]


def main() -> int:
    if "--check" in sys.argv:
        bad = stale()
        print("stale: " + ", ".join(bad) if bad else "docs match evidence")
        return 1 if bad else 0
    values = blocks()
    for f in FILES:
        f.write_text(render(f.read_text(encoding="utf-8"), values), encoding="utf-8")
        print(f"updated {f.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
