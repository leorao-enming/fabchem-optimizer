# Question cards

**1. Why this problem?**
It needs thermodynamics, separation, optimization and cost, and it has a hard physical limit, the azeotrope, that a wrong model
would violate. Isopropanol is also a standard cleaning solvent in chip factories.

**2. What are the main assumptions?**
Equilibrium trays, ideal vapor, NRTL liquid, constant pressure, 20 trays, a residue that never evaporates, a membrane at 130 °C and
20 mbar with a fitted flux law. Costs follow one paper from 2025. See report section 4 and `docs/adr/`.

**3. What was the hardest technical problem?**
Trusting the solver. IPOPT sometimes returned "optimal" with a wrong flash result, and the library's own initialization failed in 45 of 140
test states. I start every column from an independent calculation and check the result with separate code
(`src/fabchem/nrtl_start.py`, `verify.py`).

**4. How did you validate it?**
Four layers: vapor-liquid data from other laboratories, balance checks, a hand calculation plus published costs that were not used for
calibration, and a published Aspen Plus case. Limits were committed before the results.

**5. What failed?**
One vapor-liquid check (0.83 K against a limit of 0.6 K). Two laboratories disagree at 60 kPa. I did not change the limit. Also, 7 of 30
baseline scenarios do not solve, one of eight optimizer starts did not converge, and three of my predictions were wrong.

**6. What alternatives did you consider?**
Extractive or azeotropic distillation: a third chemical and, in the source I used, higher cost. Pressure-swing distillation: not modelled.
A black-box optimizer around the simulation: simpler, but it does not show which limits are active (ADR 0005).

**7. Does it scale?**
The model solves in under a second, an optimization with eight starts in about five. More components would need more parameters and more
data, not more computing power. The cost correlations are only meant for about this plant size.

**8. What are the limits of the thermodynamic data?**
The sets were fitted at 100 kPa and at 60-80 kPa, and I use them at 101.3 kPa. That is a small extrapolation, checked with a third
laboratory's data. Switching the set changes heating by 3.2 percent.

**9. How far can I trust the cost?**
As a screening estimate: 519 to 778 thousand euros a year with 90 percent of the draws inside. Membrane life and capital cost matter
most. The difference between two designs is much firmer than either number.

**10. What would production use need?**
Real feed analysis, vendor quotes, tray efficiency, pressure drop, control, safety, and membrane ageing. The software parts, frozen
inputs, automatic checks and traceable results, could stay.

**11. What would real industrial data change?**
Probably the membrane part first: flux, life and fouling. The feed would contain other solvents, which can change the azeotrope. I
would rerun the vapor-liquid checks before anything else.

**12. What is next?**
Shorten the column, because 12 trays look cheaper than 20. Then an independent flowsheet in DWSIM, which I postponed, and membrane data at
other temperatures.
