"""Write docs/c3-gate-evidence.md from evidence/c3-*.json. `--check`: fail if it is stale."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = ROOT / "docs" / "c3-gate-evidence.md"
SETS = {"marzal1996_100kpa": "Marzal 1996", "barbieri2024": "Barbieri 2024"}
KPI = [
    ("distillate_ipa_wt_pct", "Distillate IPA, wt%", 2),
    ("bottoms_ipa_wt_pct_volatile_basis", "Bottoms IPA, wt% (residue-free)", 3),
    ("reflux_ratio", "Reflux ratio", 3),
    ("product_ipa_wt_pct", "Product IPA, wt%", 2),
    ("product_kg_h", "Product, kg/h", 1),
    ("overall_ipa_recovery_pct", "Overall IPA recovery, %", 2),
    ("total_heating_kW", "Total heating, kW", 1),
    ("membrane_area_m2", "Membrane area, m2", 2),
    ("capital_EUR_yr", "Annualized capital, EUR/yr", 0),
    ("operating_EUR_yr", "Operating cost, EUR/yr", 0),
    ("ipa_loss_EUR_yr", "Value of lost IPA, EUR/yr", 0),
    ("tac_with_loss_EUR_yr", "Cost incl. lost IPA, EUR/yr", 0),
    ("lcos_EUR_t", "Separation cost, EUR/t product (excl. lost IPA)", 1),
]


def load(name: str) -> dict:
    return json.loads((ROOT / "evidence" / f"c3-{name}.json").read_text(encoding="utf-8"))


def table(head: list[str], rows: list[list[str]]) -> str:
    line = ["| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows)]
    return "\n".join(line)


def k(x: float) -> str:
    return f"{x:,.0f}"


def render() -> str:
    opt, scan, lit, mc = (load(n) for n in ("optimization", "scans", "literature", "monte-carlo"))
    main = opt["objectives"]["tac_with_loss"]
    alt = opt["parameter_sets"]["barbieri2024"]
    b, o = main["baseline"]["kpis"], main["optimum"]["kpis"]
    p = opt["provenance"]
    key = "tac_with_loss_EUR_yr"
    save = b[key] - o[key]
    ab, ao = alt["baseline"]["kpis"], alt["optimum"]["kpis"]
    vs, vs_opt = mc["against_baseline"], mc["against_optimized"]["optimized_12_trays"]
    one = opt["one_at_a_time_saving_EUR_yr"]
    trays = {r["n_trays"]: r for r in scan["trays"]}
    best = min(trays.values(), key=lambda r: r["kpis"][key])
    misses = [n for n, c in lit["check"]["comparison"].items() if not c["within"]]
    cross = opt["marzal_optimum_run_with_barbieri"]

    starts = table(
        ["Start (distillate, bottoms, subcooling)", "Outcome", "IPOPT iterations", "EUR/yr"],
        [
            [
                f"{s['start'][0]:.2f}, {s['start'][1]:.4f}, {s['start'][2]:g} K",
                s["status"] if s["status"] == "success" else f"{s['status']}: {s['detail']}",
                str(s.get("solver", {}).get("ipopt_iterations", "-")),
                f"{s['objective']:,.2f}" if "objective" in s else "-",
            ]
            for s in main["starts"]
        ],
    )
    kpis = table(
        [
            "Quantity",
            "Baseline",
            "Optimized",
            "Change",
            "Baseline (Barbieri)",
            "Optimized (Barbieri)",
        ],
        [
            [
                label,
                f"{b[n]:,.{d}f}",
                f"{o[n]:,.{d}f}",
                f"{o[n] - b[n]:+,.{d}f}",
                f"{ab[n]:,.{d}f}",
                f"{ao[n]:,.{d}f}",
            ]
            for n, label, d in KPI
        ],
    )
    objectives = table(
        [
            "Objective",
            "Verified starts",
            "Heating, kW",
            "Cost, EUR/yr",
            "Cost incl. lost IPA",
            "Active",
        ],
        [
            [
                n,
                f"{x['n_verified_starts']}/{len(x['starts'])}",
                f"{x['optimum']['kpis']['total_heating_kW']:.1f}",
                k(x["optimum"]["kpis"]["tac_EUR_yr"]),
                k(x["optimum"]["kpis"][key]),
                "; ".join(x["active"]),
            ]
            for n, x in opt["objectives"].items()
        ],
    )
    tray_rows = table(
        ["Trays (feed tray)", "Distillate, wt%", "Reflux", "Heating, kW", "Cost incl. lost IPA"],
        [
            [
                f"{r['n_trays']} ({r['feed_tray']})",
                f"{r['kpis']['distillate_ipa_wt_pct']:.2f}",
                f"{r['kpis']['reflux_ratio']:.3f}",
                f"{r['kpis']['total_heating_kW']:.1f}",
                k(r["kpis"][key]),
            ]
            for r in scan["trays"]
        ],
    )
    pressure = table(
        ["Column pressure, kPa (Barbieri set)", "Heating, kW", "Cost incl. lost IPA"],
        [
            [f"{r['pressure_kPa']:g}", f"{r['kpis']['total_heating_kW']:.1f}", k(r["kpis"][key])]
            for r in scan["pressure"]
        ],
    )
    lit_rows = table(
        ["Quantity", "Published (Aspen Plus)", "This model", "Difference", "Tolerance", "Result"],
        [
            [
                n,
                f"{c['published']:,g}",
                f"{c['ours']:,.1f}",
                f"{100 * c['relative_difference']:+.1f} %",
                f"{100 * c['tolerance']:g} %",
                "within" if c["within"] else "**miss**",
            ]
            for n, c in lit["check"]["comparison"].items()
        ],
    )
    lcos = mc["designs"]["optimized"]["lcos_EUR_t"]
    levels = table(
        ["Published process", "EUR/t as published", "EUR/t, 2024", "Scope", "Source"],
        [
            [x["process"], f"{x['eur_t']:.0f}", f"{x['eur_t_2024']:.0f}", x["scope"], x["source"]]
            for x in lit["levels"]
        ],
    )
    dist = table(
        ["Design", "Nominal", "Mean", "Median", "5 %", "95 %", "EUR/t median (5-95 %)"],
        [
            [
                n,
                *(k(d[key][c]) for c in ("nominal", "mean", "p50", "p5", "p95")),
                f"{d['lcos_EUR_t']['p50']:.0f} ({d['lcos_EUR_t']['p5']:.0f}-"
                f"{d['lcos_EUR_t']['p95']:.0f})",
            ]
            for n, d in mc["designs"].items()
        ],
    )
    ranks = sorted(mc["designs"]["optimized"]["rank_correlation"].items(), key=lambda t: -abs(t[1]))
    margins = table(
        ["Constraint", "Margin (mass fraction)"],
        [[n, f"{v:.4f}"] for n, v in main["margins"].items()],
    )
    s1, s12 = vs["optimized"], vs_opt
    return f"""# C3 gate evidence: optimization and screening-level TEA

**Status: accepted by the owner on 2026-12-24, after the Linux and Docker run passed. Accepting it does not close the open items below.** Written by `scripts/c3_report.py` from
`evidence/c3-*.json`; a unit test fails if they differ. Rebuild with `make evidence-c3` (needs IPOPT).

Generated at commit `{p["git_sha"][:12]}` (source tree clean: {"yes" if p["source_tree_clean"] else "**no**"}).
Criteria `configs/c3/frozen.json` `{p["config_hash"][:23]}...` and cost basis `configs/cost_basis.json`
`{p["cost_basis_hash"][:23]}...` were committed (`261cbc8`) before any optimization or cost result existed.

This is a **screening-level** estimate. The dehydration unit is a **reduced-order model** (ADR 0005).

## Result

Same feed (1000 kg/h, 40 wt% IPA), same 20 trays, same cost basis:

{kpis}

- Optimization saves **{k(save)} EUR/yr ({100 * save / b[key]:.1f} %)**. Of this, {k(b["ipa_loss_EUR_yr"] - o["ipa_loss_EUR_yr"])} EUR/yr is less lost IPA
  and {k(b["tac_EUR_yr"] - o["tac_EUR_yr"])} EUR/yr is lower capital and operating cost.
- Changing one variable at a time on the baseline saves: distillate composition {k(one["distillate_ipa_wt"])}, bottoms composition
  {k(one["bottoms_ipa_wt"])}, feed subcooling {k(one["feed_subcooling_K"])} EUR/yr.
- Active at the optimum: {"; ".join(main["active"])}.
- The bottoms composition and the subcooling end on bounds that we set, so the optimum depends on those bounds.
- With the Barbieri set the saving is {k(ab[key] - ao[key])} EUR/yr ({100 * (1 - ao[key] / ab[key]):.1f} %) with the same active constraints. Running the
  Marzal optimum with the Barbieri set: `{cross["status"]}`, {k(cross["kpis"][key])} EUR/yr. The choice of set moves the cost by
  {k(ao[key] - o[key])} EUR/yr, about as much as the optimization itself.

{margins}

## Starting points

IPOPT `optimal` is only a proposal. A start counts when its decisions pass a cold-start `simulate`, the independent
verifier (including area and cost) and the constraint check, and the two objective values agree within 1e-6.

{starts}

{main["n_verified_starts"]} of {len(main["starts"])} starts are verified (at least 5 required). Range of the verified optima:
{main["objective_range"][0]:,.4f} to {main["objective_range"][1]:,.4f} EUR/yr, so there is no sign of a second local optimum. The failed start is kept.
A scan of 54 points in `tests/validation/test_c3_optimize_solver.py` finds nothing cheaper.

## Other objectives

{objectives}

Without a value on lost IPA the recovery limit becomes active, as ADR 0005 expected.

## Tray count and pressure (re-optimized at every point)

{tray_rows}

**The assumed 20 trays are not the cheapest.** {best["n_trays"]} trays cost {k(o[key] - best["kpis"][key])} EUR/yr less at nominal prices, more than the
{k(save)} EUR/yr that the optimization saves. The steps between 8 and 12 trays are uneven because the feed tray is rounded to 3/4 of the
height. The column cost exponent behind this is nearly unknown (0.06 to 0.93). Over that range the 12-tray optimum
is cheaper than the 20-tray optimum in {100 * s12["probability_cheaper_same_draw"]:.0f} % of the Monte Carlo draws.

{pressure}

The Marzal set was fitted at 100 kPa only, so pressure is scanned with the Barbieri set.

## Uncertainty (Monte Carlo, n = {mc["n"]}, seed {mc["seed"]}, cost parameters only, fixed designs)

Cost including lost IPA, EUR/yr:

{dist}

- The two distributions share **{100 * s1["overlap"]:.0f} %** of their area: the uncertainty of the absolute cost is far larger than the saving.
- On the same draw the optimized design is cheaper in {100 * s1["probability_cheaper_same_draw"]:.1f} % of cases; saving {k(s1["saving_EUR_yr"]["p50"])} EUR/yr (5-95 %:
  {k(s1["saving_EUR_yr"]["p5"])} to {k(s1["saving_EUR_yr"]["p95"])}). So the direction is firm within this model, the absolute cost is not.
- The nominal value sits at the {100 * mc["designs"]["optimized"][key]["probability_at_or_below_nominal"]:.0f}th percentile because several ranges reach further up than down.
- Strongest drivers (rank correlation): {", ".join(f"{n} {v:+.2f}" for n, v in ranks[:5])}.
- Not included: uncertainty of the thermodynamics and of the flowsheet itself.

## Against published numbers

Our model at the operating point of Khan et al. 2025 (Aspen Plus, other NRTL parameters; 50 wt% feed, 8 trays):

{lit_rows}

{"All eight are within the tolerance frozen beforehand." if not misses else "Outside the tolerance: " + ", ".join(misses) + "."} The steam, electricity and cooling-water figures are the independent part.
Membrane data, prices and equipment costs come from the same paper, so area and cost agree partly by construction.

{levels}

Our optimum: {o["lcos_EUR_t"]:.0f} EUR/t nominal, {lcos["p50"]:.0f} (5-95 %: {lcos["p5"]:.0f}-{lcos["p95"]:.0f}) with uncertainty. It is above the 162 EUR/t of the same process
in Khan et al. because our feed holds 40 instead of 50 wt% IPA: fixed cost such as labor is spread over about 3,200 instead of
about 4,000 t/yr. The lower published figures leave out labor or use 2004-2007 prices, so they are not comparable directly.

## Tests

`tests/unit/test_c3_tea.py`: a hand calculation, published capital of two cases not used for calibration, zero flow, zero price,
price doubling, dimension scaling. `test_c3_flux_and_uncertainty.py`: flux rows, reproducible Monte Carlo, stored results verified
again, tampering rejected. `test_c3_optimize_solver.py`: scan against optimum, direction of price effects.

## Open

- Flux law: two parameters on five rows, 130 C and 20 mbar only; product purity above 99.5 wt% is refused.
- Column cost and its dependence on tray count rest on four published packages.
- Tray count is scanned, not optimized; the feed tray is not optimized.
- DWSIM cross-check moved to post-v1 (allowed by the Overview risk table; no .NET or DWSIM here).
- Heat of mixing, residue identity: as in C2.
- Committed numbers come from macOS. Linux and the container reproduced them (GitHub Actions run 51530463645), except solver counts that are reported only (ADR 0006).
"""


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        ok = PAGE.exists() and PAGE.read_text(encoding="utf-8") == text
        print("c3 page", "up to date" if ok else "STALE: run `make evidence-c3`")
        return 0 if ok else 1
    PAGE.write_text(text, encoding="utf-8")
    print("wrote", PAGE.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
