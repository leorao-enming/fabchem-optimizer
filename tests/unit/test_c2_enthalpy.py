"""Enthalpy model against tabulated values that were not used to build it (ADR 0002)."""

import math

import pytest

from fabchem import verify
from fabchem.enthalpy import CP_NONVOLATILE, h_liq, h_vap

# NIST WebBook saturated water, kJ/mol: T, h_liq, h_vap (rows that are not nodes of the fit)
NIST_WATER = [
    (298.15, 1.88853, 45.8760),
    (323.15, 3.77135, 46.6828),
    (353.15, 6.03534, 47.6146),
    (373.15, 7.55139, 48.2011),
    (388.15, 8.69405, 48.6156),
]


@pytest.mark.parametrize(("T", "liq", "vap"), NIST_WATER)
def test_water_matches_nist_table(T, liq, vap):
    zero = 1.88853
    assert h_liq("water", T, math.exp) / 1e3 == pytest.approx(liq - zero, abs=0.01)
    assert h_vap("water", T, math.exp) / 1e3 == pytest.approx(vap - zero, abs=0.02)


def test_ipa_heat_of_vaporization_matches_tabulated_boiling_point_value():
    # NIST WebBook / Majer & Svoboda 1985: 39.85 kJ/mol at 355.4 K. The same authors' published
    # correlation, used as printed, gives 39.93 (0.2 % high), so this checks to 0.5 %.
    dh = h_vap("ipa", 355.4, math.exp) - h_liq("ipa", 355.4, math.exp)
    assert dh / 1e3 == pytest.approx(39.85, rel=0.005)


def test_ipa_liquid_heat_capacity_is_near_measured_values():
    # mean 294-354 K, Swietoslawski & Zielenkiewicz 1958: 180.3 J/mol/K. One of the points in the
    # evaluation behind the recommended values, so this checks the transcription, not the data.
    cp = (h_liq("ipa", 354.15, math.exp) - h_liq("ipa", 294.15, math.exp)) / 60
    assert cp == pytest.approx(180.3, rel=0.02)


def _recommended_cp(T):
    """Zabransky et al., saturation heat capacity of 2-propanol (docs/c3-data-sources.md)."""
    a = (
        (112.291, -104.539, 35.3482, -3.62854)
        if T <= 360
        else (-126.606, 94.5415, -19.9519, 1.49184)
    )
    return 8.31451 * sum(k * (T / 100) ** i for i, k in enumerate(a))


@pytest.mark.parametrize("T", range(281, 405, 4))
def test_ipa_liquid_heat_capacity_follows_recommended_values(T):
    cp = (h_liq("ipa", T + 0.5, math.exp) - h_liq("ipa", T - 0.5, math.exp)) / 1.0
    assert cp == pytest.approx(_recommended_cp(T), rel=0.004)


@pytest.mark.parametrize("comp", ["ipa", "water"])
@pytest.mark.parametrize("T", [283.15, 298.15, 355.0, 373.0, 403.15])
def test_model_and_verifier_enthalpies_agree(comp, T):
    for phase, f in (("liquid", h_liq), ("vapor", h_vap)):
        assert f(comp, T, math.exp) / 1e3 == pytest.approx(
            verify.molar_enthalpy(comp, phase, T), abs=1e-9
        )


def test_zero_and_residue():
    assert h_liq("ipa", 298.15, math.exp) == pytest.approx(0.0, abs=1e-9)
    assert h_liq("water", 298.15, math.exp) == 0.0
    assert CP_NONVOLATILE / 1e3 == pytest.approx(4.1816, abs=1e-4)
