# Resume bullets

Candidates; use two or three. Change them only together with the numbers.

- Built an equation-oriented distillation and membrane flowsheet for isopropanol recovery using IDAES, Pyomo and IPOPT, validated
  against a published Aspen Plus case (steam, electricity and cooling water within 5 %), simulating 99.5 wt% product at 99.5 % recovery.
- Optimized the simulated operating point from 8 starting points using a cost model with 2024 prices, checked by an independent
  verifier, showing 2.3 % lower annual cost than the 85 wt% distillate baseline at equal feed and tray count.
- Quantified cost uncertainty using 5,000 Monte Carlo draws over 13 cost parameters, showing that the optimized design stays cheaper on
  equal assumptions although the two cost distributions overlap by 92 %.

| Number | Source |
|---|---|
| within 5 % | `evidence/c3-literature.json`: steam, electricity, cooling water |
| 99.5 wt%, 99.5 % recovery | `cases/validated-baseline/manifest.json`: `product_ipa_wt_pct`, `overall_ipa_recovery_pct` |
| 8 starts | `cases/baseline-vs-optimized/manifest.json`: `n_starts` (7 reached the optimum: `verified_starts`) |
| 2.3 % | same file: `saving_pct` |
| 5,000 draws, 92 % | same file: `monte_carlo.n_samples`, `mc_overlap` |
| 13 parameters | `configs/cost_basis.json`: `distributions` |
