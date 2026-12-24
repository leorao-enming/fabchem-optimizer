"""Cost model: hand calculation, published plant, sanity directions, dimensions (ADR 0005)."""

import math

import pytest

from fabchem import tea

Q = {
    "feed_kg_h": 1000.0,
    "distillate_kg_h": 587.0,
    "overhead_vapor_kg_h": 980.29,
    "stages": 10.0,
    "area_m2": 10.695,
    "permeate_kg_h": 87.0,
    "waste_kg_h": 87.0,
    "ipa_lost_kg_h": 2.0,
    "heating_kW": 417.2,
    "cooling_water_kW": 251.6,
    "chilling_kW": 64.0,
}


def cost(q=None, **values):
    return tea.annual_cost({**Q, **(q or {})}, tea.base_values(values))


def test_hand_calculation():
    """Worked by hand from configs/cost_basis.json for the quantities above, five digits kept.

    Column: (70,088 + 24.029 x 980.29) x 1 = 93,643; installed x 4 = 374,573.
    Preheater 9,900 x (1000/587)^0.68 = 14,223; x 3.5 = 49,780.
    Pump 6,200 x 4 = 24,800.  Heater 9,900 x 3.5 = 34,650, twice = 69,300.
    Condenser 10,900 x 3.5 = 38,150.  Modules 21,124 x 10.695 x 2 = 451,842.
    Leak: P = 15.001 torr, ln P = 2.7081, factor 0.10922, V = 11.330 ft3, V^0.66 = 4.963,
    W = 5.5421 lb/h = 2.5139 kg/h; / 2 kPa = 1.2569; pump 60,600 x (1.2569/18.5)^0.75 = 8,064;
    x 1.7 = 13,709.  Chiller 17,655 x (64/42)^0.6 = 22,730; x 1.6 = 36,368.
    To plant cost x 1.3 x 1.4 = 1.82.
    Annuities at 4.8 %: 25 yr 0.069537, 20 yr 0.078887, 5 yr 0.22970.
    """
    ordinary = 374_573 + 49_780 + 24_800 + 69_300 + 38_150 + 13_709
    modules, chiller = 451_842, 36_368
    annuity = 0.354 * 0.22970 + 0.646 * 0.069537
    capital = 1.82 * (ordinary * 0.069537 + chiller * 0.078887 + modules * annuity)
    steam = 417.2 * 3600 * 8000 / 2031.7 / 1000 * 35  # kW -> kJ/h -> kg/yr -> t/yr -> EUR
    power = (64 / 3.4 + 3.974 * (5.5421 / 15.001) ** 0.963) * 8 * 60  # kW x 8 MWh/kW x EUR/MWh
    water = 251.6 * 3.6 * 8000 / 41.8 * 0.32  # kW -> MJ/h -> m3/yr -> EUR
    waste = 0.087 * 8000 * 3.2
    operating = steam + power + water + waste + 120_000
    operating += 0.04 * 1.82 * (ordinary + modules + chiller)
    c = cost()
    assert c["capital_EUR_yr"] == pytest.approx(capital, rel=1e-4)
    assert c["operating_EUR_yr"] == pytest.approx(operating, rel=1e-4)
    assert c["ipa_loss_EUR_yr"] == pytest.approx(0.002 * 8000 * 1730)


def test_published_capital_of_the_unused_cases():
    """Khan et al. 2025: membrane share inferred from D-PV only; D-PV-D and PV follow."""
    v = tea.base_values()
    long, chill, short = (tea.capital_recovery(v["wacc"], n) for n in (25, 20, 5))
    share = v["membrane_share"]
    # equipment cost in kEUR from Tables S6-S8: (ordinary installed, chiller, modules)
    cases = {
        175.221: ((92.9 + 6.2) * 4 + (9.9 + 9.9 + 10.9) * 3.5 + 8.055 * 1.7, 22.702, 227.466),
        263.075: (
            (100.7 + 293.3 + 6.0) * 4 + (11.3 + 11.2 + 11.6) * 3.5 + 7.767 * 1.7,
            22.649,
            83.986,
        ),
        223.530: (6.0 * 4 + (9.9 + 12.5 + 16.6) * 3.5 + 8.331 * 1.7, 65.101, 405.884),
    }
    for published, (ordinary, chiller, modules) in cases.items():
        got = 1.82 * (
            ordinary * long
            + chiller * 1.6 * chill
            + modules * 2 * (share * short + (1 - share) * long)
        )
        assert got == pytest.approx(published, rel=2e-4)


def test_electricity_and_vacuum_pump_match_the_source():
    assert cost()["utilities"]["electricity_MWh_yr"] == pytest.approx(164, rel=0.02)
    leak, torr = tea.vacuum_pump(10.695)
    assert leak / (torr * 101.325 / 760) == pytest.approx(1.3, rel=0.05)


def test_zero_prices_remove_exactly_their_items():
    free = cost(
        steam_price=0.0, electricity_price=0.0, cooling_water_price=0.0, waste_price=0.0, labor=0.0
    )
    left = {k for k, x in free["operating_items"].items() if x != 0.0}
    assert left == {"insurance_maintenance"}
    assert free["capital_EUR_yr"] == cost()["capital_EUR_yr"]
    assert cost(ipa_price=0.0)["tac_with_loss_EUR_yr"] == cost()["tac_EUR_yr"]


@pytest.mark.parametrize(
    ("price", "item"),
    [
        ("steam_price", "steam"),
        ("electricity_price", "electricity"),
        ("cooling_water_price", "cooling_water"),
        ("waste_price", "waste"),
        ("labor", "labor"),
    ],
)
def test_doubling_a_price_doubles_only_its_item(price, item):
    a, b = cost(), cost(**{price: 2 * tea.base_values()[price]})
    assert b["operating_items"][item] == pytest.approx(2 * a["operating_items"][item])
    assert b["tac_EUR_yr"] - a["tac_EUR_yr"] == pytest.approx(a["operating_items"][item])


def test_zero_flows_cost_nothing_variable():
    z = cost(
        dict.fromkeys(
            (
                "feed_kg_h",
                "distillate_kg_h",
                "overhead_vapor_kg_h",
                "area_m2",
                "permeate_kg_h",
                "waste_kg_h",
                "ipa_lost_kg_h",
                "heating_kW",
                "cooling_water_kW",
                "chilling_kW",
            ),
            0.0,
        )
    )
    for k in ("steam", "cooling_water", "waste"):
        assert z["operating_items"][k] == 0.0
    assert z["ipa_loss_EUR_yr"] == 0.0
    assert z["capital_items"]["membrane_modules"] == 0.0
    assert z["capital_items"]["column"] > 0  # the fitted fixed part of a column stays


@pytest.mark.parametrize(
    ("name", "factor"),
    [("wacc", 1.5), ("capex_factor", 1.5), ("membrane_life", 0.5), ("flux_factor", 0.7)],
)
def test_worse_assumptions_cost_more(name, factor):
    worse = cost(**{name: factor * tea.base_values()[name]})
    assert worse["tac_with_loss_EUR_yr"] > cost()["tac_with_loss_EUR_yr"]


def test_units_scale_with_operating_hours():
    a, b = cost(), cost(operating_hours=4000.0)
    for k in ("steam", "electricity", "cooling_water", "waste"):
        assert b["operating_items"][k] == pytest.approx(a["operating_items"][k] / 2)
    for k in ("labor", "insurance_maintenance"):
        assert b["operating_items"][k] == a["operating_items"][k]


def test_every_value_has_a_source_and_distributions_contain_the_base_value():
    b = tea.cost_basis()
    assert all(v["source"] and v["unit"] for v in b["values"].values())
    for name, d in b["distributions"].items():
        if name == "note":
            continue
        lo, hi = (d.get("tri") or d["uniform"])[0], (d.get("tri") or d["uniform"])[-1]
        base = b["values"][name]["value"]
        assert lo < base < hi and d["basis"]
        if "tri" in d:
            assert d["tri"][1] == base


def test_capital_recovery_is_an_annuity():
    r = tea.capital_recovery(0.048, 25)
    assert math.fsum(r / 1.048**t for t in range(1, 26)) == pytest.approx(1.0)
