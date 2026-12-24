"""Monte Carlo on the cost model for fixed designs (ADR 0005). Distributions: cost_basis.json."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np

from fabchem import tea
from fabchem.scenario import frozen_c3


def draws(n: int, seed: int) -> dict[str, np.ndarray]:
    """One array per uncertain value, in the order of the cost basis file."""
    rng = np.random.default_rng(seed)
    out = {}
    for name, d in tea.cost_basis()["distributions"].items():
        if name == "note":
            continue
        if "tri" in d:
            low, mode, high = d["tri"]
            out[name] = rng.triangular(low, mode, high, size=n)
        else:
            low, high = d["uniform"]
            out[name] = rng.uniform(low, high, size=n)
    return out


def summary(x: np.ndarray, nominal: float) -> dict[str, float]:
    p = np.percentile(x, [5, 25, 50, 75, 95])
    return {
        "nominal": nominal,
        "mean": float(x.mean()),
        "sd": float(x.std(ddof=1)),
        **{f"p{k}": float(v) for k, v in zip((5, 25, 50, 75, 95), p, strict=True)},
        "probability_at_or_below_nominal": float((x <= nominal).mean()),
        "mean_standard_error": float(x.std(ddof=1) / np.sqrt(len(x))),
    }


def overlap(a: np.ndarray, b: np.ndarray, bins: int = 60) -> float:
    """Shared area of the two normalized histograms on common bins (1 = identical)."""
    edges = np.linspace(min(a.min(), b.min()), max(a.max(), b.max()), bins + 1)
    ha, hb = (np.histogram(x, edges)[0] / len(x) for x in (a, b))
    return float(np.minimum(ha, hb).sum())


def rank_correlation(x: np.ndarray, y: np.ndarray) -> float:
    rx, ry = (np.argsort(np.argsort(v)) for v in (x, y))
    return float(np.corrcoef(rx, ry)[0, 1])


def monte_carlo(
    designs: Mapping[str, Mapping[str, float]], n: int | None = None, seed: int | None = None
) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """`designs`: name -> cost-model quantities; each is compared with the ones
    before it, on the same draws. Returns the summary and the samples of cost including lost IPA."""
    cfg = frozen_c3()["monte_carlo"]
    n, seed = n or cfg["n"], cfg["seed"] if seed is None else seed
    d = draws(n, seed)
    values: dict[str, Any] = {**tea.base_values(), **d}
    samples: dict[str, np.ndarray] = {}
    out: dict[str, Any] = {"n": n, "seed": seed, "designs": {}}
    for name, q in designs.items():
        nominal, c = tea.annual_cost(q), tea.annual_cost(q, values)
        product = q["product_kg_h"] * values["operating_hours"] / 1e3
        total = samples[name] = np.asarray(c["tac_with_loss_EUR_yr"])
        lcos_nominal = nominal["tac_EUR_yr"] / (
            q["product_kg_h"] * tea.base_values()["operating_hours"] / 1e3
        )
        out["designs"][name] = {
            "tac_with_loss_EUR_yr": summary(total, nominal["tac_with_loss_EUR_yr"]),
            "tac_EUR_yr": summary(np.asarray(c["tac_EUR_yr"]), nominal["tac_EUR_yr"]),
            "lcos_EUR_t": summary(np.asarray(c["tac_EUR_yr"]) / product, lcos_nominal),
            "rank_correlation": {k: rank_correlation(v, total) for k, v in d.items()},
        }
    for ref in list(designs)[:-1]:
        later = list(designs)[list(designs).index(ref) + 1 :]
        out["against_" + ref] = {
            name: {
                "overlap": overlap(samples[ref], samples[name]),
                "probability_cheaper_same_draw": float((samples[name] < samples[ref]).mean()),
                "saving_EUR_yr": summary(
                    samples[ref] - samples[name],
                    out["designs"][ref]["tac_with_loss_EUR_yr"]["nominal"]
                    - out["designs"][name]["tac_with_loss_EUR_yr"]["nominal"],
                ),
            }
            for name in later
        }
    return out, samples
