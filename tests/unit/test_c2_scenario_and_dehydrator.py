"""Input validation and the reduced-order dehydration unit; no solver needed."""

import pytest

from fabchem.flowsheet import DehydratorOutOfRange, permeate_water_fraction, simulate
from fabchem.scenario import RunResult, Scenario, frozen


def test_frozen_list_is_large_enough_and_within_bounds():
    specs = frozen()["scenarios"]
    assert len(specs) >= 20
    assert len({s["name"] for s in specs}) == len(specs)
    for s in specs:
        assert Scenario.baseline(**s["overrides"]).problems() == [], s["name"]


@pytest.mark.parametrize(
    "bad",
    [
        {"column_pressure_kPa": 202.65},
        {"feed_kg_h": 0.0},
        {"feed_kg_h": float("nan")},
        {"water_wt": 0.50},
        {"feed_tray": 21},
        {"nrtl_set": "lintu2014"},
        {"column_spec": "operation"},
        {"column_spec": "composition", "bottoms_ipa_wt": None},
        {"column_spec": "other"},
        {"pervaporation_case": "5mbar"},
    ],
)
def test_out_of_bounds_input_is_a_recorded_failure(bad):
    r = simulate(Scenario.baseline(**bad))
    assert r.status == "input_out_of_bounds"
    assert r.detail and not r.ok and r.streams == {}


def test_permeate_table_nodes_and_interpolation():
    for w, p in ((0.15, 0.9877), (0.20, 0.9906), (0.25, 0.9925), (0.30, 0.9937)):
        got, extrapolated = permeate_water_fraction(w, "20mbar", "reject")
        assert got == pytest.approx(p, abs=1e-12) and not extrapolated
    assert permeate_water_fraction(0.175, "20mbar", "reject")[0] == pytest.approx(0.98915)
    assert permeate_water_fraction(0.15, "50mbar", "reject") == (0.9819, False)


def test_outside_the_table_is_rejected_or_flagged_never_silent():
    for w in (0.12, 0.149, 0.31):
        with pytest.raises(DehydratorOutOfRange):
            permeate_water_fraction(w, "20mbar", "reject")
    value, extrapolated = permeate_water_fraction(0.13, "20mbar", "flag")
    assert extrapolated and value == pytest.approx(0.98654)
    for w, case in ((0.05, "20mbar"), (0.31, "20mbar"), (0.16, "50mbar")):
        with pytest.raises(DehydratorOutOfRange):
            permeate_water_fraction(w, case, "flag")


def test_run_result_round_trip():
    r = simulate(Scenario.baseline(feed_kg_h=1.0))
    assert RunResult.from_dict(r.to_dict()) == r
