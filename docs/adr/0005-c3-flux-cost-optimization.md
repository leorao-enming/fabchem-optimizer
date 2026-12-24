# ADR 0005: C3 flux law, cost basis and optimization

- **Status:** accepted for C3 (written before any optimization or cost result)
- **Date:** 2026-12-24
- **Gate:** C3; replaces the table of ADR 0003 for `basis="c3"` runs, as that ADR's rollback trigger requires

## Decision

**Dehydration.** Average water flux from a fitted local law, `J = Q5 (w/0.05)^n (x gamma Psat - p_vac)`, integrated
from distillate to product water content. Constant permeance was tried first and misses the source data by -25 to
+69 %. The IPA flux stays at the source's assumed 0.1 kg/m2/h. It is still a **reduced-order model**: one membrane, 130 C, 20 mbar,
no module hydraulics, no ageing. Allowed local water content is 0.5-30 wt%, so product purity above
99.5 wt% is rejected as `dehydrator_out_of_range`.

**Cost.** `configs/cost_basis.json`: every value has a source, every uncertain value a distribution. All in 2024 EUR.
The method is that of Khan et al. 2025. Reconstructing their three pervaporation cases from their own unit costs gives their
annual capital within 0.01 % for the two cases not used to infer the membrane share.

**Optimization.** One equation-oriented NLP: the C2 column with its two composition specifications released, plus
the flux integral and the cost equations. Variables: distillate and bottoms composition, feed subcooling and product
purity. Reflux follows. The result is not trusted: the decisions are passed to a cold-start `simulate`, checked by
`fabchem.verify`, and costed again outside the solver.

**Objective.** Total annualized cost plus the value of lost IPA. Without the second term the cheapest plant is
the one that throws most IPA away, and recovery sits on its lower limit by construction. Cost without that term and
energy are available as other objectives.

## Known weak points

- Two flux parameters rest on five data rows, all at 130 C and 20 mbar.
- Column cost rests on four published packages; its dependence on stage count is nearly unknown (exponent 0.06 to
  0.93). Tray count is therefore scanned, not optimized.
- Column pressure is not a variable. The Marzal set was fitted at 100 kPa only; the Barbieri set allows 60-80 kPa,
  which is scanned.
- Membrane temperature is not a variable. Do Thi et al. 2025 (doi:10.1016/j.rineng.2025.104058) publish activation
  energies, but for another membrane (PERVAP 4100, polymer, 70-90 C). Transferring them to HybSi would be invention.
- DWSIM cross-validation: not possible on this machine (no .NET runtime, no DWSIM). The Overview risk table allows
  moving it to post-v1. The comparison with the published Aspen Plus case (`literature_check`) covers part of its purpose.

## Alternatives considered

- **Equipment correlations in IDAES (Seider et al.)**: made for larger vessels than this one (diameter about 0.4 m).
- **Black-box optimizer around `simulate`**: simpler, but gives no active-constraint information from the model.

## Rollback trigger

If fewer than five starting points give a verified optimum, the NLP is replaced by a scan over `simulate`.
