"""Dashboard end to end with IPOPT."""

import json
from pathlib import Path

import pytest
from pyomo.environ import SolverFactory
from streamlit.testing.v1 import AppTest

idaes = pytest.importorskip("idaes")
pytestmark = pytest.mark.skipif(
    not SolverFactory("ipopt").available(exception_flag=False), reason="IPOPT not installed"
)
ROOT = Path(__file__).resolve().parents[2]


def start(page):
    at = AppTest.from_file(str(ROOT / "app" / "main.py"), default_timeout=120).run()
    return at.sidebar.radio(key="page").set_value(page).run()


def test_default_run_shows_the_frozen_baseline():
    at = start("Simulate")
    at.button[0].click().run()
    assert not at.exception and at.success
    path = ROOT / "cases" / "validated-baseline" / "manifest.json"
    k = json.loads(path.read_text(encoding="utf-8"))["kpis"]
    assert at.metric[0].value == f"{k['total_heating_kW']:,.0f} kW"
    assert at.metric[3].value == f"{k['tac_with_loss_EUR_yr']:,.0f} €"


def test_default_optimization_shows_the_frozen_optimum():
    at = start("Optimize")
    at.button[0].click().run()
    assert not at.exception and at.success
    path = ROOT / "cases" / "baseline-vs-optimized" / "manifest.json"
    k = json.loads(path.read_text(encoding="utf-8"))["kpis"]
    assert at.metric[3].value == f"{k['optimized_tac_with_loss_EUR_yr']:,.0f} €"


def test_impossible_distillate_is_a_solver_failure():
    at = start("Simulate")
    at.number_input(key="s_xd").set_value(90.0)
    at.button[0].click().run()
    assert not at.exception
    assert "no solution" in at.error[0].value
