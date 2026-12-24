# Recovering 99.5 wt% isopropanol from a wet solvent stream

*Technical report of fabchem-optimizer 1.0.0rc1. Screening-level process model, optimization and cost estimate. All results are simulated; nothing here was compared with a real plant.*

## 1. Executive summary

A cleaning step leaves 1000 kg/h of solvent waste with 40 wt% isopropanol (IPA), 58 wt% water and 2 wt% residue. Distillation alone cannot purify it: IPA and water form an azeotrope near 87 wt% IPA. This project models distillation up to just below that point, followed by a membrane that removes the remaining water, and asks which operating point is cheapest.

- **Baseline.** The process makes 400.1 kg/h of 99.5 wt% IPA, recovers 99.53 % of the IPA and needs 293 kW of heat.
- **Optimization.** At equal feed, equipment type and prices, the best operating point costs 13,775 €/yr less (2.3 %). Most of this, 10,347 €/yr, is IPA that no longer leaves with the waste water.
- **Uncertainty.** The absolute cost is uncertain: 519 to 778 k€/yr (5-95 %). The cost distributions of the two designs overlap by 92 %. On equal assumptions, the optimized design was cheaper in all 5,000 random draws.
- **Check against literature.** At the operating point of a published Aspen Plus study, steam, electricity and cooling water agree within 5 %.
- **Main limits.** One of four vapor-liquid checks failed and is reported as failed. The membrane model rests on five published data rows. The assumed 20 trays are probably too many: 12 trays look cheaper by more than the optimization saves.

## 2. Problem

Semiconductor and other precision cleaning use IPA in large amounts. The used solvent is wet. It can be burned, sold as low-grade solvent, or purified on site. Purification is only attractive if the energy, the equipment and the lost IPA cost less than the solvent is worth.

The question of this report is narrow: *for a given feed and a 99.5 wt% product, how should a distillation column and a membrane share the work, and how sure can we be of the answer?*

The feed is illustrative, not a measured plant stream. The size, 1000 kg/h, matches published studies so that results can be compared.

## 3. Engineering background

At 1 atm, IPA and water boil together at a fixed composition of about 87-88 wt% IPA (the azeotrope). A normal column cannot pass it, whatever its height or reflux. Close to the azeotrope, each further step in purity costs much reflux and therefore much steam.

Pervaporation passes the liquid over a membrane that lets water through. It is not limited by the azeotrope. Its driving force is the water vapor pressure, so it slows down as the product gets dry. Membrane area is expensive and must be replaced every few years.

This creates the trade-off. A leaner distillate saves steam in the column but sends more water to the membrane.

![Figure 1](figures/stream-diagram.png)

*Figure 1. Baseline flowsheet, 1000 kg/h feed, Marzal 1996 set. The column stops below the azeotrope; the membrane finishes the job.*

## 4. Assumptions and data

**Thermodynamics.** The liquid is described with the NRTL model and the vapor as ideal. Two independent published parameter sets are used throughout: Marzal et al. 1996 (fitted at 100 kPa) and Barbieri et al. 2024 (fitted at 60-80 kPa). Results are reported for each set and never averaged. At 1 atm both are slightly outside their fitted pressure.

**Column.** 20 equilibrium trays, a reboiler and a total condenser at 1 atm. The feed enters at tray 15. The tray count is an assumption and is examined in section 8.2. The residue leaves with the bottoms and does not affect the equilibrium.

**Membrane.** A *reduced-order model*, not a membrane design. The water flux follows J = Q (w/0.05)^n (p_water - p_vacuum), where w is the local water mass fraction. Two parameters were fitted to five published rows for a hybrid silica membrane at 130 °C and 20 mbar (Khan et al. 2025). The errors are 1 % or less on those rows. The data cover 0.5-30 wt% water, so the model refuses any product above 99.5 wt% IPA.

**Cost.** Equipment costs, factors and prices follow Khan et al. 2025, in 2024 euro. Every value has a source and every uncertain value has a range (Appendix A). Taxes, revenue, working capital and start-up are left out. This is a screening estimate.

## 5. Architecture

![Figure 2](figures/architecture.png)

*Figure 2. Software structure. The dashboard and the scripts use the same two functions. The verifier is separate code that uses only basic math.*

`simulate(scenario)` calculates one design. `optimize(scenario, objective)` searches for the best one. Both return plain data: streams, duties, purity, recovery, utilities, costs, constraint margins, solver status and check results. The dashboard contains no model code.

A solver can report "optimal" and still be wrong, and this happened during the project. Therefore no result counts as a success until `verify` accepts it. The verifier has its own code for vapor pressure, activity, enthalpy, membrane area and cost. It shares only published constants with the model.

Input files with tolerances, starting points and cost data were committed before the first result existed. Each case stores a manifest with commit, input hash, solver version and key results.

## 6. Methods

**Simulation.** The preheater and all column stages are solved together as one equation system with IDAES, Pyomo and IPOPT. The membrane follows from the distillate: the flux law is integrated from the distillate water content to the product water content.

**Optimization.** Four variables are free: distillate composition, bottoms composition, feed subcooling and product purity. The reflux ratio follows. The constraints are at least 99.5 wt% product purity, at least 99 % IPA recovery and the limits of the membrane data. The objective is annualized capital plus operating cost plus the value of lost IPA. Without the last term the cheapest plant would simply waste IPA.

The solver is started from 8 different points. Each answer is recalculated by a fresh `simulate`, checked by `verify`, and must match the optimizer's own cost within one part in a million.

**Uncertainty.** 5,000 random sets of 13 cost parameters are drawn (seed 20261224). The designs are kept fixed and see the same draws. Uncertainty in the thermodynamics is not part of this; it is covered by comparing the two parameter sets.

## 7. Validation

### 7.1 Vapor-liquid equilibrium

Each parameter set was tested on data from another laboratory. The limits, 0.6 K in bubble temperature and 0.03 in vapor mole fraction (mean absolute deviation), were fixed first.

| Check | Parameters | Data | Points | ΔT, K | Δy | Result |
| --- | --- | --- | --- | --- | --- | --- |
| A | Barbieri 2024 | Marzal 1996, 60 kPa | 24 | 0.245 | 0.0060 | pass |
| B | Marzal 1996 (60 kPa) | Barbieri 2024, 60 kPa | 18 | 0.828 | 0.0385 | **fail** |
| C1 | Marzal 1996 (100 kPa) | Lin & Tu 2014, 101.3 kPa | 15 | 0.243 | 0.0072 | pass |
| C2 | Barbieri 2024 (extrapolated) | Lin & Tu 2014, 101.3 kPa | 15 | 0.416 | 0.0119 | pass |

**Check B failed and stays failed.** The 60 kPa temperatures of the two laboratories differ by more than the stated uncertainty of the data. Two other laboratories agree with each other, which suggests an offset in one data set, but this is an inference and not proven. The consequence is that both parameter sets are carried through the whole study.

### 7.2 Numerical checks

- Balances of mass, each component and energy close to 3e-16 (relative) on every unit and overall; the limit is 1e-6. This shows that the equations are solved, not that the physics is right.
- 10 of 10 and 10 of 10 cold starts succeed for the two parameter sets.
- Of 30 predefined scenarios, 23 solve. 5 have no solution and 2 leave the membrane data. 3 outcomes differed from our prediction and were kept as they are.
- The cost model reproduces a calculation done by hand, and the published capital cost of two plants that were not used for its calibration.

### 7.3 Comparison with a published simulation

The model was run at the operating point of Khan et al. 2025 (Aspen Plus, different NRTL parameters, 50 wt% feed, 8 trays):

| Quantity | Published | This model | Difference | Within limit |
| --- | --- | --- | --- | --- |
| distillate ipa wt pct | 85 | 85.0 | +0.1 % | yes |
| steam t yr | 5,914 | 5,666.4 | -4.2 % | yes |
| electricity MWh yr | 164 | 160.5 | -2.2 % | yes |
| cooling water m3 yr | 173,323 | 171,483.7 | -1.1 % | yes |
| membrane area m2 | 11 | 10.6 | -3.6 % | yes |
| capital EUR yr | 175,221 | 173,979.5 | -0.7 % | yes |
| operating EUR yr | 474,710 | 468,730.8 | -1.3 % | yes |
| lcos EUR t | 162 | 160.5 | -0.9 % | yes |

Steam, electricity and cooling water are independent results. Membrane area and cost are not fully independent, because the membrane data and prices come from the same paper.

## 8. Case studies

### 8.1 Case 1: validated baseline

| Stream | Phase | T, °C | kg/h | IPA wt% | Water wt% | Residue wt% |
| --- | --- | --- | --- | --- | --- | --- |
| feed | liquid | 25.0 | 1000.0 | 40.00 | 58.00 | 2.00 |
| column feed | liquid | 81.5 | 1000.0 | 40.00 | 58.00 | 2.00 |
| distillate | liquid | 79.9 | 469.4 | 85.00 | 15.00 | 0.00 |
| bottoms | liquid | 99.7 | 530.6 | 0.19 | 96.04 | 3.77 |
| dehydrator feed | liquid | 130.0 | 469.4 | 85.00 | 15.00 | 0.00 |
| product | liquid | 130.0 | 400.1 | 99.50 | 0.50 | 0.00 |
| permeate vapor | vapor | 130.0 | 69.3 | 1.23 | 98.77 | 0.00 |
| permeate condensate | liquid | 17.0 | 69.3 | 1.23 | 98.77 | 0.00 |

The column stops 2.2 points below the model azeotrope. Heating is 2.65 MJ per kg of IPA. The annual cost is 600,746 € including lost IPA, or 180 €/t of product without it.

![Figure 3](figures/column-profile.png)

*Figure 3. Temperature and liquid composition by stage, baseline. Stage 1 is the top tray, stage 21 the reboiler.*

Most of the separation happens near the feed and at the bottom. The upper trays change little, a first sign that the column is taller than it needs to be. With the Barbieri set the heating rises by 3.2 %.

![Figure 4](figures/cost-breakdown.png)

*Figure 4. Annual cost by item, baseline, 2024 EUR. Steam, labor and the membrane modules dominate.*

### 8.2 Case 2: baseline against optimum

| Quantity | Baseline | Optimum | Change |
| --- | --- | --- | --- |
| Distillate, wt% IPA | 85.00 | 83.72 | -1.28 |
| Bottoms, wt% IPA | 0.200 | 0.050 | -0.150 |
| Reflux ratio (follows) | 0.330 | 0.176 | -0.154 |
| Product purity, wt% IPA | 99.50 | 99.50 | -0.00 |
| IPA recovery, % | 99.53 | 99.72 | +0.19 |
| Heating, kW | 293.1 | 285.3 | -7.8 |
| Membrane area, m² | 8.49 | 8.71 | +0.22 |
| Annualized capital, €/yr | 173,212 | 175,166 | +1,953 |
| Operating cost, €/yr | 401,655 | 396,274 | -5,381 |
| Lost IPA, €/yr | 25,879 | 15,532 | -10,347 |
| Cost including lost IPA, €/yr | 600,746 | 586,972 | -13,775 |
| Separation cost, €/t product | 179.6 | 178.2 | -1.4 |

7 of 8 starting points end at the same verified optimum. The remaining one did not converge. A separate scan of the design space found nothing cheaper.

Three limits are active: the bottoms composition is at its lower bound, the feed subcooling at its upper bound, and the product purity exactly on its specification. The first two bounds were chosen by us. The optimum therefore says "lose less IPA and preheat less", and not where exactly to stop.

![Figure 5](figures/cost-change.png)

*Figure 5. Change of each annual cost item from baseline to optimum, same feed and prices. Less lost IPA is the largest gain.*

With the Barbieri set the saving is 11,707 €/yr and the same limits are active. The choice of set shifts the optimal cost by 10,353 €/yr, about as much as the optimization itself.

![Figure 6](figures/monte-carlo.png)

*Figure 6. Annual cost including lost IPA for both fixed designs, 5000 common draws, seed 20261224. The distributions overlap almost completely.*

Read carelessly, Figure 6 says that the designs are equal. It answers the question "what will this plant cost?", and there the uncertainty is much larger than the saving. The question "which design is better?" needs equal assumptions for both:

![Figure 7](figures/saving-distribution.png)

*Figure 7. Saving on equal draws, 5000 draws, seed 20261224. Its sign is firm, its size is not.*

The saving is 12,152 €/yr in the median (5-95 %: 8,108 to 15,818). Its direction is firm within this model.

**Tray count.** Re-optimizing at other column heights gives:

| Trays (feed tray) | Reflux ratio | Heating, kW | Cost including lost IPA, €/yr |
| --- | --- | --- | --- |
| 8 (6) | 0.289 | 298.2 | 571,240 |
| 10 (8) | 0.313 | 296.9 | 575,004 |
| 12 (9) | 0.212 | 289.0 | 569,713 |
| 16 (12) | 0.176 | 285.8 | 578,073 |
| 20 (15) | 0.176 | 285.3 | 586,972 |
| 25 (19) | 0.176 | 284.9 | 597,255 |
| 30 (22) | 0.175 | 284.8 | 606,790 |
| 40 (30) | 0.171 | 284.4 | 623,890 |

12 trays cost 17,259 €/yr less than 20, more than the optimization saves. The published data hardly fix how column cost grows with height. Across that range, the 12-tray optimum was cheaper in 98 % of the draws. The original assumption of 20 trays was kept as the reference so that the frozen cases stay comparable. A real study should start with a shorter column.

### 8.3 Case 3: stress scenarios

![Figure 8](figures/sensitivity.png)

*Figure 8. Separation cost against steam price, feed composition and product purity, re-optimized and with baseline decisions. Purity stops at 99.5 wt%.*

Steam from 10 to 105 €/t raises the cost from 147 to 266 €/t of product, but the optimal heating barely moves (287 to 285 kW). The process has little freedom to save energy. A feed with 20 instead of 60 wt% IPA costs 272 instead of 147 €/t. Accepting 99.0 wt% purity gives 167 instead of 178 €/t. Above 99.5 wt% there is no answer, because there are no membrane data.

![Figure 9](figures/tornado.png)

*Figure 9. Annual cost of the optimized design with one cost parameter at a time at the ends of its range. Membrane life has the widest effect.*

![Figure 10](figures/response-surface.png)

*Figure 10. Re-optimized separation cost, EUR/t, over feed composition and steam price. A lean feed costs more than expensive steam.*

The empty cell in Figure 10 had no verified optimum from any of the three starting points and is left empty.

![Figure 11](figures/feasibility-map.png)

*Figure 11. Outcome of simulate() over feed composition and distillate target, other decisions at baseline. Only the middle band has a valid design.*

32 of 99 combinations give a valid design. Targets of 88 wt% and more lie beyond the azeotrope. Low targets fail for the opposite reason: even at the lowest reflux the column gives a richer distillate than requested. 6 of the failures ended at the iteration limit, so they are not proven infeasible, but they lie in the same two regions.

### 8.4 Position among published costs

| Process | €/t, 2024 | Scope | Source |
| --- | --- | --- | --- |
| distillation + HybSi pervaporation | 162 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| stand-alone HybSi pervaporation | 173 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| distillation + pervaporation + distillation | 274 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| azeotropic distillation (benzene) | 279 | capital, utilities, labor, insurance, maintenance, waste; feed 50 wt% IPA | Khan et al. 2025, Membranes 15, 224 |
| distillation + ceramic pervaporation | 119 | no labor, insurance or offsites (per Khan et al.) | Van Hoof et al. 2004, as quoted by Do Thi et al. 2025 |
| azeotropic distillation | 234 | no labor, insurance or offsites (per Khan et al.) | Van Hoof et al. 2004, as quoted by Do Thi et al. 2025 |
| distillation + PERVAP 4100 | 74 | capital and utilities only; 99.9 wt% IPA; membrane at 2007 prices; not restated | Do Thi et al. 2025, Results Eng. 25, 104058 |
| same + second column, heat integrated | 69 | capital and utilities only; 99.9 wt% IPA; membrane at 2007 prices; not restated | Do Thi et al. 2025, Results Eng. 25, 104058 |
| **this work**, optimized | 178 (5-95 %: 161-245) | as Khan et al.; feed 40 wt% IPA | cases/baseline-vs-optimized |

Our cost is above the 162 €/t published for the same process. Our feed holds less IPA, so labor and other fixed costs are spread over about 3,207 t/yr instead of about 4,000. The much lower figures leave out labor or use old membrane prices. The published azeotropic distillation and the double-column process are clearly more expensive than either.

## 9. Limitations

1. **No plant data.** Agreement with another simulation is not agreement with reality.
2. **Membrane.** Two parameters on five rows, one temperature, one vacuum level. Published rows at 50 mbar, not used in the fit, are predicted 19-34 % too high. Fouling, ageing and module hydraulics are not modelled.
3. **Vapor-liquid data.** One of four checks failed. Both sets are used outside their fitted pressure at 1 atm.
4. **Cost.** Column cost rests on four published packages. Several ranges in Appendix A are our own judgement and are marked as such.
5. **Design freedom.** Tray count and pressure were scanned, not optimized; the feed tray was not optimized.
6. **Physics left out.** Heat of mixing, tray efficiency, pressure drop, heat integration and the identity of the residue.
7. **Platform.** These results were calculated on macOS. Linux and the reference container reproduced the costs, energies and compositions. Counts of solves that end at the iteration limit differ slightly between machines.

## 10. Future work

- Independent flowsheet in DWSIM. It was planned, and moved behind version 1.
- Membrane data at other temperatures, to make temperature a design variable.
- Tray count and feed tray as real decisions, with better column cost data.
- Heat integration between the membrane permeate, the distillate and the feed.
- One comparison with measured column or membrane data.

## References

- Barbieri et al. 2024, *J. Chem. Thermodynamics*: vapor-liquid data and NRTL parameters at 60 and 80 kPa.
- Do Thi, Haaz, Toth 2025, *Results in Engineering* 25, 104058.
- Khan et al. 2025, *Membranes* 15, 224, doi:10.3390/membranes15080224, with supplement.
- Lin and Tu 2014: vapor-liquid data at 101.3 kPa.
- Marzal et al. 1996: vapor-liquid data and NRTL parameters at 30, 60 and 100 kPa.
- Van Hoof et al. 2004, as quoted by Do Thi et al. 2025.
- Zábranský et al. 1996, monograph on liquid heat capacities, values as transcribed in the `chemicals` library.

Full notes on sources: `docs/model-basis-memo.md` and `docs/c3-data-sources.md`.

## Appendix A. Cost basis

| Value | Number | Unit | Source |
| --- | --- | --- | --- |
| operating hours | 8000 | h/yr | Khan et al. 2025, Membranes 15, 224, Table 7 |
| wacc | 0.048 | 1/yr | Khan et al. 2025, Membranes 15, 224, Table 5 |
| plant life | 25 | yr | Khan et al. 2025, Membranes 15, 224, Table 5 |
| chiller life | 20 | yr | Khan et al. 2025, Membranes 15, 224, Table 6 |
| membrane life | 5 | yr | Khan et al. 2025, Membranes 15, 224, Table 7 |
| offsites | 0.3 | of installed cost | Khan et al. 2025, Membranes 15, 224, Table 5 |
| engineering | 0.3 | of installed + offsites | Khan et al. 2025, Membranes 15, 224, Table 5 |
| contingency | 0.1 | of installed + offsites | Khan et al. 2025, Membranes 15, 224, Table 5 |
| capex factor | 1 | - | multiplier on all installed cost; 1 = the source's estimate |
| insurance maintenance | 0.04 | of total plant cost per yr | Khan et al. 2025, Membranes 15, 224, Table 7 (1.5 % + 2.5 %) |
| labor | 120000 | EUR/yr | Khan et al. 2025, Membranes 15, 224, Table 7 (2 persons x 60,000) |
| steam price | 35 | EUR/t | Khan et al. 2025, Membranes 15, 224, Table 7, 8.75 bar 175 C |
| steam latent | 2031.7 | kJ/kg | NIST WebBook SRD 69, saturated water at 175 C, interpolated |
| electricity price | 60 | EUR/MWh | Khan et al. 2025, Membranes 15, 224, Table 7 |
| cooling water price | 0.32 | EUR/m3 | Khan et al. 2025, Membranes 15, 224, Table 7 |
| cooling water heat | 41.8 | MJ/m3 | 15 to 25 C (Khan et al. 2025, Membranes 15, 224), enthalpies NIST WebBook SRD 69 |
| waste price | 3.2 | EUR/m3 | Khan et al. 2025, Membranes 15, 224, Table 7; applied to permeate and bottoms at 1000 kg/m3 |
| ipa price | 1730 | EUR/t | Khan et al. 2025, Membranes 15, 224, Table 7; values lost IPA only, never revenue |
| chiller cop | 3.4 | - | Khan et al. 2025, Membranes 15, 224, section 2.2.2 |
| module price | 21124 | EUR/m2 | mean of three values derived from Khan et al. 2025, Membranes 15, 224, Tables S6-S8 (module cost / area = 21,268, 21,021, 21,082) |
| membrane share | 0.354 | of module price | inferred: reproduces the D-PV annual capital of Table S11; the unused D-PV-D and PV cases then agree within 0.01 % |
| column fixed | 70088 | EUR | least squares on the four 10-stage column costs of Tables S5-S7 against overhead vapor (errors -7 to +6 %) |
| column per vapor | 24.029 | EUR/(kg/h) | same fit |
| column stage exponent | 0.5 | - | cost x (stages/10)^m; the source's 20-stage and 28-stage columns give m = 0.06 and 0.93, so 0.5 is the middle of a wide range |
| flux factor | 1 | - | multiplier on the fitted water flux law |

Ranges used in the Monte Carlo runs (low / most likely / high, or low / high):

| Value | Range | Shape | Basis |
| --- | --- | --- | --- |
| steam price | 20 / 35 / 56 | triangular | assumption: gas-price driven; the source calls the gas price highly uncertain; Do Thi et al. 2025 use 14.05 EUR/GJ, about 28.5 EUR/t |
| electricity price | 40 / 60 / 120 | triangular | assumption |
| cooling water price | 0.05 / 0.32 / 0.5 | triangular | assumption |
| capex factor | 0.7 / 1 / 1.5 | triangular | assumption: customary range for a study estimate; includes price-index and currency error |
| module price | 8450 / 21124 / 33798 | triangular | source: +/-60 % (Khan et al. 2025, Membranes 15, 224, section 2.3.1) |
| membrane life | 1 / 5 / 10 | triangular | source: 1-10 yr (Khan et al. 2025, Membranes 15, 224, section 3.4) |
| flux factor | 0.7 / 1 / 1.1 | triangular | from data: the flux law is 15-39 % above the measured permeances of Table S15 |
| column stage exponent | 0.06 / 0.93 | uniform | from data: the two values the source's taller columns give |
| wacc | 0.03 / 0.048 / 0.09 | triangular | upper end = the source's equity discount rate; lower end assumption |
| operating hours | 7000 / 8000 / 8400 | triangular | assumption |
| labor | 90000 / 120000 / 150000 | triangular | assumption: +/-25 % |
| waste price | 1.6 / 3.2 / 6.4 | triangular | assumption: factor of two |
| ipa price | 1000 / 1730 / 2200 | triangular | assumption |

## Appendix B. Where the numbers come from

| Case | Run | Commit | Input hash |
| --- | --- | --- | --- |
| validated-baseline | validated-baseline-20261224T060724Z | fa42a1a3b0cc | eb0d7fb1058a |
| baseline-vs-optimized | baseline-vs-optimized-20261224T060732Z | fa42a1a3b0cc | 98e9d2014dcd |
| stress-scenarios | stress-scenarios-20261224T060925Z | fa42a1a3b0cc | 2f87845340a7 |

Case results quoted in the text, with their key in `cases/<case>/manifest.json`:

| Case | Key | As printed |
| --- | --- | --- |
| validated-baseline | `azeotrope_margin_wt_pct` | 2.2 |
| validated-baseline | `heating_MJ_per_kg_ipa` | 2.65 |
| validated-baseline | `heating_change_with_barbieri_pct` | 3.2 |
| validated-baseline | `lcos_EUR_t` | 180 |
| validated-baseline | `overall_ipa_recovery_pct` | 99.53 |
| validated-baseline | `product_kg_h` | 400.1 |
| validated-baseline | `tac_with_loss_EUR_yr` | 600,746 |
| validated-baseline | `total_heating_kW` | 293 |
| validated-baseline | `worst_unit_or_overall_residual` | 3e-16 |
| baseline-vs-optimized | `barbieri_minus_marzal_optimum_EUR_yr` | 10,353 |
| baseline-vs-optimized | `barbieri_saving_EUR_yr` | 11,707 |
| baseline-vs-optimized | `baseline_bottoms_ipa_wt_pct_volatile_basis` | 0.200 |
| baseline-vs-optimized | `baseline_capital_EUR_yr` | 173,212 |
| baseline-vs-optimized | `baseline_distillate_ipa_wt_pct` | 85.00 |
| baseline-vs-optimized | `baseline_ipa_loss_EUR_yr` | 25,879 |
| baseline-vs-optimized | `baseline_lcos_EUR_t` | 179.6 |
| baseline-vs-optimized | `baseline_membrane_area_m2` | 8.49 |
| baseline-vs-optimized | `baseline_operating_EUR_yr` | 401,655 |
| baseline-vs-optimized | `baseline_overall_ipa_recovery_pct` | 99.53 |
| baseline-vs-optimized | `baseline_product_ipa_wt_pct` | 99.50 |
| baseline-vs-optimized | `baseline_reflux_ratio` | 0.330 |
| baseline-vs-optimized | `baseline_tac_with_loss_EUR_yr` | 600,746 |
| baseline-vs-optimized | `baseline_total_heating_kW` | 293.1 |
| baseline-vs-optimized | `mc_optimized_lcos_p5_EUR_t` | 161 |
| baseline-vs-optimized | `mc_optimized_lcos_p95_EUR_t` | 245 |
| baseline-vs-optimized | `mc_optimized_p5_EUR_yr` | 519 |
| baseline-vs-optimized | `mc_optimized_p95_EUR_yr` | 778 |
| baseline-vs-optimized | `mc_overlap` | 92 |
| baseline-vs-optimized | `mc_saving_p50_EUR_yr` | 12,152 |
| baseline-vs-optimized | `mc_saving_p5_EUR_yr` | 8,108 |
| baseline-vs-optimized | `mc_saving_p95_EUR_yr` | 15,818 |
| baseline-vs-optimized | `n_starts` | 8 |
| baseline-vs-optimized | `optimized_bottoms_ipa_wt_pct_volatile_basis` | 0.050 |
| baseline-vs-optimized | `optimized_capital_EUR_yr` | 175,166 |
| baseline-vs-optimized | `optimized_distillate_ipa_wt_pct` | 83.72 |
| baseline-vs-optimized | `optimized_ipa_loss_EUR_yr` | 15,532 |
| baseline-vs-optimized | `optimized_lcos_EUR_t` | 178 |
| baseline-vs-optimized | `optimized_membrane_area_m2` | 8.71 |
| baseline-vs-optimized | `optimized_operating_EUR_yr` | 396,274 |
| baseline-vs-optimized | `optimized_overall_ipa_recovery_pct` | 99.72 |
| baseline-vs-optimized | `optimized_product_ipa_wt_pct` | 99.50 |
| baseline-vs-optimized | `optimized_reflux_ratio` | 0.176 |
| baseline-vs-optimized | `optimized_tac_with_loss_EUR_yr` | 586,972 |
| baseline-vs-optimized | `optimized_total_heating_kW` | 285.3 |
| baseline-vs-optimized | `saving_EUR_yr` | 13,775 |
| baseline-vs-optimized | `saving_from_lost_ipa_EUR_yr` | 10,347 |
| baseline-vs-optimized | `saving_pct` | 2.3 |
| baseline-vs-optimized | `verified_starts` | 7 |
| stress-scenarios | `feed_leanest_lcos_EUR_t` | 272 |
| stress-scenarios | `feed_richest_lcos_EUR_t` | 147 |
| stress-scenarios | `map_iteration_limit` | 6 |
| stress-scenarios | `map_points` | 99 |
| stress-scenarios | `map_success` | 32 |
| stress-scenarios | `purity_99_5_lcos_EUR_t` | 178 |
| stress-scenarios | `purity_99_lcos_EUR_t` | 167 |
| stress-scenarios | `steam_high_heating_kW` | 285 |
| stress-scenarios | `steam_high_lcos_EUR_t` | 266 |
| stress-scenarios | `steam_low_heating_kW` | 287 |
| stress-scenarios | `steam_low_lcos_EUR_t` | 147 |

Other tables come from `evidence/c1-gates.json`, `evidence/c2-*.json` and `evidence/c3-*.json`.
