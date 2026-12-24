"""Figures of the three cases and the architecture diagram. Static PNG, one light style."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch, Rectangle

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
INK, SOFT, GRID, PALE = "#191919", "#666666", "#e4e4e4", "#eef4fc"
SEQ = LinearSegmentedColormap.from_list("seq", ["#e9f2fd", "#7fb2ee", "#1c5fae"])
plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.edgecolor": SOFT,
        "axes.labelcolor": SOFT,
        "axes.titlesize": 10,
        "axes.titleweight": "bold",
        "axes.titlelocation": "left",
        "axes.titlecolor": INK,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "axes.axisbelow": True,
        "grid.color": GRID,
        "grid.linewidth": 0.7,
        "xtick.color": SOFT,
        "ytick.color": SOFT,
        "text.color": INK,
        "lines.linewidth": 2,
        "legend.frameon": False,
        "savefig.dpi": 170,
        "savefig.bbox": "tight",
    }
)
ITEM = {
    "column": "Column",
    "preheater": "Preheater",
    "feed_pump": "Pump",
    "dehydrator_heater": "Dehydrator heater",
    "interstage_heater": "Interstage heater",
    "permeate_condenser": "Permeate condenser",
    "membrane_modules": "Membrane modules",
    "vacuum_pump": "Vacuum pump",
    "chiller": "Chiller",
    "steam": "Steam",
    "electricity": "Electricity",
    "cooling_water": "Cooling water",
    "waste": "Waste treatment",
    "labor": "Labor",
    "insurance_maintenance": "Insurance, maintenance",
    "ipa_loss": "Lost IPA",
}


def save(fig: Any, folder: Path, name: str) -> str:
    fig.savefig(folder / name, metadata={"Software": None})
    plt.close(fig)
    return name


def box(ax: Any, x: float, y: float, w: float, h: float, text: str, fill: str = PALE) -> None:
    ax.add_patch(
        FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.12", fc=fill, ec=BLUE)
    )
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=8.5)


def arrow(ax: Any, a: tuple[float, float], b: tuple[float, float], text: str = "", **kw: Any):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="-|>", mutation_scale=11, color=SOFT, lw=1.3))
    if text:
        at = kw.get("at", ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.12))
        ax.text(*at, text, ha=kw.get("ha", "center"), va=kw.get("va", "bottom"), fontsize=8)


def canvas(w: float, h: float) -> tuple[Any, Any]:
    fig, ax = plt.subplots(figsize=(w, h))
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


# ------------------------------------------------------------------ case 1
def stream_diagram(run: dict[str, Any], folder: Path) -> str:
    s, d = run["streams"], run["duties_kW"]

    def label(name: str) -> str:
        x = s[name]
        return f"{x['total_kg_h']:.0f} kg/h\n{100 * x['wt_frac']['ipa']:.1f} wt% IPA"

    fig, ax = canvas(9.2, 3.5)
    box(ax, 1.35, 1.45, 1.1, 0.8, f"Preheater\n{d['preheater']:.0f} kW")
    box(
        ax,
        3.35,
        0.75,
        1.35,
        2.2,
        f"Column\n{run['scenario']['n_trays']} trays\n\nreboiler\n{d['reboiler']:.0f} kW\n"
        f"condenser\n{d['condenser']:.0f} kW",
    )
    heat = d["dehydrator_feed_heater"] + d["dehydrator_interstage_heat"]
    box(ax, 6.05, 1.3, 1.45, 1.1, f"Membrane\n(reduced-order)\n130 °C, 20 mbar\nheat {heat:.0f} kW")
    arrow(ax, (0.1, 1.85), (1.35, 1.85), "Feed\n" + label("feed"), at=(0.62, 1.95))
    arrow(ax, (2.45, 1.85), (3.35, 1.85))
    arrow(ax, (4.7, 1.85), (6.05, 1.85), "Distillate\n" + label("distillate"), at=(5.37, 1.95))
    arrow(ax, (7.5, 1.85), (9.1, 1.85), "Product\n" + label("product"), at=(8.35, 1.95))
    arrow(ax, (4.02, 0.75), (4.02, 0.1), "Bottoms\n" + label("bottoms"), at=(4.12, 0.1), ha="left")
    arrow(
        ax,
        (6.77, 1.3),
        (6.77, 0.1),
        "Permeate\n" + label("permeate_condensate"),
        at=(6.87, 0.3),
        ha="left",
    )
    return save(fig, folder, "stream-diagram.png")


def column_profile(runs: dict[str, Any], folder: Path) -> str:
    fig, axes = plt.subplots(1, 2, figsize=(8.4, 3.6), sharey=True)
    names = {"marzal1996_100kpa": ("Marzal 1996", BLUE), "barbieri2024": ("Barbieri 2024", ORANGE)}
    for key, (label, color) in names.items():
        st = runs[key]["column"]["stages"]
        n = [x["stage"] for x in st]
        axes[0].plot([x["T_K"] - 273.15 for x in st], n, color=color, label=label)
        axes[1].plot([x["x"]["ipa"] for x in st], n, color=color, label=label)
    axes[0].invert_yaxis()
    axes[0].set_yticks([1, 5, 10, 15, 21])
    axes[0].set(xlabel="Temperature, °C", ylabel="Stage", title="Temperature")
    axes[1].set(xlabel="IPA in liquid, mole fraction", title="Liquid composition")
    feed = runs["marzal1996_100kpa"]["column"]["feed_tray"]
    for ax in axes:
        ax.axhline(feed, color=SOFT, lw=1, ls=":")
    axes[1].text(0.3, feed - 0.25, f"feed, tray {feed}", color=SOFT, fontsize=8)
    axes[0].legend(loc="center left", bbox_to_anchor=(0.35, 0.45))
    fig.tight_layout()
    return save(fig, folder, "column-profile.png")


def items(run: dict[str, Any]) -> dict[str, float]:
    c = run["cost"]
    return {
        **c["operating_items"],
        **c["capital_items"],
        "ipa_loss": c["ipa_loss_EUR_yr"],
    }


def cost_breakdown(run: dict[str, Any], folder: Path) -> str:
    c = run["cost"]
    rows = sorted(items(run).items(), key=lambda t: t[1])
    fig, ax = plt.subplots(figsize=(7.4, 4.3))
    colors = [
        BLUE if k in c["operating_items"] else ORANGE if k in c["capital_items"] else AQUA
        for k, _ in rows
    ]
    ax.barh([ITEM[k] for k, _ in rows], [v / 1e3 for _, v in rows], color=colors, height=0.62)
    for i, (_, v) in enumerate(rows):
        ax.text(v / 1e3 + 1.5, i, f"{v / 1e3:.1f}", va="center", fontsize=8)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("k€/yr, 2024")
    ax.legend(
        handles=[
            Rectangle((0, 0), 1, 1, color=BLUE, label="Operating"),
            Rectangle((0, 0), 1, 1, color=ORANGE, label="Annualized capital"),
            Rectangle((0, 0), 1, 1, color=AQUA, label="Value of lost IPA"),
        ],
        loc="lower right",
    )
    return save(fig, folder, "cost-breakdown.png")


def baseline_figures(out: dict[str, Any], folder: Path) -> list[str]:
    run = out["lead"]
    return [
        stream_diagram(run, folder),
        column_profile(out["runs"], folder),
        cost_breakdown(run, folder),
    ]


# ------------------------------------------------------------------ case 2
def optimized_figures(out: dict[str, Any], folder: Path) -> list[str]:
    main = out["optimizations"]["marzal1996_100kpa"]
    a, b = items(main["baseline"]), items(main["optimum"])
    diff = sorted(((k, (b[k] - a[k]) / 1e3) for k in a), key=lambda t: -t[1])
    fig, ax = plt.subplots(figsize=(7.4, 4.3))
    ax.barh(
        [ITEM[k] for k, _ in diff],
        [v for _, v in diff],
        color=[ORANGE if v > 0 else BLUE for _, v in diff],
        height=0.62,
    )
    for i, (_, v) in enumerate(diff):
        ax.text(
            v + (0.12 if v >= 0 else -0.12),
            i,
            f"{v:+.2f}",
            va="center",
            ha="left" if v >= 0 else "right",
            fontsize=8,
        )
    ax.axvline(0, color=SOFT, lw=1)
    ax.margins(x=0.12)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Change from baseline to optimum, k€/yr (left = cheaper)")
    names = [save(fig, folder, "cost-change.png")]

    s = {k: v / 1e3 for k, v in out["samples"].items()}
    edges = np.linspace(min(x.min() for x in s.values()), max(x.max() for x in s.values()), 61)
    fig, ax = plt.subplots(figsize=(7.4, 3.4))
    for key, color, label in (("baseline", ORANGE, "Baseline"), ("optimized", BLUE, "Optimized")):
        ax.hist(s[key], edges, histtype="step", color=color, lw=2, label=label)
        ax.axvline(np.median(s[key]), color=color, lw=1.2, ls="--")
    ax.set(xlabel="Annual cost including lost IPA, k€/yr (dashed: median)", ylabel="Draws per bin")
    ax.grid(axis="x", visible=False)
    ax.legend()
    ov = out["monte_carlo"]["against_baseline"]["optimized"]["overlap"]
    ax.set_title(f"Shared area {100 * ov:.0f} %")
    names.append(save(fig, folder, "monte-carlo.png"))

    fig, ax = plt.subplots(figsize=(7.4, 3.0))
    gain = s["baseline"] - s["optimized"]
    ax.hist(gain, 60, color=BLUE, rwidth=0.88)
    ax.axvline(0, color=INK, lw=1)
    ax.set_xlim(left=min(0.0, gain.min()) - 0.5)
    ax.grid(axis="x", visible=False)
    ax.set(xlabel="Saving of the optimized design on the same draw, k€/yr", ylabel="Draws per bin")
    names.append(save(fig, folder, "saving-distribution.png"))
    return names


# ------------------------------------------------------------------ case 3
PARAM = {
    "steam_price": "Steam price, €/t",
    "electricity_price": "Electricity price, €/MWh",
    "cooling_water_price": "Cooling water price, €/m³",
    "capex_factor": "Capital cost factor",
    "module_price": "Membrane module price, €/m²",
    "membrane_life": "Membrane life, yr",
    "flux_factor": "Membrane flux factor",
    "column_stage_exponent": "Column cost exponent (trays)",
    "wacc": "Discount rate",
    "operating_hours": "Operating hours, h/yr",
    "labor": "Labor, €/yr",
    "waste_price": "Waste treatment, €/m³",
    "ipa_price": "IPA price, €/t",
}


def stress_figures(out: dict[str, Any], folder: Path) -> list[str]:
    fig, axes = plt.subplots(1, 3, figsize=(9.6, 3.4), sharey=True)
    for ax, (sweep, scale, label) in zip(
        axes,
        (
            ("steam_price", 1, "Steam price, €/t"),
            ("feed_ipa_wt", 100, "IPA in feed, wt%"),
            ("product_ipa_wt", 100, "Product purity, wt% IPA"),
        ),
        strict=True,
    ):
        rows = [r for r in out["sweeps"] if r["sweep"] == sweep]
        for kind, color, name in (
            ("kept", ORANGE, "Baseline decisions"),
            ("optimized", BLUE, "Re-optimized"),
        ):
            pts = [
                (scale * r["x"], r[f"{kind}_lcos_EUR_t"])
                for r in rows
                if r[f"{kind}_status"] == "success"
            ]
            ax.plot(*zip(*pts, strict=True), color=color, marker="o", ms=4.5, label=name)
        gone = [scale * r["x"] for r in rows if r["optimized_status"] != "success"]
        if gone:
            step = scale * (rows[-1]["x"] - rows[-2]["x"])
            ax.axvspan(min(gone) - step / 2, max(gone) + step / 4, color="#eeeeee", lw=0)
            ax.text(
                (min(gone) + max(gone)) / 2, 0.97, "no flux\ndata",
                transform=ax.get_xaxis_transform(), ha="center", va="top", color=SOFT, fontsize=8,
            )  # fmt: skip
        ax.set_xlabel(label)
    axes[0].set_ylabel("Separation cost, €/t product")
    axes[0].legend(loc="upper left")
    fig.tight_layout()
    names = [save(fig, folder, "sensitivity.png")]

    base = out["lead"]["cost"]["tac_with_loss_EUR_yr"] / 1e3
    rows = out["tornado"][::-1]
    fig, ax = plt.subplots(figsize=(8.0, 4.4))
    for i, r in enumerate(rows):
        for end, color in (("low", BLUE), ("high", ORANGE)):
            v = r[f"cost_at_{end}"] / 1e3 - base
            ax.barh(i, v, left=base, color=color, height=0.6)
            ax.text(
                base + v + (1.5 if v >= 0 else -1.5),
                i,
                f"{r[end]:g}",
                ha="left" if v >= 0 else "right",
                va="center",
                fontsize=7.5,
            )
    ax.axvline(base, color=INK, lw=1)
    ax.set_yticks(range(len(rows)), [PARAM[r["parameter"]] for r in rows])
    ax.margins(x=0.09)
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("Annual cost including lost IPA, k€/yr")
    ax.legend(
        handles=[
            Rectangle((0, 0), 1, 1, color=BLUE, label="Low end of range"),
            Rectangle((0, 0), 1, 1, color=ORANGE, label="High end of range"),
        ],
        loc="lower right",
    )
    names.append(save(fig, folder, "tornado.png"))

    surf = out["response_surface"]
    xs, ys = (sorted({r[k] for r in surf}) for k in ("feed_ipa_wt", "steam_price"))
    z = np.array(
        [
            [next(r["lcos_EUR_t"] for r in surf if (r["feed_ipa_wt"], r["steam_price"]) == (x, y))
             for x in xs]
            for y in ys
        ],
        dtype=float,
    )  # fmt: skip
    fig, ax = plt.subplots(figsize=(6.2, 3.2))
    ax.pcolormesh(np.arange(len(xs) + 1), np.arange(len(ys) + 1), z, cmap=SEQ, ec="w", lw=2)
    for i in range(len(ys)):
        for j in range(len(xs)):
            ok = np.isfinite(z[i, j])
            dark = ok and (z[i, j] - np.nanmin(z)) > 0.55 * (np.nanmax(z) - np.nanmin(z))
            ax.text(
                j + 0.5,
                i + 0.5,
                f"{z[i, j]:.0f}" if ok else "no result",
                ha="center",
                va="center",
                color="w" if dark else INK,
            )
    ax.set_xticks(np.arange(len(xs)) + 0.5, [f"{100 * x:.0f}" for x in xs])
    ax.set_yticks(np.arange(len(ys)) + 0.5, [f"{y:.0f}" for y in ys])
    ax.grid(visible=False)
    ax.set(xlabel="IPA in feed, wt%", ylabel="Steam price, €/t", title="€/t product")
    names.append(save(fig, folder, "response-surface.png"))

    grid = out["feasibility_map"]
    kinds = {
        "success": (BLUE, "●", "valid design"),
        "solver_failure": ("#f7d3c0", "×", "no solution"),
        "dehydrator_out_of_range": ("#d9d9d9", "–", "outside flux data"),
        "verification_failure": ("#f2a600", "!", "rejected by verifier"),
        "input_out_of_bounds": ("#ffffff", "o", "outside input bounds"),
    }
    xs, ys = (sorted({r[k] for r in grid}) for k in ("feed_ipa_wt", "distillate_ipa_wt"))
    fig, ax = plt.subplots(figsize=(6.6, 4.2))
    seen = []
    for r in grid:
        color, mark, _ = kinds[r["status"]]
        i, j = xs.index(r["feed_ipa_wt"]), ys.index(r["distillate_ipa_wt"])
        ax.add_patch(Rectangle((i, j), 1, 1, fc=color, ec="w", lw=2))
        ax.text(
            i + 0.5, j + 0.5, mark, ha="center", va="center",
            color="w" if r["status"] == "success" else SOFT, fontsize=8,
        )  # fmt: skip
        seen.append(r["status"])
    ax.set_xlim(0, len(xs))
    ax.set_ylim(0, len(ys))
    ax.set_xticks(np.arange(len(xs)) + 0.5, [f"{100 * x:.0f}" for x in xs])
    ax.set_yticks(np.arange(len(ys)) + 0.5, [f"{100 * y:.0f}" for y in ys])
    ax.grid(visible=False)
    ax.set(xlabel="IPA in feed, wt%", ylabel="Distillate target, wt% IPA")
    ax.legend(
        handles=[
            Rectangle((0, 0), 1, 1, fc=c, ec=SOFT, lw=0.5, label=f"{m}  {t}")
            for k, (c, m, t) in kinds.items()
            if k in seen
        ],
        loc="upper center",
        bbox_to_anchor=(0.5, -0.15),
        ncols=3,
    )
    names.append(save(fig, folder, "feasibility-map.png"))
    return names


FIGURES: dict[str, Callable[[dict[str, Any], Path], list[str]]] = {
    "validated-baseline": baseline_figures,
    "baseline-vs-optimized": optimized_figures,
    "stress-scenarios": stress_figures,
}


def architecture(folder: Path) -> str:
    fig, ax = canvas(9.2, 4.0)
    box(ax, 0.1, 2.9, 2.0, 0.9, "Frozen inputs\nconfigs/, cost_basis.json")
    box(ax, 0.1, 1.55, 2.0, 0.9, "Dashboard (app/)\nno model code")
    box(ax, 0.1, 0.2, 2.0, 0.9, "Scripts\ncases, evidence, validate")
    box(ax, 3.0, 1.55, 1.75, 0.9, "simulate()\noptimize()")
    box(ax, 5.35, 2.9, 1.85, 0.9, "Column\nIDAES/Pyomo + NRTL")
    box(ax, 5.35, 1.55, 1.85, 0.9, "Membrane flux law\n(reduced-order)")
    box(ax, 5.35, 0.2, 1.85, 0.9, "Cost model\nMonte Carlo")
    box(ax, 7.75, 1.55, 1.4, 0.9, "verify()\nmath only", "#fdeee5")
    box(ax, 7.75, 0.2, 1.4, 0.9, "Cases, report\n+ manifest")
    arrow(ax, (2.1, 3.3), (3.4, 2.45))
    arrow(ax, (2.1, 2.0), (3.0, 2.0))
    arrow(ax, (2.1, 0.7), (3.4, 1.55))
    arrow(ax, (4.75, 2.25), (5.35, 3.2))
    arrow(ax, (4.75, 2.0), (5.35, 2.0))
    arrow(ax, (4.75, 1.75), (5.35, 0.8))
    arrow(ax, (7.2, 3.2), (8.2, 2.45))
    arrow(ax, (7.2, 2.0), (7.75, 2.0))
    arrow(ax, (7.2, 0.8), (7.95, 1.55))
    arrow(ax, (8.6, 1.55), (8.6, 1.1))
    return save(fig, folder, "architecture.png")
