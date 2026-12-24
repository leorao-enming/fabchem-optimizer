# C2 gate evidence: baseline IPA/water flowsheet

**Status: evidence complete, awaiting Leo's acceptance (证据齐备，待 Leo 验收).** This page does not pass the gate.

Every number between `c2:` markers is written by `scripts/c2_report.py` from `evidence/c2-*.json`;
a unit test fails if they differ. Rebuild with `make evidence-c2` (needs IPOPT).

<!-- c2:provenance -->
<!-- /c2:provenance -->

## What was frozen first

Commit `dd44052` fixed tolerances, normalizations, the 30 scenarios with predicted outcomes, parameter
applicability, and ADR 0002/0003, before any flowsheet code existed. File: `configs/c2/frozen.json`,
unchanged since.

## What is modelled

feed -> preheater (to saturated liquid) -> 20 equilibrium trays + reboiler + total condenser ->
distillate -> heater (130 C) -> **reduced-order dehydration** -> product and permeate.

- Interface: `fabchem.flowsheet.simulate(Scenario) -> RunResult`.
- Column: equation-oriented, one C1 property block per stage (ADR 0002).
- Dehydration: a split block with literature pervaporation data. **It is a reduced-order model,
  not a rigorous adsorption or membrane design** (ADR 0003).
- Residue: tracked in every stream, all of it leaves with the bottoms, no VLE effect (ADR 0002).

## Baseline stream table (Marzal 1996, 100 kPa set; 1 atm)

<!-- c2:streams -->
<!-- /c2:streams -->

Duties:

<!-- c2:duties -->
<!-- /c2:duties -->

## Balance residuals (limit 1e-6)

Computed by `fabchem.verify` from the result's plain numbers. It uses no Pyomo or solver state and
has its own NRTL, vapor-pressure and enthalpy code. It shares with the model only published
constants. Unit tests tamper with a good result in 14 ways, and also swap the parameter set; each
change is rejected.

Marzal 1996:

<!-- c2:residuals -->
<!-- /c2:residuals -->

Barbieri 2024:

<!-- c2:residuals-barbieri -->
<!-- /c2:residuals-barbieri -->

The residuals are near machine precision because the balances are equations of the model and
Newton's method converged fully. They show closure, not that the physical model is accurate.

The verifier also checks phase equilibrium on each stage, two-phase flow on each stage, agreement of
streams with scenario and stage profile, specifications, and the azeotrope limit:

<!-- c2:azeotrope -->
<!-- /c2:azeotrope -->

## Cold starts

Each start is a new Python process that receives only the scenario.

<!-- c2:cold -->
<!-- /c2:cold -->

The runs are deterministic on one machine, so a spread of zero is expected. This shows
reproducibility, not robustness; the scenarios and the distorted-start test address robustness.

## Two parameter sets

**Design mode** (distillate and bottoms compositions specified). Purity and recovery are equal by
specification, so the parameter effect appears in reflux and energy:

<!-- c2:design -->
<!-- /c2:design -->

**Rating mode** (both sets at the reflux ratio and distillate flow of the Marzal design run). Here
distillate purity and recovery are free to differ. Product purity stays 99.5 wt% because the
reduced-order unit removes whatever water is needed:

<!-- c2:rating -->
<!-- /c2:rating -->

Applicability against the data each set was fitted to:

<!-- c2:applicability -->
<!-- /c2:applicability -->

At 1 atm **both** sets are extrapolated in pressure: Marzal by 1.325 kPa, Barbieri by 21.325 kPa.
The differences above are a spread between two published fits, not a confidence interval.

## Scenarios

<!-- c2:scenario-summary -->
<!-- /c2:scenario-summary -->

<!-- c2:scenarios -->
<!-- /c2:scenarios -->

### Outcomes that were not predicted

`distillate_80`, `distillate_75` and `distillate_68_too_wet` were predicted to solve (the last one then to
be rejected by the dehydration unit). They are infeasible, and they are left in as failures. The
prediction was wrong, not the solver: with bottoms fixed at 0.2 wt% IPA, 20 trays give a richer distillate than the target
even at the lowest allowed reflux. The check below runs the column at both reflux bounds with the
distillate flow that the balance dictates (added after seeing the failures; it changes no status):

<!-- c2:diagnosis -->
<!-- /c2:diagnosis -->

## Known limits and open items

- **Optimal but rejected.** In the check above, two runs at reflux 50 end as IPOPT `optimal` and are
  rejected by the verifier. IPA in the bottoms is about 1e-11 mole fraction there, below the solver's absolute tolerance of
  1e-10, so the relative IPA balance fails. Those runs are outside the frozen list. The tolerance was not changed.
- The baseline distillate sits on the edge of the dehydration data (15 wt% water). Anything drier
  has no source data and is returned as `dehydrator_out_of_range`.
- `open`: tray count and feed tray have no source (design assumption, tested at 12 and 40 trays); residue identity;
  heat of mixing; pump, vacuum and chiller power; tray efficiency and pressure drop.
- IPA permeate loss follows the source's assumed IPA flux, not a direct measurement (ADR 0003).
- Evidence was generated on macOS. The Linux reference runtime was not run for C2.
- No optimization, TEA, Monte Carlo or DWSIM comparison: out of scope for C2.
