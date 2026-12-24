"""The committed cases: valid manifests, current inputs, conclusions backed by the numbers."""

import csv
import json
import re
import sys
from pathlib import Path

import jsonschema
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from reproduce_cases import CASES, config_hash  # noqa: E402

from fabchem import tea, verify  # noqa: E402
from fabchem.scenario import frozen, frozen_c3  # noqa: E402


def load(case, name):
    return json.loads((ROOT / "cases" / case / name).read_text(encoding="utf-8"))


@pytest.mark.parametrize("case", CASES)
def test_manifest_is_valid_and_current(case):
    schema = json.loads((ROOT / "evidence" / "case-manifest.schema.json").read_text("utf-8"))
    m = load(case, "manifest.json")
    jsonschema.validate(m, schema)
    assert m["config_hash"] == config_hash(case)
    assert not [w for w in m["warnings"] if "uncommitted" in w]


@pytest.mark.parametrize("case", CASES)
def test_conclusion_has_three_to_seven_sentences_and_figures_exist(case):
    text = (ROOT / "cases" / case / "README.md").read_text(encoding="utf-8")
    conclusion = text.split("## Conclusion")[1].split("## Figures")[0]
    assert 3 <= len(re.findall(r"[.](?=\s)", conclusion)) <= 7
    for name in re.findall(r"!\[(.+?)\]", text):
        assert (ROOT / "cases" / case / "figures" / name).stat().st_size > 5000


def test_stored_designs_verify_again():
    runs = list(load("validated-baseline", "results.json")["runs"].values())
    for o in load("baseline-vs-optimized", "results.json")["optimizations"].values():
        runs += [o["baseline"], o["optimum"]]
    for r in runs:
        assert verify.verify(r, frozen(), frozen_c3(), tea.cost_basis())["passed"]


def test_every_configured_stress_point_is_reported():
    cfg = json.loads((ROOT / "configs" / "cases" / "stress-scenarios.json").read_text("utf-8"))
    r = load("stress-scenarios", "results.json")
    assert len(r["sweeps"]) == sum(len(s["values"]) for s in cfg["sweeps"].values())
    m = cfg["feasibility_map"]
    assert len(r["feasibility_map"]) == len(m["feed_ipa_wt"]) * len(m["distillate_ipa_wt"])
    for p in r["feasibility_map"]:
        if p["distillate_ipa_wt"] >= 0.88:
            assert p["status"] != "success"
    for p in r["sweeps"]:
        if p["sweep"] == "product_ipa_wt" and p["x"] > 0.995:
            assert p["optimized_status"] == "dehydrator_out_of_range"
    with (ROOT / "cases" / "stress-scenarios" / "results.csv").open(encoding="utf-8") as f:
        assert len(list(csv.DictReader(f))) == len(r["sweeps"])


def test_reoptimizing_never_costs_more():
    for p in load("stress-scenarios", "results.json")["sweeps"]:
        if p["kept_status"] == p["optimized_status"] == "success":
            assert p["optimized_tac_with_loss_EUR_yr"] <= p["kept_tac_with_loss_EUR_yr"] * (
                1 + 1e-9
            )
