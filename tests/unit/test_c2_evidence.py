"""The committed evidence, the frozen configuration and the documents must agree."""

import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path

import pytest

from fabchem.scenario import FROZEN_PATH, frozen

ROOT = Path(__file__).resolve().parents[2]
NAMES = ("baseline", "cold-starts", "scenarios", "scenario-results", "parameter-comparison")


def load(name):
    return json.loads((ROOT / "evidence" / f"c2-{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", NAMES)
def test_evidence_was_generated_from_the_frozen_config_and_a_clean_tree(name):
    p = load(name)["provenance"]
    assert p["config_hash"] == "sha256:" + hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    assert p["source_tree_clean"]


def test_every_frozen_scenario_is_reported_and_the_summary_is_right():
    s, full = load("scenarios"), load("scenario-results")["results"]
    assert [r["name"] for r in s["scenarios"]] == [x["name"] for x in frozen()["scenarios"]]
    counts = Counter(full[r["name"]]["status"] for r in s["scenarios"])
    assert {k: v for k, v in s["summary"]["outcomes"].items() if v} == dict(counts)
    assert s["summary"]["success_rate"] == pytest.approx(counts["success"] / len(full))


def test_extrapolation_is_labelled():
    comp = load("parameter-comparison")
    for mode in ("design", "rating"):
        for a in comp[mode]["applicability"].values():
            assert a["pressure_extrapolated"] and a["vle_extrapolated"]  # 1 atm, both sets
    inside = load("scenario-results")["results"]["p60_barbieri"]["applicability"]
    assert not inside["pressure_extrapolated"]


def test_documents_match_evidence():
    spec = importlib.util.spec_from_file_location("c2_report", ROOT / "scripts" / "c2_report.py")
    assert spec and spec.loader
    report = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(report)
    assert report.stale() == []
