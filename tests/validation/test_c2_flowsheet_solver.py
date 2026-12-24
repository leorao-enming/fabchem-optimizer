"""Gate C2 solver tests. These are not skipped without IPOPT: a missing solver is a failure
(the fast CI job runs tests/unit only)."""

import pytest

from fabchem.flowsheet import simulate
from fabchem.scenario import Scenario


@pytest.fixture(scope="module")
def baseline():
    return simulate(Scenario.baseline())


def test_baseline_succeeds_and_is_verified(baseline):
    assert baseline.ok, baseline.detail
    assert baseline.verification["passed"]
    assert baseline.kpis["product_ipa_wt_pct"] == pytest.approx(99.5, abs=1e-6)
    assert "not a rigorous adsorption or membrane design" in " ".join(baseline.warnings)


def test_baseline_stays_below_azeotrope(baseline):
    assert baseline.verification["azeotrope_margin_wt_pct"] > 0


def test_flow_scaling_is_linear(baseline):
    double = simulate(Scenario.baseline(feed_kg_h=2000.0))
    assert double.ok
    assert double.kpis["reflux_ratio"] == pytest.approx(baseline.kpis["reflux_ratio"], rel=1e-7)
    assert double.kpis["total_heating_kW"] == pytest.approx(
        2 * baseline.kpis["total_heating_kW"], rel=1e-7
    )


def test_operation_mode_reproduces_the_design_run(baseline):
    r = simulate(
        Scenario.baseline(
            column_spec="operation",
            distillate_ipa_wt=None,
            bottoms_ipa_wt=None,
            reflux_ratio=baseline.kpis["reflux_ratio"],
            distillate_kg_h=baseline.streams["distillate"]["total_kg_h"],
        )
    )
    assert r.ok, r.detail
    for k, v in baseline.kpis.items():
        assert r.kpis[k] == pytest.approx(v, rel=1e-6)


def test_answer_does_not_depend_on_the_starting_point(baseline):
    """IPOPT started from a distorted profile must reach the same column."""
    from pyomo.environ import value

    from fabchem import column
    from fabchem.ipa_water import NRTL_SETS

    sc = Scenario.baseline()
    feed = column.volatile_feed(sc)
    start = column.starting_profile(sc, feed, NRTL_SETS[sc.nrtl_set])
    m = column.build(sc, start, feed)
    for i in m.fs.stages:
        st = m.fs.stage[i]
        st.temperature.set_value(st.temperature.value + 2.0)
        for p in ("Liq", "Vap"):
            st.flow_mol_phase[p].set_value(1.3 * st.flow_mol_phase[p].value)
    m.fs.reflux_ratio.set_value(1.0)
    assert column.solve(m)["termination_condition"] == "optimal"
    assert value(m.fs.reflux_ratio) == pytest.approx(baseline.kpis["reflux_ratio"], rel=1e-6)


def test_distillate_above_the_azeotrope_is_not_reported_as_success():
    r = simulate(Scenario.baseline(distillate_ipa_wt=0.90))
    assert r.status == "solver_failure"
    assert not r.streams


def test_out_of_range_dehydrator_keeps_the_column_result():
    r = simulate(Scenario.baseline(distillate_ipa_wt=0.865))
    assert r.status == "dehydrator_out_of_range"
    assert "product" not in r.streams and r.verification["passed"]
