"""Check the independently reproduced Gate B and two-set thermodynamic sensitivity."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_frozen_gate_b_is_reproduced_and_sensitivity_is_labeled():
    run = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "c1_gate_b_sensitivity.py")],
        check=True,
        capture_output=True,
        text=True,
    )
    result = json.loads(run.stdout)
    gate = result["gate_b"]
    assert gate["n_interior"] == 18
    assert gate["limit_t_K"] == 0.6 and gate["limit_y_ipa"] == 0.03
    assert gate["mad_t_K"] == pytest.approx(0.828, abs=0.001)
    assert gate["mad_y_ipa"] == pytest.approx(0.0385, abs=0.0001)
    assert gate["verdict"] == "FAIL"
    assert gate["independent_agrees"]
    for row, p in zip(result["sensitivity"], (60, 80), strict=True):
        assert row["pressure_kpa"] == p
        assert row["marzal_extrapolation"] == (p == 80)
        assert row["n_grid"] == 99
        assert row["max_abs_delta_T_K"] > 0
        assert row["max_abs_delta_y_ipa"] > 0
        assert set(row["azeotropes"]) == {"barbieri2024", "marzal1996_60kpa"}
        assert all(0.4 < az["x_ipa"] < 0.95 for az in row["azeotropes"].values())
