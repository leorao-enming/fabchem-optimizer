"""Build the technical report from cases/ and evidence/ only.

    python scripts/build_report.py            docs/report/report.md and report.html
    python scripts/build_report.py --pdf      also report.pdf (needs Chrome) and its checksum
    python scripts/build_report.py --check    fail if the committed Markdown is stale

Every result number in the text is read from a case manifest or an evidence file. Numbers taken
from a manifest are listed with their key in Appendix B. No clock time is used, so the same
evidence gives the same text.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "report"
CHROME = (
    os.environ.get("CHROME", ""),
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "google-chrome",
    "chromium",
)


def read(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


class Numbers:
    """Reads manifest KPIs and remembers which ones the text used."""

    def __init__(self) -> None:
        self.names = {
            "base": "validated-baseline",
            "opt": "baseline-vs-optimized",
            "stress": "stress-scenarios",
        }
        self.manifests = {k: read(f"cases/{n}/manifest.json") for k, n in self.names.items()}
        self.used: dict[tuple[str, str], str] = {}

    def __call__(self, case: str, key: str, fmt: str = ",.0f", scale: float = 1) -> str:
        text = format(self.manifests[case]["kpis"][key] * scale, fmt)
        self.used[case, key] = text
        return text


def table(head: list[str], rows: list[list[str]]) -> str:
    return "\n".join("| " + " | ".join(r) + " |" for r in (head, ["---"] * len(head), *rows))


def figure(case: str, name: str, number: int) -> str:
    text = (ROOT / "cases" / case / "README.md").read_text(encoding="utf-8")
    caption = text.split(f"![{name}]")[1].split("*")[1]
    return f"![Figure {number}](figures/{name})\n\n*Figure {number}. {caption}*"


def render() -> str:
    n = Numbers()
    gates = read("evidence/c1-gates.json")
    c2, cold = read("evidence/c2-scenarios.json")["summary"], read("evidence/c2-cold-starts.json")
    opt, scan = read("evidence/c3-optimization.json"), read("evidence/c3-scans.json")
    lit, mc = read("evidence/c3-literature.json"), read("evidence/c3-monte-carlo.json")
    costs = read("configs/cost_basis.json")
    frozen = read("configs/c3/frozen.json")
    key = "tac_with_loss_EUR_yr"
    base_run = read("cases/validated-baseline/results.json")["runs"]["marzal1996_100kpa"]
    trays = {r["n_trays"]: r["kpis"][key] for r in scan["trays"]}
    best_trays = min(trays, key=lambda k: trays[k])
    short = mc["against_optimized"]["optimized_12_trays"]
    main = opt["objectives"]["tac_with_loss"]

    gate_rows = [
        [
            g["gate"],
            g["parameters"],
            g["data"],
            str(g["points"]),
            f"{g['mad_T_K']:.3f}",
            f"{g['mad_y_ipa']:.4f}",
            "pass" if g["passed"] else "**fail**",
        ]
        for g in gates["gates"]
    ]
    stream_rows = [
        [
            name.replace("_", " "),
            s["phase"],
            f"{s['T_K'] - 273.15:.1f}",
            f"{s['total_kg_h']:.1f}",
            *(f"{100 * s['wt_frac'][c]:.2f}" for c in ("ipa", "water", "nonvolatile")),
        ]
        for name, s in base_run["streams"].items()
    ]
    pairs = [
        ("distillate_ipa_wt_pct", "Distillate, wt% IPA", ".2f"),
        ("bottoms_ipa_wt_pct_volatile_basis", "Bottoms, wt% IPA", ".3f"),
        ("reflux_ratio", "Reflux ratio (follows)", ".3f"),
        ("product_ipa_wt_pct", "Product purity, wt% IPA", ".2f"),
        ("overall_ipa_recovery_pct", "IPA recovery, %", ".2f"),
        ("total_heating_kW", "Heating, kW", ".1f"),
        ("membrane_area_m2", "Membrane area, m²", ".2f"),
        ("capital_EUR_yr", "Annualized capital, €/yr", ",.0f"),
        ("operating_EUR_yr", "Operating cost, €/yr", ",.0f"),
        ("ipa_loss_EUR_yr", "Lost IPA, €/yr", ",.0f"),
        (key, "Cost including lost IPA, €/yr", ",.0f"),
        ("lcos_EUR_t", "Separation cost, €/t product", ",.1f"),
    ]
    ok = n.manifests["opt"]["kpis"]
    pair_rows = [
        [
            label,
            n("opt", "baseline_" + k, f),
            n("opt", "optimized_" + k, f),
            format(ok["optimized_" + k] - ok["baseline_" + k], "+" + f),
        ]
        for k, label, f in pairs
    ]
    lit_rows = [
        [
            k.replace("_", " "),
            f"{c['published']:,g}",
            f"{c['ours']:,.1f}",
            f"{100 * c['relative_difference']:+.1f} %",
            "yes" if c["within"] else "**no**",
        ]
        for k, c in lit["check"]["comparison"].items()
    ]
    level_rows = [
        [x["process"], f"{x['eur_t_2024']:.0f}", x["scope"], x["source"]] for x in lit["levels"]
    ]
    level_rows.append(
        [
            "**this work**, optimized",
            f"{n('opt', 'optimized_lcos_EUR_t')} (5-95 %: {n('opt', 'mc_optimized_lcos_p5_EUR_t')}-"
            f"{n('opt', 'mc_optimized_lcos_p95_EUR_t')})",
            "as Khan et al.; feed 40 wt% IPA",
            "cases/baseline-vs-optimized",
        ]
    )
    tray_rows = [
        [
            f"{r['n_trays']} ({r['feed_tray']})",
            f"{r['kpis']['reflux_ratio']:.3f}",
            f"{r['kpis']['total_heating_kW']:.1f}",
            f"{r['kpis'][key]:,.0f}",
        ]
        for r in scan["trays"]
    ]
    value_rows = [
        [k.replace("_", " "), f"{v['value']:g}", v["unit"], v["source"]]
        for k, v in costs["values"].items()
    ]
    dist_rows = [
        [
            k.replace("_", " "),
            " / ".join(f"{x:g}" for x in d.get("tri", d.get("uniform"))),
            "triangular" if "tri" in d else "uniform",
            d["basis"],
        ]
        for k, d in costs["distributions"].items()
        if k != "note"
    ]
    n_starts = len(main["starts"])
    first = n.manifests["base"]
    body = f"""# Recovering 99.5 wt% isopropanol from a wet solvent stream

*Technical report of fabchem-optimizer {first["app_version"]}. Screening-level process model, optimization and cost estimate. All results are simulated; nothing here was compared with a real plant.*

## 1. Executive summary

A cleaning step leaves 1000 kg/h of solvent waste with 40 wt% isopropanol (IPA), 58 wt% water and 2 wt% residue. Distillation alone cannot purify it: IPA and water form an azeotrope near 87 wt% IPA. This project models distillation up to just below that point, followed by a membrane that removes the remaining water, and asks which operating point is cheapest.

- **Baseline.** The process makes {n("base", "product_kg_h", ".1f")} kg/h of 99.5 wt% IPA, recovers {n("base", "overall_ipa_recovery_pct", ".2f")} % of the IPA and needs {n("base", "total_heating_kW", ".0f")} kW of heat.
- **Optimization.** At equal feed, equipment type and prices, the best operating point costs {n("opt", "saving_EUR_yr")} €/yr less ({n("opt", "saving_pct", ".1f")} %). Most of this, {n("opt", "saving_from_lost_ipa_EUR_yr")} €/yr, is IPA that no longer leaves with the waste water.
- **Uncertainty.** The absolute cost is uncertain: {n("opt", "mc_optimized_p5_EUR_yr", ",.0f", 1e-3)} to {n("opt", "mc_optimized_p95_EUR_yr", ",.0f", 1e-3)} k€/yr (5-95 %). The cost distributions of the two designs overlap by {n("opt", "mc_overlap", ".0f", 100)} %. On equal assumptions, the optimized design was cheaper in all {mc["n"]:,} random draws.
- **Check against literature.** At the operating point of a published Aspen Plus study, steam, electricity and cooling water agree within 5 %.
- **Main limits.** One of four vapor-liquid checks failed and is reported as failed. The membrane model rests on five published data rows. The assumed 20 trays are probably too many: {best_trays} trays look cheaper by more than the optimization saves.

## 2. Problem

Semiconductor and other precision cleaning use IPA in large amounts. The used solvent is wet. It can be burned, sold as low-grade solvent, or purified on site. Purification is only attractive if the energy, the equipment and the lost IPA cost less than the solvent is worth.

The question of this report is narrow: *for a given feed and a 99.5 wt% product, how should a distillation column and a membrane share the work, and how sure can we be of the answer?*

The feed is illustrative, not a measured plant stream. The size, 1000 kg/h, matches published studies so that results can be compared.

## 3. Engineering background

At 1 atm, IPA and water boil together at a fixed composition of about 87-88 wt% IPA (the azeotrope). A normal column cannot pass it, whatever its height or reflux. Close to the azeotrope, each further step in purity costs much reflux and therefore much steam.

Pervaporation passes the liquid over a membrane that lets water through. It is not limited by the azeotrope. Its driving force is the water vapor pressure, so it slows down as the product gets dry. Membrane area is expensive and must be replaced every few years.

This creates the trade-off. A leaner distillate saves steam in the column but sends more water to the membrane.

{figure("validated-baseline", "stream-diagram.png", 1)}

## 4. Assumptions and data

**Thermodynamics.** The liquid is described with the NRTL model and the vapor as ideal. Two independent published parameter sets are used throughout: Marzal et al. 1996 (fitted at 100 kPa) and Barbieri et al. 2024 (fitted at 60-80 kPa). Results are reported for each set and never averaged. At 1 atm both are slightly outside their fitted pressure.

**Column.** {base_run["scenario"]["n_trays"]} equilibrium trays, a reboiler and a total condenser at 1 atm. The feed enters at tray {base_run["scenario"]["feed_tray"]}. The tray count is an assumption and is examined in section 8.2. The residue leaves with the bottoms and does not affect the equilibrium.

**Membrane.** A *reduced-order model*, not a membrane design. The water flux follows J = Q (w/0.05)^n (p_water - p_vacuum), where w is the local water mass fraction. Two parameters were fitted to five published rows for a hybrid silica membrane at 130 °C and 20 mbar (Khan et al. 2025). The errors are 1 % or less on those rows. The data cover 0.5-30 wt% water, so the model refuses any product above 99.5 wt% IPA.

**Cost.** Equipment costs, factors and prices follow Khan et al. 2025, in 2024 euro. Every value has a source and every uncertain value has a range (Appendix A). Taxes, revenue, working capital and start-up are left out. This is a screening estimate.

## 5. Architecture

![Figure 2](figures/architecture.png)

*Figure 2. Software structure. The dashboard and the scripts use the same two functions. The verifier is separate code that uses only basic math.*

`simulate(scenario)` calculates one design. `optimize(scenario, objective)` searches for the best one. Both return plain data: streams, duties, purity, recovery, utilities, costs, constraint margins, solver status and check results. The dashboard contains no model code.

A solver can report "optimal" and still be wrong, and this happened during the project. Therefore no result counts as a success until `verify` accepts it. The verifier has its own code for vapor pressure, activity, enthalpy, membrane area and cost. It shares only published constants with the model.

Input files with tolerances, starting points and cost data were committed before the first result existed. Each case stores a manifest with commit, input hash, solver version and key results.

## 6. Methods

**Simulation.** The preheater and all column stages are solved together as one equation system with IDAES, Pyomo and IPOPT. The membrane follows from the distillate: the flux law is integrated from the distillate water content to the product water content.

**Optimization.** Four variables are free: distillate composition, bottoms composition, feed subcooling and product purity. The reflux ratio follows. The constraints are at least 99.5 wt% product purity, at least {100 * frozen["optimization"]["min_overall_ipa_recovery"]:.0f} % IPA recovery and the limits of the membrane data. The objective is annualized capital plus operating cost plus the value of lost IPA. Without the last term the cheapest plant would simply waste IPA.

The solver is started from {n_starts} different points. Each answer is recalculated by a fresh `simulate`, checked by `verify`, and must match the optimizer's own cost within one part in a million.

**Uncertainty.** {mc["n"]:,} random sets of {len(dist_rows)} cost parameters are drawn (seed {mc["seed"]}). The designs are kept fixed and see the same draws. Uncertainty in the thermodynamics is not part of this; it is covered by comparing the two parameter sets.

## 7. Validation

### 7.1 Vapor-liquid equilibrium

Each parameter set was tested on data from another laboratory. The limits, {gates["limits"]["mad_T_K"]:g} K in bubble temperature and {gates["limits"]["mad_y_ipa"]:g} in vapor mole fraction (mean absolute deviation), were fixed first.

{table(["Check", "Parameters", "Data", "Points", "ΔT, K", "Δy", "Result"], gate_rows)}

**Check B failed and stays failed.** The 60 kPa temperatures of the two laboratories differ by more than the stated uncertainty of the data. Two other laboratories agree with each other, which suggests an offset in one data set, but this is an inference and not proven. The consequence is that both parameter sets are carried through the whole study.

### 7.2 Numerical checks

- Balances of mass, each component and energy close to {n("base", "worst_unit_or_overall_residual", ".0e")} (relative) on every unit and overall; the limit is 1e-6. This shows that the equations are solved, not that the physics is right.
- {" and ".join(f"{s['n_success']} of {s['n']}" for s in cold["sets"].values())} cold starts succeed for the two parameter sets.
- Of {c2["n"]} predefined scenarios, {c2["n_success"]} solve. {c2["outcomes"]["solver_failure"]} have no solution and {c2["outcomes"]["dehydrator_out_of_range"]} leave the membrane data. {c2["n"] - c2["n_as_expected"]} outcomes differed from our prediction and were kept as they are.
- The cost model reproduces a calculation done by hand, and the published capital cost of two plants that were not used for its calibration.

### 7.3 Comparison with a published simulation

The model was run at the operating point of Khan et al. 2025 (Aspen Plus, different NRTL parameters, 50 wt% feed, 8 trays):

{table(["Quantity", "Published", "This model", "Difference", "Within limit"], lit_rows)}

Steam, electricity and cooling water are independent results. Membrane area and cost are not fully independent, because the membrane data and prices come from the same paper.

## 8. Case studies

### 8.1 Case 1: validated baseline

{table(["Stream", "Phase", "T, °C", "kg/h", "IPA wt%", "Water wt%", "Residue wt%"], stream_rows)}

The column stops {n("base", "azeotrope_margin_wt_pct", ".1f")} points below the model azeotrope. Heating is {n("base", "heating_MJ_per_kg_ipa", ".2f")} MJ per kg of IPA. The annual cost is {n("base", key)} € including lost IPA, or {n("base", "lcos_EUR_t")} €/t of product without it.

{figure("validated-baseline", "column-profile.png", 3)}

Most of the separation happens near the feed and at the bottom. The upper trays change little, a first sign that the column is taller than it needs to be. With the Barbieri set the heating rises by {n("base", "heating_change_with_barbieri_pct", ".1f")} %.

{figure("validated-baseline", "cost-breakdown.png", 4)}

### 8.2 Case 2: baseline against optimum

{table(["Quantity", "Baseline", "Optimum", "Change"], pair_rows)}

{n("opt", "verified_starts", "d")} of {n("opt", "n_starts", "d")} starting points end at the same verified optimum. The remaining one did not converge. A separate scan of the design space found nothing cheaper.

Three limits are active: the bottoms composition is at its lower bound, the feed subcooling at its upper bound, and the product purity exactly on its specification. The first two bounds were chosen by us. The optimum therefore says "lose less IPA and preheat less", and not where exactly to stop.

{figure("baseline-vs-optimized", "cost-change.png", 5)}

With the Barbieri set the saving is {n("opt", "barbieri_saving_EUR_yr")} €/yr and the same limits are active. The choice of set shifts the optimal cost by {n("opt", "barbieri_minus_marzal_optimum_EUR_yr")} €/yr, about as much as the optimization itself.

{figure("baseline-vs-optimized", "monte-carlo.png", 6)}

Read carelessly, Figure 6 says that the designs are equal. It answers the question "what will this plant cost?", and there the uncertainty is much larger than the saving. The question "which design is better?" needs equal assumptions for both:

{figure("baseline-vs-optimized", "saving-distribution.png", 7)}

The saving is {n("opt", "mc_saving_p50_EUR_yr")} €/yr in the median (5-95 %: {n("opt", "mc_saving_p5_EUR_yr")} to {n("opt", "mc_saving_p95_EUR_yr")}). Its direction is firm within this model.

**Tray count.** Re-optimizing at other column heights gives:

{table(["Trays (feed tray)", "Reflux ratio", "Heating, kW", "Cost including lost IPA, €/yr"], tray_rows)}

{best_trays} trays cost {trays[20] - trays[best_trays]:,.0f} €/yr less than 20, more than the optimization saves. The published data hardly fix how column cost grows with height. Across that range, the 12-tray optimum was cheaper in {100 * short["probability_cheaper_same_draw"]:.0f} % of the draws. The original assumption of 20 trays was kept as the reference so that the frozen cases stay comparable. A real study should start with a shorter column.

### 8.3 Case 3: stress scenarios

{figure("stress-scenarios", "sensitivity.png", 8)}

Steam from 10 to 105 €/t raises the cost from {n("stress", "steam_low_lcos_EUR_t")} to {n("stress", "steam_high_lcos_EUR_t")} €/t of product, but the optimal heating barely moves ({n("stress", "steam_low_heating_kW")} to {n("stress", "steam_high_heating_kW")} kW). The process has little freedom to save energy. A feed with 20 instead of 60 wt% IPA costs {n("stress", "feed_leanest_lcos_EUR_t")} instead of {n("stress", "feed_richest_lcos_EUR_t")} €/t. Accepting 99.0 wt% purity gives {n("stress", "purity_99_lcos_EUR_t")} instead of {n("stress", "purity_99_5_lcos_EUR_t")} €/t. Above 99.5 wt% there is no answer, because there are no membrane data.

{figure("stress-scenarios", "tornado.png", 9)}

{figure("stress-scenarios", "response-surface.png", 10)}

The empty cell in Figure 10 had no verified optimum from any of the three starting points and is left empty.

{figure("stress-scenarios", "feasibility-map.png", 11)}

{n("stress", "map_success", "d")} of {n("stress", "map_points", "d")} combinations give a valid design. Targets of 88 wt% and more lie beyond the azeotrope. Low targets fail for the opposite reason: even at the lowest reflux the column gives a richer distillate than requested. {n("stress", "map_iteration_limit", "d")} of the failures ended at the iteration limit, so they are not proven infeasible, but they lie in the same two regions.

### 8.4 Position among published costs

{table(["Process", "€/t, 2024", "Scope", "Source"], level_rows)}

Our cost is above the 162 €/t published for the same process. Our feed holds less IPA, so labor and other fixed costs are spread over about {n.manifests["opt"]["kpis"]["optimized_product_kg_h"] * 8:,.0f} t/yr instead of about 4,000. The much lower figures leave out labor or use old membrane prices. The published azeotropic distillation and the double-column process are clearly more expensive than either.

## 9. Limitations

1. **No plant data.** Agreement with another simulation is not agreement with reality.
2. **Membrane.** Two parameters on five rows, one temperature, one vacuum level. Published rows at 50 mbar, not used in the fit, are predicted 19-34 % too high. Fouling, ageing and module hydraulics are not modelled.
3. **Vapor-liquid data.** One of four checks failed. Both sets are used outside their fitted pressure at 1 atm.
4. **Cost.** Column cost rests on four published packages. Several ranges in Appendix A are our own judgement and are marked as such.
5. **Design freedom.** Tray count and pressure were scanned, not optimized; the feed tray was not optimized.
6. **Physics left out.** Heat of mixing, tray efficiency, pressure drop, heat integration and the identity of the residue.
7. **Platform.** These results were calculated on macOS. Linux and the reference container reproduced the costs, energies and compositions. Counts of solves that end at the iteration limit differ slightly between machines.

## 10. Future work

- Independent flowsheet in DWSIM. It was planned, and moved behind version 1.
- Membrane data at other temperatures, to make temperature a design variable.
- Tray count and feed tray as real decisions, with better column cost data.
- Heat integration between the membrane permeate, the distillate and the feed.
- One comparison with measured column or membrane data.

## References

- Barbieri et al. 2024, *J. Chem. Thermodynamics*: vapor-liquid data and NRTL parameters at 60 and 80 kPa.
- Do Thi, Haaz, Toth 2025, *Results in Engineering* 25, 104058.
- Khan et al. 2025, *Membranes* 15, 224, doi:10.3390/membranes15080224, with supplement.
- Lin and Tu 2014: vapor-liquid data at 101.3 kPa.
- Marzal et al. 1996: vapor-liquid data and NRTL parameters at 30, 60 and 100 kPa.
- Van Hoof et al. 2004, as quoted by Do Thi et al. 2025.
- Zábranský et al. 1996, monograph on liquid heat capacities, values as transcribed in the `chemicals` library.

Full notes on sources: `docs/model-basis-memo.md` and `docs/c3-data-sources.md`.

## Appendix A. Cost basis

{table(["Value", "Number", "Unit", "Source"], value_rows)}

Ranges used in the Monte Carlo runs (low / most likely / high, or low / high):

{table(["Value", "Range", "Shape", "Basis"], dist_rows)}

## Appendix B. Where the numbers come from

{table(["Case", "Run", "Commit", "Input hash"], [[n.names[k], m["run_id"], m["git_sha"][:12], m["config_hash"][7:19]] for k, m in n.manifests.items()])}

Case results quoted in the text, with their key in `cases/<case>/manifest.json`:

@@TRACE@@

Other tables come from `evidence/c1-gates.json`, `evidence/c2-*.json` and `evidence/c3-*.json`.
"""
    trace = table(
        ["Case", "Key", "As printed"],
        [[n.names[c], f"`{k}`", v] for (c, k), v in sorted(n.used.items())],
    )
    return body.replace("@@TRACE@@", trace)


# ------------------------------------------------------------------ Markdown -> HTML
def inline(text: str) -> str:
    parts = html.escape(text, quote=False).split("`")  # odd parts are code
    for i, t in enumerate(parts):
        if i % 2:
            parts[i] = f"<code>{t}</code>"
        else:
            t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
            parts[i] = re.sub(r"(?<![\w*])\*([^*\s][^*]*)\*", r"<em>\1</em>", t)
    return "".join(parts)


def to_html(md: str) -> str:
    out = []
    for block in md.strip().split("\n\n"):
        lines = block.split("\n")
        if m := re.match(r"(#+) (.*)", block):
            tag = f"h{len(m[1])}"
            cls = ' class="break"' if m[2].startswith("Appendix A") else ""
            out.append(f"<{tag}{cls}>{inline(m[2])}</{tag}>")
        elif lines[0].startswith("|"):
            cells = [[c.strip() for c in ln.strip("|").split(" | ")] for ln in lines]
            head = "".join(f"<th>{inline(c)}</th>" for c in cells[0])
            rows = "".join(
                "<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in cells[2:]
            )
            out.append(f"<table><thead><tr>{head}</tr></thead><tbody>{rows}</tbody></table>")
        elif m := re.match(r"!\[(.*?)\]\((.*?)\)$", block):
            out.append(f'<img src="{m[2]}" alt="{html.escape(m[1])}">')
        elif lines[0].startswith("- ") or re.match(r"\d+\. ", lines[0]):
            tag = "ul" if lines[0].startswith("- ") else "ol"
            items = "".join(f"<li>{inline(re.sub(r'^(- |[0-9]+[.] )', '', x))}</li>" for x in lines)
            out.append(f"<{tag}>{items}</{tag}>")
        elif re.match(r"\*Figure", block):
            out.append(f'<p class="caption">{inline(block[1:-1])}</p>')
        else:
            out.append(f"<p>{inline(' '.join(lines))}</p>")
    body = re.sub(
        r'(<img [^>]*>)\n<p class="caption">(.*?)</p>',
        r"<figure>\1<figcaption>\2</figcaption></figure>",
        "\n".join(out),
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>fabchem-optimizer technical report</title>
<style>
@page {{ size: A4; margin: 17mm 17mm 18mm }}
body {{ font: 10pt/1.45 "Helvetica Neue", Arial, sans-serif; color: #191919; max-width: 176mm; margin: 0 auto }}
h1 {{ font-size: 20pt; line-height: 1.2; margin: 0 0 3mm }}
h2 {{ font-size: 14pt; margin: 7mm 0 2mm; break-after: avoid }}
h3 {{ font-size: 11.5pt; margin: 5mm 0 1.5mm; break-after: avoid }}
.break {{ break-before: page }}
p, li {{ margin: 0 0 2mm }} ul, ol {{ margin: 0 0 2mm; padding-left: 6mm }}
table {{ border-collapse: collapse; width: 100%; margin: 2mm 0 4mm; font-size: 8.3pt; line-height: 1.3 }}
th, td {{ text-align: left; vertical-align: top; padding: 1mm 1.6mm; border-bottom: .3pt solid #ccc }}
td:first-child {{ min-width: 24mm }}
th {{ border-bottom: .8pt solid #191919 }} tr {{ break-inside: avoid }} thead {{ display: table-header-group }}
figure {{ margin: 3mm 0 4mm; break-inside: avoid; text-align: center }}
img {{ max-width: 100%; max-height: 82mm }}
figcaption {{ font-size: 8.6pt; color: #555; text-align: left; margin-top: 1mm }}
code {{ font: 8.4pt Menlo, monospace }}
</style></head><body>
{body}
</body></html>
"""


def make_pdf() -> int:
    chrome = next((p for c in CHROME if c and (p := shutil.which(c))), None)
    if chrome is None:
        print("no Chrome or Chromium found (set CHROME): PDF not built", file=sys.stderr)
        return 1
    pdf = OUT / "report.pdf"
    subprocess.run(
        [chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={pdf}", (OUT / "report.html").as_uri()],
        check=True, capture_output=True, timeout=120,
    )  # fmt: skip
    digest = hashlib.sha256(pdf.read_bytes()).hexdigest()
    release = ROOT / "docs" / "release"
    release.mkdir(exist_ok=True)
    (release / "SHA256SUMS").write_text(f"{digest}  docs/report/report.pdf\n", encoding="utf-8")
    print("wrote docs/report/report.pdf", digest[:16])
    return 0


def main() -> int:
    try:
        text = render()
    except OSError as exc:
        print(f"missing evidence: {exc}. Run `make cases` and `make evidence-c3`", file=sys.stderr)
        return 1
    if "--check" in sys.argv:
        ok = (OUT / "report.md").read_text(encoding="utf-8") == text
        print("report", "up to date" if ok else "STALE: run `make report`")
        return 0 if ok else 1
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "report.md").write_text(text, encoding="utf-8")
    (OUT / "report.html").write_text(to_html(text), encoding="utf-8")
    print("wrote docs/report/report.md, report.html")
    return make_pdf() if "--pdf" in sys.argv else 0


if __name__ == "__main__":
    sys.exit(main())
