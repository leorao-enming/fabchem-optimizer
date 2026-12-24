"""Dashboard: page structure and failure messages (no solver needed)."""

import ast
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parents[2] / "app" / "main.py"


@pytest.fixture
def app():
    at = AppTest.from_file(str(APP), default_timeout=60).run()
    assert not at.exception
    return at


def test_four_pages_open_without_error(app):
    pages = app.sidebar.radio(key="page").options
    assert len(pages) == 4
    for page in pages:
        app.sidebar.radio(key="page").set_value(page).run()
        assert not app.exception and not app.error, page


def test_every_case_is_shown(app):
    app.sidebar.radio(key="page").set_value("Cases").run()
    for case in ("validated-baseline", "baseline-vs-optimized", "stress-scenarios"):
        app.radio(key="case").set_value(case).run()
        assert not app.exception and not app.warning


@pytest.mark.parametrize("page", ["Simulate", "Optimize"])
def test_invalid_input_is_explained(app, page):
    app.sidebar.radio(key="page").set_value(page).run()
    app.number_input(key=page[0].lower() + "_feed").set_value(-5.0)
    app.button[0].click().run()
    assert not app.exception
    assert "Invalid input" in app.error[0].value and "feed_kg_h" in app.error[0].value


def test_purity_without_data_is_refused(app):
    app.sidebar.radio(key="page").set_value("Optimize").run()
    app.number_input(key="o_purity").set_value(99.9)
    app.button[0].click().run()
    assert "Outside the membrane data" in app.error[0].value


def test_app_holds_no_model_code():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not {n for n in names if n.startswith(("pyomo", "idaes"))}
    fabchem = {n for n in names if n.startswith("fabchem")}
    assert fabchem == {"fabchem", "fabchem.flowsheet", "fabchem.optimize", "fabchem.scenario"}
