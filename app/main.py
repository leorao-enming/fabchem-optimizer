"""Streamlit dashboard. Four pages: Simulate, Optimize, Cases, Validation and limits.

It only calls simulate() and optimize() and reads committed results. No Pyomo, no NRTL
parameters and no cost formulas here.

Styling: one small static stylesheet (no user data, no scripts, no external fonts). Colours
derive from the active Streamlit text colour, so the first paint and every later rerun look the
same. Tables and cost bars are HTML that reflows into cards on a phone.
"""

from __future__ import annotations

import html
import json
import logging
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from fabchem import __version__
from fabchem.flowsheet import simulate
from fabchem.optimize import OBJECTIVE_KPI, optimize
from fabchem.scenario import Scenario

ROOT = Path(__file__).resolve().parents[1]
CASES = {
    "validated-baseline": "1. Baseline (numerically verified)",
    "baseline-vs-optimized": "2. Baseline vs optimized",
    "stress-scenarios": "3. Stress scenarios",
}
SETS = {"Marzal 1996 (100 kPa)": "marzal1996_100kpa", "Barbieri 2024 (60-80 kPa)": "barbieri2024"}
OBJECTIVES = {
    "Annual cost including lost IPA": "tac_with_loss",
    "Annual cost": "tac",
    "Heating": "energy",
}
STATUS = {
    "input_out_of_bounds": "Invalid input. Nothing was calculated. Correct the value named below.",
    "solver_failure": "The solver found no solution.",
    "solver_missing": "The solver could not be run, so nothing was calculated. This says nothing "
    "about the design; check that IPOPT is installed.",
    "dehydrator_out_of_range": "Outside the membrane data. The membrane flux model is not "
    "extrapolated, so this design has no result.",
    "verification_failure": "The solver returned an answer, but the independent check rejected it.",
}
# Unrounded KPIs: (key, label, format). The headline cards round the same values.
HEAD = [
    ("total_heating_kW", "Heating", "{:,.0f} kW"),
    ("overall_ipa_recovery_pct", "IPA recovery", "{:.2f} %"),
    ("lcos_EUR_t", "Separation cost per tonne of product", "{:,.0f} €/t"),
    ("tac_with_loss_EUR_yr", "Annual cost incl. lost IPA, per year", "{:,.0f} €"),
]
COST_NOTE = (
    "Screening-level costs in 2024 euros. Separation cost is per tonne of product and excludes "
    "the value of lost IPA; annual cost includes it."
)
# Rounded headline figures: (key, label, scale, digits, unit, unit of a change).
CARDS = [
    ("total_heating_kW", "Heating", 1, 0, "kW", "kW"),
    ("overall_ipa_recovery_pct", "IPA recovery", 1, 1, "%", "percentage points"),
    ("lcos_EUR_t", "Separation cost", 1, 0, "€/t product", "€/t"),
    ("tac_with_loss_EUR_yr", "Annual cost incl. lost IPA", 1e-3, 0, "k€/yr", "k€/yr"),
]
BOTTOMS_NOTE = "The bottoms specification is IPA / (IPA + water)."
# Display name and scale of each optimizer decision (fractions are shown as wt%).
DECISIONS = {
    "distillate_ipa_wt": ("Distillate, wt% IPA", 100),
    "bottoms_ipa_wt": ("Bottoms, wt% IPA in IPA + water", 100),
    "feed_subcooling_K": ("Feed subcooling, K", 1),
    "product_ipa_wt": ("Product purity, wt% IPA", 100),
}
# The same decisions in a sentence: name and unit after scaling.
LIMITS = {
    "distillate_ipa_wt": ("Distillate composition", "wt% IPA"),
    "bottoms_ipa_wt": ("Bottoms composition", "wt% IPA in IPA + water"),
    "feed_subcooling_K": ("Feed subcooling", "K"),
    "product_ipa_wt": ("Product purity", "wt% IPA"),
}
LITERATURE = {
    "distillate_ipa_wt_pct": "Distillate, wt% IPA",
    "steam_t_yr": "Steam, t/yr",
    "electricity_MWh_yr": "Electricity, MWh/yr",
    "cooling_water_m3_yr": "Cooling water, m³/yr",
    "membrane_area_m2": "Membrane area, m²",
    "capital_EUR_yr": "Annualized capital, €/yr",
    "operating_EUR_yr": "Operating cost, €/yr",
    "lcos_EUR_t": "Separation cost, €/t",
}
PAGE_NOTES = {
    "Simulate": "Solve one fixed design and check it independently.",
    "Optimize": "Search the operating point from multiple starting points.",
    "Cases": "Frozen results for the three documented cases.",
    "Validation and limits": "Comparison with a published design, and what the model cannot show.",
}

logging.getLogger("idaes").setLevel(logging.ERROR)
logging.getLogger("pyomo").setLevel(logging.ERROR)

# --------------------------------------------------------------------------- presentation

ACCENT = "#0d9488"  # chart colours: at least 3:1 on both the light and the dark page
FEED = "#c2650a"

_CSS = """<style>
.stApp {
  --ws-muted:color-mix(in srgb,currentColor 82%,transparent);
  --ws-line:color-mix(in srgb,currentColor 22%,transparent);
  --ws-accent:color-mix(in srgb,currentColor 45%,#0d9488);
  --ws-invalid:color-mix(in srgb,currentColor 35%,#dc2626);
  --ws-button:#0f766e;
  --ws-serif:"Iowan Old Style","Charter","Palatino Linotype","Book Antiqua",Georgia,serif;
}
[data-testid="stAppDeployButton"]{display:none;}
.stMainBlockContainer,.block-container{padding-top:4rem;padding-bottom:3rem;max-width:1320px;}
.stApp h1,.stApp h2,.stApp h3{font-family:var(--ws-serif);font-weight:600;}
.stApp h2{font-size:1.75rem;border-bottom:1px solid var(--ws-line);padding:0.25rem 0 0.35rem;}
.stApp h3{font-size:1.2rem;padding:0.2rem 0;scroll-margin-top:5rem;}
/* Short outcome above the form; amber marks numbers that belong to earlier inputs. */
.ws-summary {
  border:1px solid var(--ws-line);
  border-left:4px solid var(--ws-accent);
  border-radius:8px;
  padding:0.7rem 0.9rem;
  margin-bottom:1rem;
}
.ws-summary.ws-old{border-color:#d97706;background:color-mix(in srgb,#d97706 10%,transparent);}
.ws-summary a{display:inline-block;padding:0.3rem 0;font-weight:600;}
.ws-figures{display:flex;flex-wrap:wrap;gap:0.25rem 1.5rem;margin:0.35rem 0;}
.ws-figures strong{font-variant-numeric:tabular-nums;}
.st-key-stale_result{border-left:4px solid #d97706;padding-left:1rem;}
/* Streamlit fades captions with opacity; that is what pushed them below 4.5:1. */
[data-testid="stCaptionContainer"],[data-testid="stImageCaption"] {
  color:var(--ws-muted) !important;
  opacity:1 !important;
  font-size:0.9rem;
}
[data-testid="stCaptionContainer"] p {
  color:inherit !important;
  opacity:1 !important;
  font-size:inherit;
}
.ws-brand{display:flex;align-items:center;gap:0.7rem;}
.ws-mark{display:inline-flex;flex:none;color:var(--ws-accent);}
.ws-title{font-family:var(--ws-serif);font-size:1.4rem;line-height:1.15;font-weight:600;}
.ws-sub{font-size:0.9rem;color:var(--ws-muted);margin:0.35rem 0 1rem;}
.ws-label {
  font-size:0.78rem;
  font-weight:700;
  letter-spacing:0.08em;
  text-transform:uppercase;
  color:var(--ws-accent);
}
.ws-invalid{color:var(--ws-invalid);font-size:0.9rem;font-weight:600;margin-bottom:1rem;}
.ws-steps {
  display:grid;
  grid-template-columns:repeat(4,1fr);
  border:1px solid var(--ws-line);
  border-top:3px solid var(--ws-accent);
  border-radius:8px;
  margin-bottom:1.25rem;
}
.ws-steps.ws-refused{border:2px dashed var(--ws-invalid);}
.ws-step{position:relative;padding:0.6rem 1.4rem 0.7rem 0.9rem;}
.ws-step:not(:last-child)::after {
  content:"→";
  position:absolute;
  right:0.4rem;
  top:50%;
  transform:translateY(-50%);
  color:var(--ws-accent);
}
.ws-value{font-weight:600;font-variant-numeric:tabular-nums;}
.ws-note{font-size:0.9rem;color:var(--ws-muted);}
.ws-cards {
  display:grid;
  grid-template-columns:repeat(4,minmax(0,1fr));
  gap:0.75rem;
  margin:0.25rem 0 1.25rem;
}
.ws-card {
  border:1px solid var(--ws-line);
  border-left:3px solid var(--ws-accent);
  border-radius:8px;
  padding:0.6rem 0.85rem;
}
.ws-big{font-size:1.55rem;line-height:1.3;font-variant-numeric:tabular-nums;}
.ws-big small{font-size:0.95rem;}
/* One row per record on a desktop; one labelled card per record on a phone. */
.ws-table{margin:0.25rem 0 1.25rem;font-size:0.95rem;}
.ws-tr {
  display:grid;
  grid-auto-flow:column;
  grid-auto-columns:minmax(0,1fr);
  gap:0.75rem;
  padding:0.4rem 0;
  border-bottom:1px solid var(--ws-line);
}
.ws-tr > span{text-align:right;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;}
.ws-tr > span:first-child{text-align:left;font-weight:600;}
.ws-th > span{font-weight:600;color:var(--ws-muted);}
.ws-cellname{display:none;}
.ws-bar{margin-bottom:0.6rem;}
.ws-bar-text{display:flex;justify-content:space-between;gap:1rem;font-size:0.95rem;}
.ws-bar-text span:last-child{font-weight:600;font-variant-numeric:tabular-nums;white-space:nowrap;}
.ws-bar-fill{height:0.5rem;min-width:2px;border-radius:2px;background:#0d9488;}
.ws-key{display:flex;flex-wrap:wrap;gap:0.2rem 1.1rem;font-size:0.9rem;margin:0 0 1rem;}
.ws-glyph{font-weight:700;margin-right:0.35rem;}
[data-testid="stForm"],[data-testid="stExpander"] details {
  border:1px solid var(--ws-line);
  border-radius:10px;
}
[data-testid="stExpander"] summary p{font-weight:600;}
[data-testid="stMetricLabel"]{color:inherit !important;opacity:1 !important;}
[data-testid="stMetricLabel"] *,[data-testid="stMetricValue"] * {
  white-space:normal !important;
  overflow:visible !important;
  text-overflow:clip !important;
}
[data-testid="stMetricValue"]{font-variant-numeric:tabular-nums;font-size:1.2rem;}
.stApp button[kind="primary"],.stApp button[kind="primaryFormSubmit"] {
  background-color:var(--ws-button);
  border-color:var(--ws-button);
  color:#ffffff;
  font-weight:600;
}
.stApp button[kind="primaryFormSubmit"]:hover{filter:brightness(1.15);}
.stApp button[kind="primaryFormSubmit"]:focus-visible {
  outline:2px solid var(--ws-accent);
  outline-offset:2px;
}
[data-testid="stRadioOption"][data-selected] > div > div:first-child {
  background-color:var(--ws-button) !important;
  border-color:var(--ws-button) !important;
}
[data-testid="stImageContainer"] img{background:#ffffff;border-radius:6px;}
@media (max-width:800px) {
  .ws-cards,.ws-steps{grid-template-columns:repeat(2,minmax(0,1fr));}
  .ws-step:not(:last-child)::after{content:none;}
}
@media (max-width:640px) {
  .stApp h2{font-size:1.45rem;}
  .ws-big{font-size:1.25rem;}
  .ws-step{padding:0.5rem 0.7rem;}
  .st-key-stale_result{padding-left:0.6rem;}
  .ws-th{display:none;}
  .ws-tr {
    grid-auto-flow:row;
    grid-template-columns:repeat(2,minmax(0,1fr));
    gap:0.15rem 1rem;
    border:1px solid var(--ws-line);
    border-radius:8px;
    padding:0.6rem 0.75rem;
    margin-bottom:0.6rem;
  }
  .ws-tr > span{text-align:left;}
  .ws-tr > span:first-child{grid-column:1 / -1;}
  .ws-tr > span:first-child .ws-cellname{display:none;}
  .ws-cellname{display:block;font-size:0.85rem;color:var(--ws-muted);}
  [data-testid="stHorizontalBlock"]:has([data-testid="stMetric"]) > [data-testid="stColumn"] {
    flex:1 1 calc(50% - 0.5rem);
    min-width:calc(50% - 0.5rem);
  }
  [data-testid="stExpandSidebarButton"]{width:auto;}
  [data-testid="stExpandSidebarButton"]::after{content:"Pages";margin-left:0.3rem;}
}
</style>"""

# Original mark: a tray column next to a dashed membrane, joined by a vapour line.
_MARK = (
    '<svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true" focusable="false">'
    '<rect x="5" y="3" width="10" height="26" rx="5" fill="none" stroke="currentColor" '
    'stroke-width="2"/>'
    '<path d="M7.5 11h5M7.5 16h5M7.5 21h5" stroke="currentColor" stroke-width="1.6" '
    'stroke-linecap="round"/>'
    '<path d="M15 7h6v18" fill="none" stroke="currentColor" stroke-width="1.6" '
    'stroke-linejoin="round" opacity="0.55"/>'
    '<path d="M25 6v20" stroke="currentColor" stroke-width="2.2" stroke-dasharray="2.5 2.5"/>'
    "</svg>"
)


def markup(text: str, where: Any = st) -> None:
    """Render HTML built here; every dynamic part must already be escaped."""
    where.markdown(text, unsafe_allow_html=True)


def label(text: str, where: Any = st) -> None:
    """Small uppercase group label in the accent colour (text is escaped)."""
    markup(f'<div class="ws-label">{html.escape(text)}</div>', where)


def table(name: str, headers: list[str], rows: list[list[str]]) -> None:
    """Text table that becomes one labelled card per row on a phone, so no column is cut."""
    head = "".join(f'<span role="columnheader">{html.escape(h)}</span>' for h in headers)
    body = ""
    for row in rows:
        cells = "".join(
            f'<span role="{"cell" if i else "rowheader"}">'
            f'<span class="ws-cellname">{html.escape(h)}</span>'
            f"{html.escape(value)}</span>"
            for i, (h, value) in enumerate(zip(headers, row, strict=True))
        )
        body += f'<div class="ws-tr" role="row">{cells}</div>'
    markup(
        f'<div class="ws-table" role="table" aria-label="{html.escape(name)}">'
        f'<div class="ws-tr ws-th" role="row">{head}</div>{body}</div>'
    )


# --------------------------------------------------------------------------- model calls


@st.cache_data(show_spinner=False)
def run_simulation(fields: dict[str, Any]) -> dict[str, Any]:
    return simulate(Scenario(**fields)).to_dict()


@st.cache_data(show_spinner=False)
def run_optimization(fields: dict[str, Any], objective: str) -> dict[str, Any]:
    return optimize(Scenario(**fields), objective).to_dict()


def solve(run: Any, *args: Any) -> dict[str, Any]:
    """Call the model. It reports failed designs itself but raises if IPOPT cannot be found."""
    try:
        return run(*args)
    except RuntimeError as exc:
        return {"status": "solver_missing", "detail": f"{type(exc).__name__}: {exc}"}


@st.cache_data
def read_json(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def model_azeotrope(nrtl_set: str) -> tuple[float, float] | None:
    """(wt% IPA, column pressure in kPa) stored with the committed baseline run of this set.

    The app always runs the column at that baseline pressure. None if the file is missing.
    """
    try:
        run = read_json("cases/validated-baseline/results.json")["runs"][nrtl_set]
        wt = 100 * run["verification"]["azeotrope"]["wt_ipa"]
        return wt, run["scenario"]["column_pressure_kPa"]
    except (OSError, KeyError):
        return None


def azeotrope_text() -> str:
    """The azeotrope limit in words, with the stored value of each parameter set if available."""
    found = [(name, az) for name, key in SETS.items() if (az := model_azeotrope(key))]
    if not found:
        return "The distillate must stay below the model azeotrope."
    values = "; ".join(f"{az[0]:.1f} wt% IPA with {name}" for name, az in found)
    return (
        "The distillate must stay below the model azeotrope, which depends on pressure and "
        f"parameter set. At the column's {found[0][1][1]:.1f} kPa: {values}."
    )


def search_bounds() -> str:
    """The optimizer's numerical bounds from the frozen criteria."""
    try:
        frozen = read_json("configs/c3/frozen.json")["optimization"]["decision_variables"]
    except (OSError, KeyError):
        return ""
    parts = []
    for key in ("distillate_ipa_wt", "bottoms_ipa_wt", "feed_subcooling_K"):
        name, unit = LIMITS[key]
        low, high = (DECISIONS[key][1] * x for x in frozen[key])
        parts.append(f"{name.lower()} {low:g} to {high:g} {unit}")
    return (
        f"Numerical search bounds: {'; '.join(parts)}. They are not a feasible range. "
        + azeotrope_text()
    )


def cost_uncertainty() -> dict[str, float]:
    """Stored Monte Carlo figures of the frozen optimization case, k€/yr ({} if missing)."""
    try:
        m = read_json("cases/baseline-vs-optimized/manifest.json")
        k = m["kpis"]
        return {
            "low": k["mc_optimized_p5_EUR_yr"] / 1e3,
            "high": k["mc_optimized_p95_EUR_yr"] / 1e3,
            "saving_low": k["mc_saving_p5_EUR_yr"] / 1e3,
            "saving_high": k["mc_saving_p95_EUR_yr"] / 1e3,
            "draws": m["monte_carlo"]["n_samples"],
        }
    except (OSError, KeyError):
        return {}


def input_bounds() -> dict[str, list[float]]:
    """Accepted ranges from the frozen criteria; purity also ends where the flux data end."""
    try:
        frozen = read_json("configs/c3/frozen.json")
    except OSError:
        return {}
    bounds = dict(frozen["scenario_bounds"])
    low, high = bounds["product_ipa_wt"]
    driest = 1 - frozen["dehydrator"]["local_water_wt_range"][0]
    bounds["product_ipa_wt"] = [low, min(high, driest)]
    return bounds


def purity_is_fixed(product_ipa_wt: float) -> bool:
    """At the end of the membrane data the optimizer fixes the purity instead of choosing it."""
    limit = input_bounds().get("product_ipa_wt")
    return limit is not None and abs(product_ipa_wt - limit[1]) < 1e-9


def plain(text: str) -> str:
    """Model warnings without internal identifiers."""
    for name, key in SETS.items():
        text = text.replace(key, name)
    return text.replace(", ADR 0005", "")


def limit_text(raw: str) -> str:
    """One entry of the optimizer's `active` list in plain words and display units.

    The optimizer reports "<decision> at lower bound <v>", "<decision> at upper bound <v>",
    "<decision> fixed at <v> (reason)" with mass fractions, or the recovery constraint.
    """
    if raw == "minimum overall IPA recovery":
        return "**IPA recovery** is at the required minimum."
    key, _, rest = raw.partition(" ")
    words, _, number = rest.split(" (")[0].rpartition(" ")
    try:
        name, unit = LIMITS[key]
        value = f"{DECISIONS[key][1] * float(number):g} {unit}"
    except (KeyError, ValueError):
        return raw
    if words == "fixed at":
        return (
            f"**{name}** was not optimized. It is fixed at {value}: the target is the highest "
            "purity the membrane data cover."
        )
    side = "lower" if "lower" in words else "upper"
    target = ", which is the purity target" if (key, side) == ("product_ipa_wt", "lower") else ""
    return f"**{name}** is at its {side} limit, {value}{target}."


# --------------------------------------------------------------------------- shared widgets


def range_note(where: Any, name: str, value: float, unit: str, scale: float = 1) -> None:
    """Range the model checks before solving; after a submit it says what to change if outside."""
    if name not in (bounds := input_bounds()):
        return
    low, high = (scale * x for x in bounds[name])
    if value > high + 1e-9:
        text = f"{value:g} is too high: enter {high:g} {unit} or less."
    elif value < low - 1e-9:
        text = f"{value:g} is too low: enter {low:g} {unit} or more."
    else:
        where.caption(f"Input range: {low:g} to {high:g} {unit}.")
        return
    markup(f'<div class="ws-invalid">{html.escape(text)}</div>', where)


def above_azeotrope(nrtl_set: str, distillate_wt_pct: float) -> str:
    """Why this distillate cannot be reached ("" if it is below the stored azeotrope)."""
    az = model_azeotrope(nrtl_set)
    if az is None or distillate_wt_pct < az[0]:
        return ""
    return (
        f"The distillate target of {distillate_wt_pct:g} wt% IPA is not below the model azeotrope "
        f"({az[0]:.1f} wt% IPA at {az[1]:.1f} kPa with this parameter set), so the column cannot "
        "reach it. Enter a lower value."
    )


def distillate_note(where: Any, nrtl_set: str, distillate_wt_pct: float) -> None:
    """The input range is wider than what can be separated; say so under the field."""
    if problem := above_azeotrope(nrtl_set, distillate_wt_pct):
        markup(f'<div class="ws-invalid">{html.escape(problem)}</div>', where)
        return
    where.caption(
        f"Not every value in the input range has a solution. {azeotrope_text()} A lean target can "
        "also fail, because even the lowest reflux gives a richer distillate."
    )


def failure(status: str, detail: str, fields: dict[str, Any]) -> None:
    text = STATUS.get(status, status)
    limit = input_bounds().get("product_ipa_wt")
    if limit and fields["product_ipa_wt"] > limit[1] + 1e-9:
        text += f" Set product purity to {100 * limit[1]:g} wt% IPA or less."
    if status in ("solver_failure", "verification_failure"):
        problem = above_azeotrope(fields["nrtl_set"], round(100 * fields["distillate_ipa_wt"], 6))
        if problem:
            text += f" {problem}"
        elif status == "solver_failure":
            text += (
                " Either no such design exists or the solver did not converge; this run does not "
                "show which."
            )
    if status == "input_out_of_bounds":
        detail += " (compositions here are mass fractions: 0.85 means 85 wt%)"
    st.error(f"**{text}**\n\nDetails: {detail}")


def validity(warnings: list[str], applicability: dict[str, Any] | None = None) -> None:
    """What the numbers below may be used for, next to the result and not in a footnote."""
    a = applicability or {}
    lines = []
    if a.get("vle_extrapolated"):
        p, t = a["fitted_pressure_kPa"], [x - 273.15 for x in a["fitted_temperature_K"]]
        ct = [x - 273.15 for x in a["column_temperature_K"]]
        fitted = f"{p[0]:g} kPa" if p[0] == p[1] else f"{p[0]:g} to {p[1]:g} kPa"
        lines.append(
            f"**Vapor-liquid model (NRTL) is extrapolated.** Fitted at {fitted} and {t[0]:.1f} to "
            f"{t[1]:.1f} °C; this column runs at {a['column_pressure_kPa']:.1f} kPa and "
            f"{ct[0]:.1f} to {ct[1]:.1f} °C."
        )
        warnings = [w for w in warnings if not w.startswith("NRTL set")]
    lines += [plain(w) for w in warnings]
    if a.get("dehydrator_extrapolated") is False:
        lines.append(
            "The membrane flux model itself is not extrapolated: designs outside its data are "
            "refused."
        )
    lines.append("No result of this model has been compared with plant data.")
    st.warning(
        "**Screening-level result. Read it with these limits:**\n\n"
        + "\n".join("- " + line for line in lines)
    )


def equipment(r: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(name, value, unit) of column and membrane outputs, as the model reports them.

    The model counts heat added as positive; the condenser duty is shown as heat removed.
    """
    return [
        ("Reflux ratio", f"{r['column']['reflux_ratio']:.3f}", "mol/mol distillate"),
        ("Reboiler duty", f"{r['duties_kW']['reboiler']:,.1f}", "kW"),
        ("Condenser duty", f"{-r['duties_kW']['condenser']:,.1f}", "kW removed"),
        ("Membrane area", f"{r['dehydrator']['area_m2']:,.2f}", "m²"),
    ]


def cards(items: list[tuple[str, str, str, str]]) -> None:
    """Cards of (name, value, unit, note); an empty note takes no space."""
    body = "".join(
        f'<div class="ws-card" role="listitem"><div>{html.escape(name)}</div>'
        f'<div class="ws-big">{html.escape(value)} <small>{html.escape(unit)}</small></div>'
        + (f'<div class="ws-note">{html.escape(note)}</div>' if note else "")
        + "</div>"
        for name, value, unit, note in items
    )
    markup(f'<div class="ws-cards" role="list">{body}</div>')


def show_equipment(r: dict[str, Any], base: dict[str, Any] | None = None) -> None:
    """Column and membrane outputs of a solved run, next to the baseline run if there is one."""
    st.markdown("**Column and membrane**")
    before = [f"Baseline: {value}" for _, value, _ in equipment(base)] if base else [""] * 4
    cards([(*item, note) for item, note in zip(equipment(r), before, strict=True)])
    text = (
        "Condenser duty is the column's overhead condenser; the permeate condenser is separate. "
        "Heating above also includes the preheater and the membrane section."
    )
    if az := r["verification"].get("azeotrope"):
        text = (
            f"Distillate {r['kpis']['distillate_ipa_wt_pct']:.2f} wt% IPA; model azeotrope "
            f"{100 * az['wt_ipa']:.1f} wt% IPA at {r['scenario']['column_pressure_kPa']:.1f} kPa "
            f"with this parameter set. {text}"
        )
    st.caption(text)


def metrics(kpis: dict[str, float], base: dict[str, float] | None = None) -> None:
    """Rounded headline cards; the unrounded model output stays one click away."""
    items = []
    for key, name, scale, digits, unit, change_unit in CARDS:
        change = ""
        if base:
            digits_ = max(digits, 1)
            change = f"{scale * (kpis[key] - base[key]):+,.{digits_}f} {change_unit} vs baseline"
        items.append((name, f"{scale * kpis[key]:,.{digits}f}", unit, change))
    cards(items)
    st.caption(COST_NOTE)
    if base:
        text = "Changes are relative to the baseline design for the same input."
        if u := cost_uncertainty():
            text += (
                " Cost uncertainty is not calculated for this run. In the frozen case study, "
                f"{u['draws']:,} draws of the cost parameters put the optimized annual cost incl. "
                f"lost IPA between {u['low']:,.0f} and {u['high']:,.0f} k€/yr, and its saving "
                f"between {u['saving_low']:.1f} and {u['saving_high']:.1f} k€/yr (5 to 95 %). "
                "The designs were held fixed, so vapor-liquid model error is not included."
            )
        st.caption(text)
    with st.expander("Unrounded model output"):
        for col, (key, name, fmt) in zip(st.columns(len(HEAD)), HEAD, strict=True):
            col.metric(name, fmt.format(kpis[key]))
        st.caption("The extra digits are for traceability. They do not express accuracy.")


def process_strip(
    where: Any,
    d: dict[str, Any],
    optimized: bool = False,
    refused: bool = False,
    run: dict[str, Any] | None = None,
) -> None:
    """Process route with the design inputs, including the derived water content and feed tray.

    `refused`: the model gave no result, so the strip must not look like a working design.
    `run`: the solved result; its outputs then replace the inputs they answer.
    """
    other = 100 * (1 - d["ipa_wt"] - d["water_wt"])
    distillate = "to be optimized" if optimized else f"{100 * d['distillate_ipa_wt']:g} wt% IPA"
    column = f"{d['n_trays']} trays"
    column_note = f"Feed enters on tray {d['feed_tray']}, counted from the top"
    membrane = "Dehydration"
    target = f"{100 * d['product_ipa_wt']:g} wt% IPA"
    product = (target, "Purity target")
    if optimized and purity_is_fixed(d["product_ipa_wt"]):
        product = (target, "Purity fixed: the target is the highest the membrane data cover")
    elif optimized:
        product = (f"at least {target}", "Purity target")
    if refused:
        product = ("No result", f"Requested: {target}")
    elif run:
        kpis = run["kpis"]
        (_, reflux, _), (_, reboiler, _), (_, condenser, _), (_, area, _) = equipment(run)
        distillate = f"{kpis['distillate_ipa_wt_pct']:.2f} wt% IPA"
        distillate += " (optimized)" if optimized else ""
        column += f", reflux ratio {reflux}"
        column_note += f". Reboiler {reboiler} kW, condenser {condenser} kW removed"
        membrane = f"{area} m² membrane"
        note = product[1]
        if optimized and not purity_is_fixed(d["product_ipa_wt"]):
            note = f"Optimized; target at least {target}"
        product = (f"{kpis['product_ipa_wt_pct']:.2f} wt% IPA", note)
    steps = [
        (
            "Wet solvent feed",
            f"{d['feed_kg_h']:,g} kg/h",
            f"{100 * d['ipa_wt']:g} wt% IPA, {100 * d['water_wt']:g} wt% water, "
            f"{other:g} wt% other",
        ),
        ("Distillation", column, column_note),
        ("Membrane", membrane, f"Distillate in: {distillate}"),
        ("Product", *product),
    ]
    cells = "".join(
        f'<div class="ws-step" role="listitem"><div class="ws-label">{html.escape(name)}</div>'
        f'<div class="ws-value">{html.escape(value)}</div>'
        f'<div class="ws-note">{html.escape(note)}</div></div>'
        for name, value, note in steps
    )
    if refused:
        markup('<div class="ws-invalid">Submitted inputs, no valid result:</div>', where)
    css = "ws-steps ws-refused" if refused else "ws-steps"
    markup(f'<div class="{css}" role="list">{cells}</div>', where)


def frozen_reference() -> None:
    """Committed baseline KPIs, shown before the first run. Read from disk, never hardcoded."""
    path = "cases/validated-baseline/manifest.json"
    if not (ROOT / path).exists():
        return
    manifest = read_json(path)
    kpis = manifest.get("kpis", {})
    if all(isinstance(kpis.get(key), int | float) for key, _, _ in HEAD):
        label("Reference: frozen baseline case")
        st.caption(f"Committed result from `{path}`, not a live run.")
        metrics(kpis)
        validity(manifest.get("warnings", []))


def stale_reason(failed: bool, same_as_form: bool) -> str:
    """Why the stored result is not the current one ("" if it is)."""
    if failed:
        return "The latest submission gave no result."
    if not same_as_form:
        # the form resets when the page changes; the stored results do not
        return "The form now holds different inputs from the ones that were solved."
    return ""


def summary(where: Any, r: dict[str, Any], reason: str, notes: tuple[str, ...] = ()) -> None:
    """Short outcome above the form, with its main limits and a link to the full results."""
    values = [
        (name, f"{scale * r['kpis'][key]:,.{digits}f}", unit)
        for key, name, scale, digits, unit, _ in CARDS
    ]
    figures = "".join(
        f'<span role="listitem">{html.escape(name)}: <strong>{html.escape(value)} '
        f"{html.escape(unit)}</strong></span>"
        for name, value, unit in values + equipment(r)
    )
    title = f"Out of date. {reason} Previous valid result:" if reason else "Current result"
    limits = "Screening-level estimate, not checked against plant data."
    if r.get("applicability", {}).get("vle_extrapolated"):
        limits += " The vapor-liquid model is used outside its fitted range."
    note = "".join(f"<div>{html.escape(line)}</div>" for line in notes)
    markup(
        f'<div class="ws-summary{" ws-old" if reason else ""}" role="region" '
        f'aria-label="Result summary"><div><strong>{html.escape(title)}</strong></div>'
        f'<div class="ws-figures" role="list">{figures}</div>{note}'
        f'<div class="ws-note">{html.escape(limits)}</div>'
        '<a href="#full-results">Go to full results</a></div>',
        where,
    )


def results(reason: str) -> Any:
    """Container for the full results; an amber edge and title mark an out-of-date result."""
    box = st.container(key="stale_result" if reason else "current_result")
    title = "Full results (out of date)" if reason else "Full results"
    box.subheader(title, anchor="full-results")
    if reason:
        box.warning(
            f"**Out of date: previous valid result.** {reason} The process strip above and "
            "everything below belong to the last design that solved."
        )
    return box


def feed_inputs(prefix: str) -> dict[str, Any]:
    """Inputs shared by both model pages. The widgets allow values the model refuses."""
    a, b, c = st.columns(3, gap="medium")
    label("Feed", a)
    feed = a.number_input("Feed, kg/h", value=1000.0, step=100.0, key=prefix + "feed")
    range_note(a, "feed_kg_h", feed, "kg/h")
    ipa = a.number_input(
        "IPA in feed, wt%",
        value=40.0,
        step=5.0,
        key=prefix + "ipa",
        help="Water is set to 98 wt% minus the IPA content.",
    )
    range_note(a, "ipa_wt", ipa, "wt%", 100)
    label("Column and product", b)
    trays = b.number_input(
        "Trays",
        value=20,
        step=1,
        key=prefix + "trays",
        help="Trays only; the reboiler and condenser are extra. The feed tray is placed at 75 % of "
        "the tray count from the top (at least tray 2).",
    )
    range_note(b, "n_trays", trays, "trays")
    purity = b.number_input(
        "Product purity, wt% IPA",
        value=99.5,
        step=0.1,
        format="%.2f",
        key=prefix + "purity",
        help="The upper end is where the membrane flux data end; higher targets are refused.",
    )
    range_note(b, "product_ipa_wt", purity, "wt% IPA", 100)
    label("Economics and thermodynamics", c)
    steam = c.number_input("Steam price, €/t", value=35.0, step=5.0, key=prefix + "steam")
    params = c.selectbox(
        "NRTL parameter set",
        list(SETS),
        key=prefix + "set",
        help="Vapor-liquid parameters and the pressure they were fitted at. See Validation and "
        "limits for why both are offered.",
    )
    c.caption(
        "The column runs at 101.3 kPa: just above the Marzal data (100 kPa) and more than 20 kPa "
        "above the Barbieri data (60 to 80 kPa)."
    )
    return Scenario.baseline(
        basis="c3",
        feed_kg_h=float(feed),
        ipa_wt=ipa / 100,
        water_wt=round(0.98 - ipa / 100, 10),
        n_trays=int(trays),
        feed_tray=max(2, round(0.75 * trays)),
        product_ipa_wt=round(purity / 100, 10),
        cost_overrides={"steam_price": float(steam)},
        nrtl_set=SETS[params],
    ).to_dict()


def show_streams(streams: dict[str, Any]) -> None:
    st.subheader("Streams")
    rows = []
    for name, s in streams.items():
        w = s["wt_frac"]
        other = sum(v for k, v in w.items() if k not in ("ipa", "water"))
        rows.append(
            [
                name.replace("_", " ").capitalize(),
                s["phase"],
                f"{s['T_K'] - 273.15:.1f}",
                f"{s['P_kPa']:,.1f}",
                f"{s['total_kg_h']:,.1f}",
                f"{100 * w['ipa']:.2f}",
                f"{100 * w['water']:.2f}",
                f"{100 * other:.2f}",
            ]
        )
    headers = ["Stream", "Phase", "T, °C", "P, kPa abs", "Flow, kg/h"]
    headers += ["IPA, wt%", "Water, wt%", "Other, wt%"]
    table("Streams", headers, rows)
    st.caption(
        "Pressures are set by the model basis; pressure drops are not calculated. "
        "Stream wt% is a share of the whole stream, including other components. "
        f"{BOTTOMS_NOTE} The two bottoms figures can therefore differ."
    )


def temperature_chart(column: dict[str, Any], n_trays: int) -> None:
    """Column profile. Stage 1 is the top tray; the stage after the last tray is the reboiler."""
    points = [{"stage": s["stage"], "T": s["T_K"] - 273.15} for s in column["stages"]]
    last, feed = points[-1]["stage"], column["feed_tray"]
    reboiler = last == n_trays + 1
    marks = {1, feed, last}
    ticks = sorted(marks | {n for n in range(5, last, 5) if all(abs(n - m) > 1 for m in marks)})
    end = "reboiler" if reboiler else "bottom"
    x = {
        "field": "stage",
        "type": "quantitative",
        "title": f"Stage (1 = top tray, {last} = {end})",
        "scale": {"domain": [1, last], "nice": False, "zero": False},
        "axis": {"values": ticks, "format": "d"},
    }
    y = {
        "field": "T",
        "type": "quantitative",
        "title": "Temperature, °C",
        "scale": {"zero": False},
    }
    tooltip = [
        {"field": "stage", "type": "quantitative", "title": "Stage"},
        {**y, "format": ".1f"},
    ]
    line = {"type": "line", "color": ACCENT, "point": {"color": ACCENT, "filled": True}}
    layers: list[dict[str, Any]] = [
        {
            "data": {"values": [{"stage": feed}]},
            "mark": {"type": "rule", "color": FEED, "strokeWidth": 2, "strokeDash": [4, 3]},
            "encoding": {"x": x},
        },
        {
            "data": {"values": points},
            "mark": line,
            "encoding": {"x": x, "y": y, "tooltip": tooltip},
        },
    ]
    keys = [("━", ACCENT, "stage temperature"), ("┇", FEED, f"feed tray {feed}")]
    if reboiler:
        dot = {"type": "point", "shape": "square", "filled": True, "size": 110, "opacity": 1}
        layers.append(
            {
                "data": {"values": points[-1:]},
                "mark": {**dot, "color": ACCENT},
                "encoding": {"x": x, "y": y, "tooltip": tooltip},
            }
        )
        keys.append(("■", ACCENT, f"reboiler, stage {last}"))
    top, bottom = points[0]["T"], points[-1]["T"]
    text = f"{top:.1f} °C on the top tray, {bottom:.1f} °C at the {end}."
    st.markdown(text)
    items = "".join(
        f'<span role="listitem"><span class="ws-glyph" style="color:{color}" aria-hidden="true">'
        f"{glyph}</span>{html.escape(name)}</span>"
        for glyph, color, name in keys
    )
    markup(f'<div class="ws-key" role="list" aria-label="Chart key">{items}</div>')
    spec = {"height": 300, "background": "transparent", "description": text, "layer": layers}
    st.vega_lite_chart(data=None, spec=spec)
    trays = f"The {n_trays} trays are stages 1 to {n_trays}. " if reboiler else ""
    st.caption(
        f"{trays}The overhead condenser is not a stage in this profile. "
        "The temperature axis does not start at zero."
    )


def cost_bars(cost: dict[str, Any]) -> None:
    """Cost items with their values as text; items under 2 % of the total share one bar."""
    operating = {
        k.replace("insurance_maintenance", "insurance and maintenance"): v
        for k, v in cost["operating_items"].items()
    }
    items = {k: (v, "operating") for k, v in operating.items()}
    items |= {k: (v, "annualized capital") for k, v in cost["capital_items"].items()}
    items["Lost IPA"] = (cost["ipa_loss_EUR_yr"], "value of product lost")
    total = sum(v for v, _ in items.values())
    ranked = sorted(items.items(), key=lambda item: -item[1][0])
    large = [item for item in ranked if item[1][0] >= 0.02 * total]
    small = [item for item in ranked if item[1][0] < 0.02 * total]
    bars = [(f"{k[0].upper()}{k[1:].replace('_', ' ')} ({kind})", v) for k, (v, kind) in large]
    if small:
        bars.append((f"{len(small)} items under 2 % each", sum(v for _, (v, _) in small)))
    widest = max((v for _, v in bars), default=0) or 1
    body = "".join(
        f'<div class="ws-bar" role="listitem"><div class="ws-bar-text"><span>{html.escape(name)}'
        f"</span><span>{v / 1e3:,.0f} k€/yr</span></div>"
        f'<div class="ws-bar-fill" style="width:{max(0.0, 100 * v / widest):.1f}%"></div></div>'
        for name, v in bars
    )
    markup(f'<div role="list" aria-label="Annual cost by item">{body}</div>')
    st.caption(f"The items add up to {total / 1e3:,.0f} k€/yr, including lost IPA.")
    with st.expander("All cost items"):
        table(
            "All cost items",
            ["Item", "Type", "k€/yr"],
            [[k.replace("_", " "), kind, f"{v / 1e3:,.1f}"] for k, (v, kind) in ranked],
        )


def show_run(r: dict[str, Any]) -> None:
    show_streams(r["streams"])
    with st.expander("All heat duties"):
        rows = [
            [
                name.replace("_", " ").capitalize(),
                f"{abs(kW):,.1f}",
                "added" if kW > 0 else "removed",
            ]
            for name, kW in r["duties_kW"].items()
        ]
        table("Heat duties", ["Duty", "kW", "Heat"], rows)
        st.caption("The headline heating is the sum of the duties marked as added.")
    left, right = st.columns(2, gap="medium")
    with left.container(border=True):
        st.subheader("Column temperature")
        temperature_chart(r["column"], r["scenario"]["n_trays"])
    with right.container(border=True):
        st.subheader("Annual cost by item")
        cost_bars(r["cost"])
    checks = r["verification"]["checks"]
    passed = sum(x["passed"] for x in checks)
    with st.expander(f"Independent check: {passed} of {len(checks)} passed"):
        st.caption("These checks show that the equations close, not that the model is accurate.")
        st.dataframe(pd.DataFrame(checks), hide_index=True, width="stretch")


# --------------------------------------------------------------------------- pages


def page_simulate() -> None:
    st.header("Simulate one design")
    st.write("Distillation up to just below the azeotrope, then membrane dehydration.")
    top = st.container()
    strip = st.container()
    with st.form("simulate_form"):
        fields = feed_inputs("s_")
        label("Operating point")
        a, b, c = st.columns(3, gap="medium")
        distillate = a.number_input(
            "Distillate, wt% IPA",
            value=85.0,
            step=1.0,
            key="s_xd",
            help="Must also stay below the azeotrope; the membrane removes the remaining water.",
        )
        range_note(a, "distillate_ipa_wt", distillate, "wt% IPA", 100)
        distillate_note(a, fields["nrtl_set"], distillate)
        bottoms = b.number_input(
            "Bottoms, wt% IPA",
            value=0.2,
            step=0.05,
            format="%.3f",
            key="s_xb",
            help=BOTTOMS_NOTE + " Other components are not counted.",
        )
        range_note(b, "bottoms_ipa_wt", bottoms, "wt% IPA", 100)
        subcooling = c.number_input("Feed subcooling, K", value=0.0, step=5.0, key="s_sub")
        range_note(c, "feed_subcooling_K", subcooling, "K")
        fields["distillate_ipa_wt"] = distillate / 100
        fields["bottoms_ipa_wt"] = bottoms / 100
        fields["feed_subcooling_K"] = float(subcooling)
        go = st.form_submit_button("Run simulation", type="primary")
        st.caption("Solves column and membrane, then runs the independent check.")
    if go:
        st.session_state["simulate"] = fields
    if "simulate" not in st.session_state:
        process_strip(strip, fields)
        st.info(
            "The form holds the frozen baseline. Run it, or change values first. A run returns "
            "streams, the column temperature profile, the cost breakdown and the independent check."
        )
        frozen_reference()
        return
    shown = st.session_state["simulate"]
    with st.spinner("Solving the column"):
        r = solve(run_simulation, shown)
    failed = r["status"] != "success"
    if failed:
        failure(r["status"], r["detail"], shown)
        if "simulate_valid" not in st.session_state:
            process_strip(strip, shown, refused=True)
            return
        shown, r = st.session_state["simulate_valid"]
    else:
        st.session_state["simulate_valid"] = (shown, r)
    process_strip(strip, shown, run=r)
    reason = stale_reason(failed, shown == fields)
    summary(top, r, reason)
    with results(reason):
        if not failed:
            st.success(
                f"Solved in {r['wall_time_s']:.1f} s. Balances, equilibrium and cost pass the "
                "independent check, which shows consistency and not physical accuracy."
            )
        metrics(r["kpis"])
        show_equipment(r)
        validity(r["warnings"], r.get("applicability"))
        show_run(r)


def page_optimize() -> None:
    st.header("Optimize the operating point")
    st.write(
        "Chooses distillate and bottoms composition, feed subcooling and product purity (at least "
        "the target), with at least 99 % IPA recovery. Eight starting points, about 5 seconds."
    )
    if limit := input_bounds().get("product_ipa_wt"):
        st.caption(
            f"The membrane data end at {100 * limit[1]:g} wt% IPA. With that target the purity is "
            "fixed and only the other three are chosen."
        )
    top = st.container()
    strip = st.container()
    with st.form("optimize_form"):
        fields = feed_inputs("o_")
        label("Objective")
        objective = OBJECTIVES[st.selectbox("Minimize", list(OBJECTIVES), key="o_objective")]
        if bounds := search_bounds():
            st.caption(bounds)
        go = st.form_submit_button("Run optimization", type="primary")
        st.caption("Each start is solved and independently checked.")
    form = (fields, objective)
    if go:
        st.session_state["optimize"] = form
    if "optimize" not in st.session_state:
        process_strip(strip, fields, optimized=True)
        st.info("The form holds the frozen case. Run it, or change values first.")
        frozen_reference()
        return
    shown = st.session_state["optimize"]
    with st.spinner("Solving from eight starting points"):
        o = solve(run_optimization, *shown)
    failed = o["status"] != "success"
    if failed:
        failure(o["status"], o["detail"], shown[0])
        if "optimize_valid" not in st.session_state:
            process_strip(strip, shown[0], optimized=True, refused=True)
            return
        shown, o = st.session_state["optimize_valid"]
    else:
        st.session_state["optimize_valid"] = (shown, o)
    process_strip(strip, shown[0], optimized=True, run=o["optimum"])
    reason = stale_reason(failed, shown == form)
    objective = shown[1]
    kpi = OBJECTIVE_KPI[objective]
    title = next((k for k, v in OBJECTIVES.items() if v == objective), kpi)
    scale, unit = (1e-3, "k€/yr") if kpi.endswith("EUR_yr") else (1, "kW")
    base, optimum = o["baseline"], o["optimum"]
    change = "no baseline to compare with"
    if base["status"] == "success":
        difference = scale * (optimum["kpis"][kpi] - base["kpis"][kpi])
        change = f"{difference:+,.1f} {unit} vs baseline"
    # entries start with the decision's key, except the recovery constraint
    at_limit = [LIMITS.get(a.split(" ")[0], ("IPA recovery", ""))[0] for a in o["active"]]
    chosen = []
    for key, value in o["decisions"].items():
        name, chosen_unit = LIMITS.get(key, (key, ""))
        factor = DECISIONS.get(key, (key, 1))[1]
        chosen.append(f"{name.lower()} {factor * value:.2f} {chosen_unit}".rstrip())
    outcome = f"Objective, {title[0].lower()}{title[1:]}: {change}."
    if kpi.endswith("EUR_yr") and (u := cost_uncertainty()):
        outcome += (
            " This is a point estimate. For scale, the annual cost incl. lost IPA is uncertain "
            f"from {u['low']:,.0f} to {u['high']:,.0f} k€/yr in the frozen case study (5 to 95 %)."
        )
    notes = (
        f"Selected operating point: {'; '.join(chosen)}.",
        outcome,
        f"Fixed or at a limit: {', '.join(at_limit) or 'nothing'}.",
    )
    summary(top, optimum, reason, notes)
    with results(reason):
        show_optimum(o, title, scale, unit, failed)


def show_optimum(o: dict[str, Any], title: str, scale: float, unit: str, failed: bool) -> None:
    """Full optimization results, from the headline figures down to the streams."""
    if not failed:
        st.success(
            f"{o['n_verified_starts']} of {len(o['starts'])} starts reached a verified optimum "
            f"in {o['wall_time_s']:.1f} s. Objective: {title}."
        )
    rejected = [s for s in o["starts"] if s["status"] != "success"]
    if rejected:
        reasons = sorted({f"{s['status'].replace('_', ' ')}: {s['detail']}" for s in rejected})
        st.caption(f"Starts without a verified optimum: {len(rejected)}. {'; '.join(reasons)}")
    if o["distinct_optima"]:
        lo, hi = (scale * v for v in o["objective_range"])
        st.warning(f"The starts found different optima, from {lo:,.1f} to {hi:,.1f} {unit}.")
    base = o["baseline"]
    solved = base["status"] == "success"
    if not solved:
        st.warning("The baseline design does not solve for this input, so there is no comparison.")
    optimum = o["optimum"]
    left, right = st.columns([3, 2], gap="medium")
    with left.container(border=True):
        st.subheader("Decisions")
        rows = []
        for k, v in o["decisions"].items():
            name, factor = DECISIONS.get(k, (k, 1))
            start = o["scenario"][k]
            before = "–" if start is None else f"{factor * start:.2f}"
            rows.append([name, before, f"{factor * v:.2f}"])
        table("Decisions", ["Variable", "Baseline", "Optimum"], rows)
    with right.container(border=True):
        st.subheader("Limits reached")
        st.markdown("\n".join("- " + limit_text(a) for a in o["active"]) or "None.")
        if o["active"]:
            st.caption("A wider range, if it could be justified, might give a different optimum.")
    metrics(optimum["kpis"], base["kpis"] if solved else None)
    show_equipment(optimum, base if solved else None)
    validity(optimum["warnings"], optimum.get("applicability"))
    with st.expander(f"Starting points ({len(o['starts'])})"):
        starts = []
        for s in o["starts"]:
            value = s.get("objective")
            starts.append(
                {
                    "Start": ", ".join(f"{v:g}" for v in s["start"]),
                    "Result": s["status"],
                    f"{title}, {unit}": None if value is None else round(scale * value, 1),
                    "Detail": s["detail"],
                }
            )
        st.dataframe(pd.DataFrame(starts), hide_index=True, width="stretch")
        st.caption(
            "Start = distillate and bottoms IPA (mass fractions), then feed subcooling in K."
        )
    show_run(optimum)


def page_cases() -> None:
    st.header("Frozen cases")
    case = st.radio("Case", list(CASES), format_func=CASES.get, horizontal=True, key="case")
    folder = ROOT / "cases" / case
    if not (folder / "manifest.json").exists():
        st.warning("No results for this case yet. Run `make cases` (needs IPOPT).")
        return
    m = read_json(f"cases/{case}/manifest.json")
    text = (folder / "README.md").read_text(encoding="utf-8")
    with st.container(border=True):
        label("Conclusion")
        conclusion = text.split("## Conclusion")[1].split("## Figures")[0].strip()
        st.write(conclusion)
        note = (
            "Frozen case text. The checks behind it are numerical; no case was compared with "
            "plant data."
        )
        if "slightly outside their fitted pressure" in conclusion:
            note += (
                ' "Slightly outside" fits only the Marzal set (100 kPa): the column runs at 101.3 '
                "kPa and the Barbieri set was fitted at 60 to 80 kPa."
            )
        st.caption(note)
        if m.get("warnings"):
            label("Model limits")
            st.markdown("\n".join("- " + plain(w) for w in m["warnings"]))
    captions = text.split("## Figures")[1].split("## Warnings")[0].split("![")[1:]
    fig_cols = st.columns(2, gap="medium")
    for i, block in enumerate(captions):
        name = block.split("]")[0]
        fig_cols[i % 2].image(str(folder / "figures" / name), caption=block.split("*")[1])
    st.caption("Static images; open one full screen to read small labels.")
    with st.expander("Key results and origin"):
        st.dataframe(
            pd.DataFrame({"KPI": list(m["kpis"]), "Value": [str(v) for v in m["kpis"].values()]}),
            hide_index=True,
            width="stretch",
        )
        st.json({k: v for k, v in m.items() if k != "kpis"})


def page_validation() -> None:
    st.header("Validation and limits")
    st.write("What the model cannot show, then how it compares with one published design.")
    with st.container(border=True):
        st.subheader("What this model does not show")
        st.markdown(
            """
- Screening-level cost, not an industrial estimate. Its uncertainty is much wider than the optimization saving.
- The membrane is a reduced-order model fitted to five published rows at 130 °C and 20 mbar.
- No product purity above 99.5 wt%: there are no membrane data, and the membrane flux model is not extrapolated.
- Other parts are extrapolated: at 1 atm both vapor-liquid parameter sets are used outside their fitted pressure, and the IPA heat of vaporization is extended from 380 K to 403.15 K.
- One vapor-liquid check failed and stays failed (Gate B): two laboratories disagree at 60 kPa. Both parameter sets are offered.
- 20 trays are an assumption; about 12 trays look cheaper in this cost model.
- No comparison with plant data.
"""  # noqa: E501
        )
    try:
        check = read_json("evidence/c3-literature.json")["check"]
    except OSError:
        st.warning("No evidence found. Run `make evidence-c3` (needs IPOPT).")
        return
    lit, ours = check["comparison"], check["result"]["scenario"]
    base = Scenario.baseline(basis="c3").to_dict()
    st.subheader("Against a published Aspen Plus design (Khan et al. 2025)")
    st.markdown(f"**Design basis:** {check['case']}.")
    st.markdown(
        f"The design compared below has {100 * ours['ipa_wt']:g} wt% IPA in the feed and "
        f"{ours['n_trays']} trays. The app's baseline has {100 * base['ipa_wt']:g} wt% and "
        f"{base['n_trays']} trays. Do not compare the separation costs of the two."
    )
    table(
        "Comparison with a published design",
        ["Quantity", "Published", "This model", "Difference", "Allowed", "Within tolerance"],
        [
            [
                LITERATURE.get(k, k),
                f"{c['published']:,g}" if c["published"] < 1000 else f"{c['published']:,.0f}",
                f"{c['ours']:,.1f}" if c["ours"] < 1000 else f"{c['ours']:,.0f}",
                f"{100 * c['relative_difference']:+.1f} %",
                f"±{100 * c['tolerance']:g} %",
                "Yes" if c["within"] else "No",
            ]
            for k, c in lit.items()
        ],
    )
    st.caption(
        "Tolerances are relative to the published value and were frozen before the comparison. "
        "Membrane data and prices come from the same paper; energy use is the independent part. "
        "The feed preheater is left out of the capital cost here because the source has none."
    )


PAGES = {
    "Simulate": page_simulate,
    "Optimize": page_optimize,
    "Cases": page_cases,
    "Validation and limits": page_validation,
}

st.set_page_config(page_title="fabchem-optimizer", layout="wide")
markup(_CSS)
with st.sidebar:
    markup(
        '<div class="ws-brand">'
        f'<span class="ws-mark">{_MARK}</span>'
        '<div class="ws-title" role="heading" aria-level="1">fabchem-optimizer</div></div>'
        '<div class="ws-sub">Recovering IPA from a wet solvent stream: distillation, then '
        "membrane dehydration</div>"
    )
    choice = st.radio("Page", list(PAGES), captions=[PAGE_NOTES[p] for p in PAGES], key="page")
    st.divider()
    st.caption(f"Version {__version__}. Screening-level model, not a design tool.")
label("fabchem-optimizer · IPA solvent recovery")
PAGES[choice]()
