# ADR 0002: C2 column model, enthalpy basis and non-volatile residue

- **Status:** accepted for C2 (written before any flowsheet result)
- **Date:** 2026-12-24
- **Gate:** C2

## Context

C2 needs a baseline flowsheet with closed balances. Three choices are open: how to model the
column (ADR 0001 Findings 3, 4 and 7 make IDAES defaults unsafe near the azeotrope), where the
enthalpies come from (C1 has none), and how to treat the 2 wt% non-volatile residue (memo
sections 1 and 6 left this to C2).

## Decision

**Column.** Equilibrium-stage (MESH) model: 20 adiabatic trays, an equilibrium reboiler and a
total condenser, isobaric. Each tray and the reboiler is one IDAES state block of the C1
property package (`fabchem.nrtl_tdep`); this project writes the inter-stage balances. Because a
stage is two-phase by definition, the smoothed bubble/dew switching equations are replaced on
these blocks by `T_equilibrium == T`, which removes the smoothing error of ADR 0001 Finding 4.
Two-phase status is then a claim to be checked: the independent verification requires positive
liquid and vapor flow and phase equilibrium on every stage.

**Specification.** Distillate 85 wt% IPA and bottoms 0.2 wt% IPA (non-volatile-free basis), the
column-1 stream table of a published IPA distillation-pervaporation process at the same 1000 kg/h
scale (Khan et al. 2025, Table 2; its feed is 50/50 wt%, ours is 40/58/2). Reflux ratio is an
outcome. A second mode fixes reflux ratio and distillate flow.

**Enthalpy.** Zero = pure liquids at 298.15 K. No excess enthalpy, no pressure effect.

| quantity | value | source |
|---|---|---|
| water h_liq, h_vap | quadratic through the saturated-table values at 283.15, 343.15, 403.15 K: liquid 0.757024 / 5.27965 / 9.84325, vapor 45.3842 / 47.3098 / 49.0030 kJ/mol | NIST Chemistry WebBook SRD 69, saturation properties of water |
| IPA dHvap(T) | 53.38 exp(0.708 Tr)(1-Tr)^0.6538 kJ/mol, Tc 508.3 K, 298-380 K | Majer & Svoboda 1985, via NIST WebBook |
| IPA ideal-gas Cp | linear, 89.32 J/mol/K at 298.15 K to 112.15 at 400 K | TRC 1997, via NIST WebBook |
| IPA h_liq(T) | h_vap(T) - dHvap(T) | derived from the two rows above |

**Non-volatile residue: bounded separator assumption with explicit mass tracking.** It appears
in every stream table (kg/h). 100 % of it leaves with the bottoms, which is its definition in memo
section 1. It does not enter the VLE equations. Its heat capacity is set to that of liquid water
at 298.15 K, 75.3326 J/mol/K (NIST) = 4.1816 kJ/kg/K.

## Alternatives considered

- **IDAES `TrayColumn`** - each tray has two or three extra inlet state blocks sitting exactly on
  the bubble or dew point, where the smooth flash is least accurate, and it relies on
  `initialize()`, which ADR 0001 showed to be unreliable here.
- **Non-volatile as a pseudo-component in the property package** - needs a molar mass, an
  activity model and a heat capacity. The residue's identity is unknown, so all three would be
  invented numbers.
- **Shortcut (Fenske-Underwood) column** - invalid near a tangent pinch / azeotrope.

## Consequences and limits

- The heat-capacity choice is an upper bound for ordinary dissolved solids and organics. At 20 kg/h heated
  from 298 to 373 K it is worth about 1.7 kW.
- Neglecting the residue in VLE omits a boiling-point elevation. `open`: residue identity, hence
  its size. For scale only: 20 kg/h of fully dissociated NaCl in the bottoms water would be
  about 0.6 K.
- Neglected heat of mixing: `open`, not quantified in C2.
- 20 trays with the feed on tray 15 from the top are **design assumptions without a source**. The
  source paper puts its stage counts in a supplement (Table S9) that was not read. Scenarios with 12 and
  40 trays test the effect. Tray efficiency, pressure drop and hydraulics are not modelled. Pump work is neglected.
- Above 380 K the IPA dHvap correlation is extrapolated (dehydrator only, 403.15 K); results
  carry a warning.

## Note added after the runs (2026-12-24; decision unchanged)

The derived IPA liquid heat capacity is close to measurements below 354 K but too high near
403 K, so dehydrator feed heating is overestimated by about 2 % of total heating at most. The size is
computed in `evidence/c2-baseline.json` (`ipa_cp_check`) and shown in `docs/c2-gate-evidence.md`.
C3 should replace it with a sourced liquid heat capacity up to 403 K before costing energy.
**Done in ADR 0004**, which replaces the last two IPA rows of the enthalpy table.

## Rollback trigger

If any stage fails the two-phase check, or balances cannot be closed below 1e-6 without changing
the frozen tolerances, this formulation is rejected. The next option is the reduced-stage model
of the Overview risk table.
