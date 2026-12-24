"""The verifier must reject wrong results, not only accept right ones. No solver needed:
it runs on the committed evidence, then on tampered copies of it."""

import copy
import json
from pathlib import Path

import pytest

from fabchem import ipa_water as w
from fabchem import verify as v
from fabchem.scenario import frozen

ROOT = Path(__file__).resolve().parents[2]
RESULTS = json.loads((ROOT / "evidence" / "c2-baseline.json").read_text())["results"]
KEYS = ["marzal1996_100kpa", "barbieri2024"]


def failed(result):
    return {c["name"] for c in v.verify(result, frozen())["checks"] if not c["passed"]}


@pytest.mark.parametrize("key", KEYS)
def test_committed_baseline_reverifies(key):
    assert failed(RESULTS[key]) == set()


def _duty(name, factor):
    def f(r):
        r["duties_kW"][name] *= factor

    return f


def _stream(name, comp, factor):
    def f(r):
        r["streams"][name]["kg_h"][comp] *= factor

    return f


def _stage(i, key, factor):
    def f(r):
        r["column"]["stages"][i][key] *= factor

    return f


def _residue_in_distillate(r):
    r["streams"]["distillate"]["kg_h"]["nonvolatile"] = 1.0


def _above_azeotrope(r):
    r["column"]["stages"][0]["y"] = {"ipa": 0.70, "water": 0.30}


def _negative_vapor(r):
    r["column"]["stages"][3]["vapor_kmol_h"] *= -1


@pytest.mark.parametrize(
    ("tamper", "expected"),
    [
        (_duty("reboiler", 1 + 1e-5), "balance:distillation"),
        (_duty("condenser", 1 + 1e-5), "balance:column_stages"),
        (_duty("preheater", 1 + 1e-5), "balance:preheater"),
        (_duty("dehydrator_interstage_heat", 1 + 1e-5), "balance:dehydrator"),
        (_duty("permeate_condenser", 1 + 1e-5), "balance:permeate_condenser"),
        (_stream("product", "ipa", 1 + 1e-5), "balance:overall"),
        (_stream("bottoms", "ipa", 1 + 1e-3), "balance:distillation"),
        (_stream("dehydrator_feed", "water", 1 + 1e-5), "balance:dehydrator_feed_heater"),
        (_stream("feed", "nonvolatile", 1.01), "streams_match_profile_and_scenario"),
        (_stage(5, "T_K", 1 + 1e-6), "vle"),
        (_stage(5, "liquid_kmol_h", 1 + 1e-5), "balance:column_stages"),
        (_residue_in_distillate, "nonvolatile_only_in_bottoms"),
        (_above_azeotrope, "below_model_azeotrope"),
        (_negative_vapor, "stages_two_phase"),
    ],
)
def test_tampered_result_is_rejected(tamper, expected):
    r = copy.deepcopy(RESULTS["marzal1996_100kpa"])
    tamper(r)
    assert expected in failed(r)


def test_wrong_parameter_set_is_rejected():
    r = copy.deepcopy(RESULTS["marzal1996_100kpa"])
    r["scenario"]["nrtl_set"] = "barbieri2024"
    assert "vle" in failed(r)


@pytest.mark.parametrize("key", [*KEYS, "marzal1996_60kpa"])
@pytest.mark.parametrize("x", [0.002, 0.17, 0.5, 0.66])
def test_verifier_vle_agrees_with_c1_reference(key, x):
    T, y = w.bubble(x, 101325.0, w.NRTL_SETS[key])
    assert v.bubble_T(x, 101325.0, key) == pytest.approx(T, abs=1e-8)
    assert x * v.k_values(x, T, 101325.0, key)[0] == pytest.approx(y, abs=1e-10)


def test_azeotrope_near_literature():
    for key in KEYS:
        az = v.azeotrope(101325.0, key)
        # memo section 3: 87.4-87.7 wt%, 80.3-80.4 C; two-set spread is a C1 finding
        assert 86.5 < 100 * az["wt_ipa"] < 88.5
        assert 353.0 < az["T_K"] < 353.6
