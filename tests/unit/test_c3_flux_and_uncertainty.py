"""Flux law against its source rows, Monte Carlo reproducibility, committed C3 evidence."""

import json
import math
from pathlib import Path

import numpy as np
import pytest

from fabchem import dehydration as dh
from fabchem import tea, verify
from fabchem.flowsheet import simulate
from fabchem.optimize import optimize
from fabchem.scenario import Scenario, frozen, frozen_c3
from fabchem.uncertainty import draws, monte_carlo, overlap

ROOT = Path(__file__).resolve().parents[2]
SETS = ("marzal1996_100kpa", "barbieri2024")
TABLE_9 = [(0.15, 0.005, 8.0), (0.20, 0.005, 10.54), (0.25, 0.005, 13.15)]
TABLE_9 += [(0.30, 0.005, 15.85), (0.15, 0.05, 21.5)]


def evidence(name):
    return json.loads((ROOT / "evidence" / f"c3-{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("key", SETS)
@pytest.mark.parametrize(("a", "b", "flux"), TABLE_9)
def test_flux_law_reproduces_the_fitted_rows(key, a, b, flux):
    assert dh.average_flux(a, b, key, math.exp, math.log) == pytest.approx(flux, rel=0.01)


@pytest.mark.parametrize("key", SETS)
@pytest.mark.parametrize("w", [0.005, 0.05, 0.15, 0.3])
def test_partial_pressure_agrees_with_the_verifier(key, w):
    a, b = w / 18.01528, (1 - w) / 60.0950
    x = a / (a + b)
    k = verify.k_values(1 - x, 403.15, 1e3, key)[1]
    assert dh.water_partial_pressure_kPa(w, key, math.exp) == pytest.approx(x * k, rel=1e-4)


def test_flux_rises_with_water_and_permeate_is_mostly_water():
    f = [dh.local_flux(w, SETS[0], math.exp, math.log) for w in (0.005, 0.02, 0.1, 0.3)]
    assert f == sorted(f) and f[0] > 0
    assert 0.98 < dh.permeate_water(8.0) < 1


@pytest.mark.parametrize(
    "bad",
    [
        {"basis": "c4"},
        {"cost_overrides": {"no_such_value": 1.0}},
        {"cost_overrides": {"steam_price": -1.0}},
        {"nrtl_set": "marzal1996_60kpa", "column_pressure_kPa": 60.0},
        {"n_trays": 4, "feed_tray": 3},
        {"feed_kg_h": float("nan")},
    ],
)
def test_bad_input_is_a_recorded_failure(bad):
    sc = Scenario.baseline(**{"basis": "c3", **bad})
    assert simulate(sc).status == "input_out_of_bounds"
    assert optimize(sc).status == "input_out_of_bounds"


def test_optimize_refuses_what_it_cannot_support():
    assert optimize(Scenario.baseline()).status == "input_out_of_bounds"
    assert optimize(Scenario.baseline(basis="c3"), "profit").status == "input_out_of_bounds"
    purer = Scenario.baseline(basis="c3", product_ipa_wt=0.999)
    assert optimize(purer).status == "dehydrator_out_of_range"


def test_monte_carlo_is_reproducible_and_stays_in_range():
    a, b = draws(500, 1), draws(500, 1)
    assert all(np.array_equal(a[k], b[k]) for k in a)
    for k, d in tea.cost_basis()["distributions"].items():
        if k != "note":
            r = d.get("tri") or d["uniform"]
            assert a[k].min() >= r[0] and a[k].max() <= r[-1]
    x = np.linspace(0, 1, 1000)
    assert overlap(x, x) == pytest.approx(1.0) and overlap(x, x + 5) == 0.0


def test_committed_monte_carlo_can_be_rebuilt():
    opt, mc = evidence("optimization")["objectives"]["tac_with_loss"], evidence("monte-carlo")
    designs = {
        k: {
            **tea.quantities(opt[j]),
            "product_kg_h": opt[j]["streams"]["product"]["total_kg_h"],
        }
        for k, j in (("baseline", "baseline"), ("optimized", "optimum"))
    }
    again, _ = monte_carlo(designs)
    assert again["n"] >= 2000
    for k in designs:
        for p, v in mc["designs"][k]["tac_with_loss_EUR_yr"].items():
            assert again["designs"][k]["tac_with_loss_EUR_yr"][p] == pytest.approx(v, rel=1e-9)


@pytest.mark.parametrize("which", ["baseline", "optimum"])
def test_committed_results_reverify(which):
    ev = evidence("optimization")
    for run in (ev["objectives"]["tac_with_loss"], ev["parameter_sets"]["barbieri2024"]):
        v = verify.verify(run[which], frozen(), frozen_c3(), tea.cost_basis())
        assert v["passed"], [c for c in v["checks"] if not c["passed"]]


def test_tampered_cost_or_area_is_rejected():
    r = evidence("optimization")["objectives"]["tac_with_loss"]["optimum"]
    for path in (("cost", "operating_EUR_yr"), ("dehydrator", "area_m2")):
        bad = json.loads(json.dumps(r))
        bad[path[0]][path[1]] *= 1.0001
        assert not verify.verify(bad, frozen(), frozen_c3(), tea.cost_basis())["passed"]


def test_gate_c3_criteria_hold_in_the_evidence():
    cfg, run = frozen_c3()["optimization"], evidence("optimization")["objectives"]["tac_with_loss"]
    assert len(run["starts"]) == len(cfg["starts"])
    assert run["n_verified_starts"] >= cfg["min_verified_starts"]
    assert all(v > -1e-7 for v in run["margins"].values())
    k = "tac_with_loss_EUR_yr"
    assert run["optimum"]["kpis"][k] < run["baseline"]["kpis"][k]
