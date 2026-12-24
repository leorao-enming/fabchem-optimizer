# C3 gate evidence: optimization and screening-level TEA

**Status: accepted by the owner on 2026-12-24, after the Linux and Docker run passed. Accepting it does not close the open items below.** Written by `scripts/c3_report.py` from
`evidence/c3-*.json`; a unit test fails if they differ. Rebuild with `make evidence-c3` (needs IPOPT).

Generated at commit `153baac94869` (source tree clean: yes).
Criteria `configs/c3/frozen.json` `sha256:6689636efae6d65f...` and cost basis `configs/cost_basis.json`
`sha256:651c9f4665bb24ea...` were committed (`261cbc8`) before any optimization or cost result existed.

This is a **screening-level** estimate. The dehydration unit is a **reduced-order model** (ADR 0005).

## Result

Same feed (1000 kg/h, 40 wt% IPA), same 20 trays, same cost basis:

| Quantity | Baseline | Optimized | Change | Baseline (Barbieri) | Optimized (Barbieri) |
| --- | --- | --- | --- | --- | --- |
| Distillate IPA, wt% | 85.00 | 83.72 | -1.28 | 85.00 | 83.90 |
| Bottoms IPA, wt% (residue-free) | 0.200 | 0.050 | -0.150 | 0.200 | 0.050 |
| Reflux ratio | 0.330 | 0.176 | -0.154 | 0.410 | 0.290 |
| Product IPA, wt% | 99.50 | 99.50 | -0.00 | 99.50 | 99.50 |
| Product, kg/h | 400.1 | 400.9 | +0.8 | 400.1 | 400.9 |
| Overall IPA recovery, % | 99.53 | 99.72 | +0.19 | 99.53 | 99.72 |
| Total heating, kW | 293.1 | 285.3 | -7.8 | 302.4 | 297.7 |
| Membrane area, m2 | 8.49 | 8.71 | +0.22 | 8.52 | 8.71 |
| Annualized capital, EUR/yr | 173,212 | 175,166 | +1,953 | 174,259 | 176,046 |
| Operating cost, EUR/yr | 401,655 | 396,274 | -5,381 | 408,841 | 405,733 |
| Value of lost IPA, EUR/yr | 25,879 | 15,532 | -10,347 | 25,932 | 15,546 |
| Cost incl. lost IPA, EUR/yr | 600,746 | 586,972 | -13,775 | 609,032 | 597,325 |
| Separation cost, EUR/t product (excl. lost IPA) | 179.6 | 178.2 | -1.4 | 182.2 | 181.4 |

- Optimization saves **13,775 EUR/yr (2.3 %)**. Of this, 10,347 EUR/yr is less lost IPA
  and 3,428 EUR/yr is lower capital and operating cost.
- Changing one variable at a time on the baseline saves: distillate composition 3,744, bottoms composition
  9,968, feed subcooling 82 EUR/yr.
- Active at the optimum: bottoms_ipa_wt at lower bound 0.0005; feed_subcooling_K at upper bound 30; product_ipa_wt fixed at 0.995 (specification meets data limit).
- The bottoms composition and the subcooling end on bounds that we set, so the optimum depends on those bounds.
- With the Barbieri set the saving is 11,707 EUR/yr (1.9 %) with the same active constraints. Running the
  Marzal optimum with the Barbieri set: `success`, 597,361 EUR/yr. The choice of set moves the cost by
  10,353 EUR/yr, about as much as the optimization itself.

| Constraint | Margin (mass fraction) |
| --- | --- |
| product_purity | -0.0000 |
| ipa_recovery | 0.0072 |
| distillate_water_below_flux_range | 0.1372 |
| product_water_above_flux_range | 0.0000 |
| azeotrope | 0.0347 |

## Starting points

IPOPT `optimal` is only a proposal. A start counts when its decisions pass a cold-start `simulate`, the independent
verifier (including area and cost) and the constraint check, and the two objective values agree within 1e-6.

| Start (distillate, bottoms, subcooling) | Outcome | IPOPT iterations | EUR/yr |
| --- | --- | --- | --- |
| 0.85, 0.0020, 0 K | success | 36 | 586,971.69 |
| 0.82, 0.0020, 0 K | success | 321 | 586,971.69 |
| 0.86, 0.0005, 0 K | success | 23 | 586,971.69 |
| 0.85, 0.0100, 0 K | success | 27 | 586,971.69 |
| 0.82, 0.0100, 15 K | success | 130 | 586,971.69 |
| 0.86, 0.0050, 30 K | success | 20 | 586,971.69 |
| 0.84, 0.0010, 10 K | success | 47 | 586,971.69 |
| 0.83, 0.0180, 5 K | solver_failure: Maximum Number of Iterations Exceeded. | 500 | - |

7 of 8 starts are verified (at least 5 required). Range of the verified optima:
586,971.6943 to 586,971.6943 EUR/yr, so there is no sign of a second local optimum. The failed start is kept.
A scan of 54 points in `tests/validation/test_c3_optimize_solver.py` finds nothing cheaper.

## Other objectives

| Objective | Verified starts | Heating, kW | Cost, EUR/yr | Cost incl. lost IPA | Active |
| --- | --- | --- | --- | --- | --- |
| tac_with_loss | 7/8 | 285.3 | 571,440 | 586,972 | bottoms_ipa_wt at lower bound 0.0005; feed_subcooling_K at upper bound 30; product_ipa_wt fixed at 0.995 (specification meets data limit) |
| tac | 8/8 | 283.2 | 569,164 | 624,524 | feed_subcooling_K at upper bound 30; product_ipa_wt fixed at 0.995 (specification meets data limit); minimum overall IPA recovery |
| energy | 7/8 | 282.6 | 569,584 | 624,944 | feed_subcooling_K at upper bound 30; product_ipa_wt fixed at 0.995 (specification meets data limit); minimum overall IPA recovery |

Without a value on lost IPA the recovery limit becomes active, as ADR 0005 expected.

## Tray count and pressure (re-optimized at every point)

| Trays (feed tray) | Distillate, wt% | Reflux | Heating, kW | Cost incl. lost IPA |
| --- | --- | --- | --- | --- |
| 8 (6) | 83.81 | 0.289 | 298.2 | 571,240 |
| 10 (8) | 84.32 | 0.313 | 296.9 | 575,004 |
| 12 (9) | 83.81 | 0.212 | 289.0 | 569,713 |
| 16 (12) | 83.66 | 0.176 | 285.8 | 578,073 |
| 20 (15) | 83.72 | 0.176 | 285.3 | 586,972 |
| 25 (19) | 83.76 | 0.176 | 284.9 | 597,255 |
| 30 (22) | 83.76 | 0.175 | 284.8 | 606,790 |
| 40 (30) | 83.76 | 0.171 | 284.4 | 623,890 |

**The assumed 20 trays are not the cheapest.** 12 trays cost 17,259 EUR/yr less at nominal prices, more than the
13,775 EUR/yr that the optimization saves. The steps between 8 and 12 trays are uneven because the feed tray is rounded to 3/4 of the
height. The column cost exponent behind this is nearly unknown (0.06 to 0.93). Over that range the 12-tray optimum
is cheaper than the 20-tray optimum in 98 % of the Monte Carlo draws.

| Column pressure, kPa (Barbieri set) | Heating, kW | Cost incl. lost IPA |
| --- | --- | --- |
| 60 | 288.2 | 591,296 |
| 70 | 290.9 | 592,933 |
| 80 | 293.3 | 594,441 |

The Marzal set was fitted at 100 kPa only, so pressure is scanned with the Barbieri set.

## Uncertainty (Monte Carlo, n = 5000, seed 20261224, cost parameters only, fixed designs)

Cost including lost IPA, EUR/yr:

| Design | Nominal | Mean | Median | 5 % | 95 % | EUR/t median (5-95 %) |
| --- | --- | --- | --- | --- | --- | --- |
| baseline | 600,746 | 649,626 | 643,885 | 531,588 | 789,608 | 198 (162-246) |
| optimized | 586,972 | 637,554 | 631,443 | 518,911 | 777,794 | 197 (161-245) |
| optimized_12_trays | 569,713 | 616,061 | 610,534 | 506,688 | 745,888 | 190 (157-235) |

- The two distributions share **92 %** of their area: the uncertainty of the absolute cost is far larger than the saving.
- On the same draw the optimized design is cheaper in 100.0 % of cases; saving 12,152 EUR/yr (5-95 %:
  8,108 to 15,818). So the direction is firm within this model, the absolute cost is not.
- The nominal value sits at the 28th percentile because several ranges reach further up than down.
- Strongest drivers (rank correlation): capex_factor +0.57, module_price +0.41, steam_price +0.35, column_stage_exponent +0.28, membrane_life -0.27.
- Not included: uncertainty of the thermodynamics and of the flowsheet itself.

## Against published numbers

Our model at the operating point of Khan et al. 2025 (Aspen Plus, other NRTL parameters; 50 wt% feed, 8 trays):

| Quantity | Published (Aspen Plus) | This model | Difference | Tolerance | Result |
| --- | --- | --- | --- | --- | --- |
| distillate_ipa_wt_pct | 85 | 85.0 | +0.1 % | 1 % | within |
| steam_t_yr | 5,914 | 5,666.4 | -4.2 % | 10 % | within |
| electricity_MWh_yr | 164 | 160.5 | -2.2 % | 10 % | within |
| cooling_water_m3_yr | 173,323 | 171,483.7 | -1.1 % | 10 % | within |
| membrane_area_m2 | 11 | 10.6 | -3.6 % | 10 % | within |
| capital_EUR_yr | 175,221 | 173,979.5 | -0.7 % | 10 % | within |
| operating_EUR_yr | 474,710 | 468,730.8 | -1.3 % | 10 % | within |
| lcos_EUR_t | 162 | 160.5 | -0.9 % | 10 % | within |

All eight are within the tolerance frozen beforehand. The steam, electricity and cooling-water figures are the independent part.
Membrane data, prices and equipment costs come from the same paper, so area and cost agree partly by construction.

| Published process | EUR/t as published | EUR/t, 2024 | Scope | Source |
| --- | --- | --- | --- | --- |
| distillation + HybSi pervaporation | 162 | 162 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| stand-alone HybSi pervaporation | 173 | 173 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| distillation + pervaporation + distillation | 274 | 274 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| azeotropic distillation (benzene) | 279 | 279 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| distillation + ceramic pervaporation | 66 | 119 | no labor, insurance or offsites (per Khan et al.) | Van Hoof et al. 2004, as quoted by Do Thi et al. 2025 |
| azeotropic distillation | 130 | 234 | no labor, insurance or offsites (per Khan et al.) | Van Hoof et al. 2004, as quoted by Do Thi et al. 2025 |
| distillation + PERVAP 4100 | 74 | 74 | capital and utilities only; 99.9 wt% IPA; membrane at 2007 prices; not restated | Do Thi et al. 2025, Results Eng. 25, 104058 |
| same + second column, heat integrated | 69 | 69 | capital and utilities only; 99.9 wt% IPA; membrane at 2007 prices; not restated | Do Thi et al. 2025, Results Eng. 25, 104058 |

Our optimum: 178 EUR/t nominal, 197 (5-95 %: 161-245) with uncertainty. It is above the 162 EUR/t of the same process
in Khan et al. because our feed holds 40 instead of 50 wt% IPA: fixed cost such as labor is spread over about 3,200 instead of
about 4,000 t/yr. The lower published figures leave out labor or use 2004-2007 prices, so they are not comparable directly.

## Tests

`tests/unit/test_c3_tea.py`: a hand calculation, published capital of two cases not used for calibration, zero flow, zero price,
price doubling, dimension scaling. `test_c3_flux_and_uncertainty.py`: flux rows, reproducible Monte Carlo, stored results verified
again, tampering rejected. `test_c3_optimize_solver.py`: scan against optimum, direction of price effects.

## Open

- Flux law: two parameters on five rows, 130 C and 20 mbar only; product purity above 99.5 wt% is refused.
- Column cost and its dependence on tray count rest on four published packages.
- Tray count is scanned, not optimized; the feed tray is not optimized.
- DWSIM cross-check moved to post-v1 (allowed by the Overview risk table; no .NET or DWSIM here).
- Heat of mixing, residue identity: as in C2.
- Committed numbers come from macOS. Linux and the container reproduced them (GitHub Actions run 51530463645), except solver counts that are reported only (ADR 0006).
