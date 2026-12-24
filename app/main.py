"""Streamlit dashboard. Four pages: Simulate, Optimize, Cases, Validation and limits.

It only calls simulate() and optimize() and reads committed results. No Pyomo, no NRTL
parameters and no cost formulas here.
"""

from __future__ import annotations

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
    "validated-baseline": "1. Validated baseline",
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
    "input_out_of_bounds": "Invalid input. Nothing was calculated.",
    "solver_failure": "The solver found no solution. The design may be infeasible, for example a "
    "distillate beyond the azeotrope, or the solver may be missing or have failed.",
    "dehydrator_out_of_range": "Outside the membrane data. The model does not extrapolate.",
    "verification_failure": "The solver returned an answer, but the independent check rejected it.",
}
HEAD = [
    ("total_heating_kW", "Heating", "{:,.0f} kW"),
    ("overall_ipa_recovery_pct", "IPA recovery", "{:.2f} %"),
    ("lcos_EUR_t", "Separation cost", "{:,.0f} €/t"),
    ("tac_with_loss_EUR_yr", "Annual cost incl. lost IPA", "{:,.0f} €"),
]

logging.getLogger("idaes").setLevel(logging.ERROR)
logging.getLogger("pyomo").setLevel(logging.ERROR)


@st.cache_data(show_spinner=False)
def run_simulation(fields: dict[str, Any]) -> dict[str, Any]:
    return simulate(Scenario(**fields)).to_dict()


@st.cache_data(show_spinner=False)
def run_optimization(fields: dict[str, Any], objective: str) -> dict[str, Any]:
    return optimize(Scenario(**fields), objective).to_dict()


@st.cache_data
def read_json(path: str) -> Any:
    return json.loads((ROOT / path).read_text(encoding="utf-8"))


def failure(status: str, detail: str) -> None:
    st.error(f"**{STATUS.get(status, status)}**\n\n`{status}`: {detail}")


def metrics(kpis: dict[str, float], base: dict[str, float] | None = None) -> None:
    for col, (key, label, fmt) in zip(st.columns(len(HEAD)), HEAD, strict=True):
        delta = None
        if base and abs(kpis[key] - base[key]) > 1e-9:
            delta = f"{kpis[key] - base[key]:+,.2f}"
        good = "normal" if key == "overall_ipa_recovery_pct" else "inverse"
        col.metric(label, fmt.format(kpis[key]), delta, delta_color=good)


def feed_inputs(prefix: str) -> dict[str, Any]:
    """Inputs shared by both model pages. The widgets allow values the model refuses."""
    a, b, c = st.columns(3)
    feed = a.number_input("Feed, kg/h", value=1000.0, step=100.0, key=prefix + "feed")
    ipa = a.number_input("IPA in feed, wt%", value=40.0, step=5.0, key=prefix + "ipa")
    trays = b.number_input("Trays", value=20, step=1, key=prefix + "trays")
    purity = b.number_input(
        "Product purity, wt% IPA", value=99.5, step=0.1, format="%.2f", key=prefix + "purity"
    )
    steam = c.number_input("Steam price, €/t", value=35.0, step=5.0, key=prefix + "steam")
    params = c.selectbox("NRTL parameter set", list(SETS), key=prefix + "set")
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


def stream_table(streams: dict[str, Any]) -> pd.DataFrame:
    rows = [
        {
            "Stream": name.replace("_", " "),
            "Phase": s["phase"],
            "T, °C": s["T_K"] - 273.15,
            "kg/h": s["total_kg_h"],
            "IPA, wt%": 100 * s["wt_frac"]["ipa"],
            "Water, wt%": 100 * s["wt_frac"]["water"],
        }
        for name, s in streams.items()
    ]
    return pd.DataFrame(rows).set_index("Stream").round(2)


def show_run(r: dict[str, Any]) -> None:
    st.subheader("Streams")
    st.dataframe(stream_table(r["streams"]), width="stretch")
    left, right = st.columns(2)
    left.subheader("Column temperature, °C")
    profile = pd.DataFrame(
        {
            "Stage": [s["stage"] for s in r["column"]["stages"]],
            "T": [s["T_K"] - 273.15 for s in r["column"]["stages"]],
        }
    )
    left.line_chart(profile, x="Stage", y="T", color="#257de0")
    right.subheader("Annual cost, k€")
    c = r["cost"]
    items = {**c["operating_items"], **c["capital_items"], "lost IPA": c["ipa_loss_EUR_yr"]}
    bars = pd.DataFrame(
        {"Item": [k.replace("_", " ") for k in items], "k€": [v / 1e3 for v in items.values()]}
    )
    right.bar_chart(bars, x="Item", y="k€", horizontal=True, sort="-k€", color="#257de0")
    checks = r["verification"]["checks"]
    passed = sum(x["passed"] for x in checks)
    with st.expander(f"Independent check: {passed} of {len(checks)} passed"):
        st.dataframe(pd.DataFrame(checks), hide_index=True, width="stretch")
    for w in r["warnings"]:
        st.caption("Note: " + w)


def page_simulate() -> None:
    st.header("Simulate one design")
    st.write("Distillation up to just below the azeotrope, then a membrane removes the last water.")
    with st.form("simulate_form"):
        fields = feed_inputs("s_")
        a, b, c = st.columns(3)
        fields["distillate_ipa_wt"] = (
            a.number_input("Distillate, wt% IPA", value=85.0, step=1.0, key="s_xd") / 100
        )
        fields["bottoms_ipa_wt"] = (
            b.number_input("Bottoms, wt% IPA", value=0.2, step=0.05, format="%.3f", key="s_xb")
            / 100
        )
        fields["feed_subcooling_K"] = float(
            c.number_input("Feed subcooling, K", value=0.0, step=5.0, key="s_sub")
        )
        go = st.form_submit_button("Run simulation", type="primary")
    if go:
        st.session_state["simulate"] = fields
    if "simulate" not in st.session_state:
        st.info("The form holds the frozen baseline. Run it, or change values first.")
        return
    with st.spinner("Solving the column"):
        r = run_simulation(st.session_state["simulate"])
    if r["status"] != "success":
        failure(r["status"], r["detail"])
        return
    st.success(f"Solved and independently verified in {r['wall_time_s']:.1f} s.")
    metrics(r["kpis"])
    show_run(r)


def page_optimize() -> None:
    st.header("Optimize the operating point")
    st.write(
        "Chooses distillate and bottoms composition, feed subcooling and product purity (at least "
        "the target), with at least 99 % IPA recovery. Eight starting points, about 5 seconds."
    )
    with st.form("optimize_form"):
        fields = feed_inputs("o_")
        objective = OBJECTIVES[st.selectbox("Minimize", list(OBJECTIVES), key="o_objective")]
        go = st.form_submit_button("Run optimization", type="primary")
    if go:
        st.session_state["optimize"] = (fields, objective)
    if "optimize" not in st.session_state:
        st.info("The form holds the frozen case. Run it, or change values first.")
        return
    fields, objective = st.session_state["optimize"]
    with st.spinner("Solving from eight starting points"):
        o = run_optimization(fields, objective)
    if o["status"] != "success":
        failure(o["status"], o["detail"])
        return
    st.success(
        f"{o['n_verified_starts']} of {len(o['starts'])} starts reached a verified optimum "
        f"in {o['wall_time_s']:.1f} s."
    )
    if o["distinct_optima"]:
        lo, hi = o["objective_range"]
        st.warning(f"The starts found different optima, from {lo:,.0f} to {hi:,.0f}.")
    base = o["baseline"]
    solved = base["status"] == "success"
    if not solved:
        st.warning("The baseline design does not solve for this input, so there is no comparison.")
    metrics(o["optimum"]["kpis"], base["kpis"] if solved else None)
    left, right = st.columns(2)
    left.subheader("Decisions")
    left.dataframe(
        pd.DataFrame(
            [
                {
                    "Variable": k,
                    "Baseline": o["scenario"][k],
                    "Optimum": round(v, 5),
                }
                for k, v in o["decisions"].items()
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    right.subheader("Limits reached")
    for a in o["active"] or ["none"]:
        right.write("- " + a)
    st.subheader("Starting points")
    name = OBJECTIVE_KPI[objective]
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Start": ", ".join(f"{v:g}" for v in s["start"]),
                    "Result": s["status"],
                    name: s.get("objective"),
                    "Detail": s["detail"],
                }
                for s in o["starts"]
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    show_run(o["optimum"])


def page_cases() -> None:
    st.header("Frozen cases")
    case = st.radio("Case", list(CASES), format_func=CASES.get, horizontal=True, key="case")
    folder = ROOT / "cases" / case
    if not (folder / "manifest.json").exists():
        st.warning("No results for this case yet. Run `make cases` (needs IPOPT).")
        return
    m = read_json(f"cases/{case}/manifest.json")
    text = (folder / "README.md").read_text(encoding="utf-8")
    st.write(text.split("## Conclusion")[1].split("## Figures")[0].strip())
    captions = text.split("## Figures")[1].split("## Warnings")[0].split("![")[1:]
    for block in captions:
        name = block.split("]")[0]
        st.image(str(folder / "figures" / name), caption=block.split("*")[1])
    with st.expander("Key results and origin"):
        st.dataframe(
            pd.DataFrame({"KPI": list(m["kpis"]), "Value": [str(v) for v in m["kpis"].values()]}),
            hide_index=True,
            width="stretch",
        )
        st.json({k: v for k, v in m.items() if k != "kpis"})


def page_validation() -> None:
    st.header("Validation and limits")
    try:
        lit = read_json("evidence/c3-literature.json")["check"]["comparison"]
    except OSError:
        st.warning("No evidence found. Run `make evidence-c3` (needs IPOPT).")
        return
    st.subheader("Against a published Aspen Plus design (Khan et al. 2025)")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Quantity": k,
                    "Published": c["published"],
                    "This model": round(c["ours"], 2),
                    "Difference, %": round(100 * c["relative_difference"], 1),
                    "Within frozen tolerance": c["within"],
                }
                for k, c in lit.items()
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "Membrane data and prices come from the same paper; energy use is the independent part."
    )
    st.subheader("What this model does not show")
    st.markdown(
        """
- Screening-level cost, not an industrial estimate. Its uncertainty is much wider than the optimization saving.
- The membrane is a reduced-order model fitted to five published rows at 130 °C and 20 mbar.
- No product purity above 99.5 wt%: there are no data.
- One vapor-liquid check failed and stays failed (Gate B): two laboratories disagree at 60 kPa. Both parameter sets are offered.
- At 1 atm both sets are used outside their fitted pressure.
- 20 trays are an assumption; about 12 trays look cheaper in this cost model.
- No comparison with plant data.
"""  # noqa: E501
    )


PAGES = {
    "Simulate": page_simulate,
    "Optimize": page_optimize,
    "Cases": page_cases,
    "Validation and limits": page_validation,
}

st.set_page_config(page_title="fabchem-optimizer", layout="wide")
st.sidebar.title("fabchem-optimizer")
st.sidebar.write("Recovering 99.5 wt% IPA from a wet solvent stream")
choice = st.sidebar.radio("Page", list(PAGES), key="page")
st.sidebar.caption(f"Version {__version__}. Screening-level model, not a design tool.")
PAGES[choice]()
