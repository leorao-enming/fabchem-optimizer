"""optimize() with IPOPT: agreement with a brute-force scan, direction of price effects."""

import pytest
from pyomo.environ import SolverFactory

from fabchem.flowsheet import simulate
from fabchem.optimize import optimize
from fabchem.scenario import Scenario

idaes = pytest.importorskip("idaes")
pytestmark = pytest.mark.skipif(
    not SolverFactory("ipopt").available(exception_flag=False), reason="IPOPT not installed"
)
START = [[0.85, 0.002, 0.0]]


def test_no_point_of_a_scan_beats_the_optimum():
    base = Scenario.baseline(basis="c3")
    o = optimize(base, starts=START)
    assert o.ok, o.detail
    best = o.optimum["kpis"]["tac_with_loss_EUR_yr"]
    seen = 0
    for xd in (0.80, 0.82, 0.83, 0.84, 0.85, 0.86):
        for xb in (0.0005, 0.001, 0.005):
            for sub in (0.0, 15.0, 30.0):
                r = simulate(
                    Scenario.baseline(
                        basis="c3", distillate_ipa_wt=xd, bottoms_ipa_wt=xb, feed_subcooling_K=sub
                    )
                )
                if r.ok:
                    seen += 1
                    assert r.kpis["tac_with_loss_EUR_yr"] >= best * (1 - 1e-6)
    assert seen >= 30


def test_dearer_steam_never_raises_steam_use():
    use = []
    for price in (10.0, 35.0, 105.0):
        sc = Scenario.baseline(basis="c3", cost_overrides={"steam_price": price})
        o = optimize(sc, starts=START)
        assert o.ok, o.detail
        use.append(o.optimum["kpis"]["total_heating_kW"])
    assert use[0] >= use[1] - 1e-6 >= use[2] - 2e-6


def test_relaxed_purity_is_used_up():
    o = optimize(Scenario.baseline(basis="c3", product_ipa_wt=0.99), starts=START)
    assert o.ok and o.decisions["product_ipa_wt"] == pytest.approx(0.99, abs=1e-6)
