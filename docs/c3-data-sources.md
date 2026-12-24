# C3 preparation: sources for IPA liquid heat capacity and dehydration flux

Status: source search only, 2026-12-24. No model code, frozen criterion or C2 evidence was changed.
Numbers marked "calculated" are ours; all others are from the cited source.

## 1. IPA liquid heat capacity: source found

- Recommended values: Zábranský, Růžička, Majer, Domalski, *Heat Capacity of Liquids*, JPCRD Monograph 6 (1996),
  compound 42-010. Read through the transcription in the `chemicals` Python library (`Zabransky.tsv`),
  **not in the monograph itself**.
- Checked in the original: Supplement I, JPCRD 30 (2001) 1199, doi:10.1063/1.1407866, Table 42.10.1. It lists the
  measurements and keeps the monograph's recommended values (code S1E). Data near our range: 77HOF/SAN, 353.1-463.1 K,
  12 points, 1 % error (saturation values extrapolated from high pressure); 48GIN/COR, 273.1-473.1 K, 11 smoothed points.

Saturation heat capacity, C/R = A1 + A2 t + A3 t² + A4 t³, t = T/100 K, R = 8.31451 J/mol/K:

| Range, K | A1 | A2 | A3 | A4 | Uncertainty class |
|---|---|---|---|---|---|
| 270-360 | 112.291 | -104.539 | 35.3482 | -3.62854 | IV, below 1 % |
| 360-473.2 | -126.606 | 94.5415 | -19.9519 | 1.49184 | V, below 3 % |

The two pieces agree at 360 K within 0.05 % (calculated), which argues against a transcription error.

Against the C2 model (calculated, J/mol/K):

| T, K | C2 | Recommended | C2 bias |
|---|---|---|---|
| 298.15 | 167.3 | 155.2 | +7.8 % |
| 340 | 202.4 | 190.1 | +6.4 % |
| 370 | 232.7 | 213.0 | +9.2 % |
| 403.15 | 274.0 | 232.9 | +17.7 % |

- The bias exists over the **whole** range, not only above 380 K as the C2 page says.
- Heating 400 kg/h of IPA: C2 is high by about 2.3 kW from 353.4 to 403.15 K, and 3.5 kW from 298.15 K. That is
  about 1.2 % of the 296.6 kW total. The C2 page's 5.8 kW was stated as an upper bound for the first part; it holds.
- Cause: C2 derives the liquid from ideal-gas heat capacity minus heat of vaporization.
- Proposal: use the recommended liquid values and set vapor = liquid + heat of vaporization. The heat of vaporization
  is still only sourced to 380 K. Evidence must be regenerated, and the independent verifier changed separately.

## 2. Dehydration flux: usable at 130 °C only

Source: Khan et al., Membranes 15 (2025) 224, doi:10.3390/membranes15080224, and its supplement. HybSi AR membrane.

Table S15, water permeance (kg/m²/h/kPa calculated with the paper's own GPU factor):

| Feed, °C | Vacuum, mbar | Water, wt% | Selectivity | GPU | kg/m²/h/kPa |
|---|---|---|---|---|---|
| 115 | 20 | 3.5 | 977 | 3641 | 0.079 |
| 117 | 50 | 4.5 | 582 | 4243 | 0.092 |

Trial flux law, calculated with the C1 activity models: J = Q5 (w/0.05)^n (p_water,feed - p_vacuum), w = water mass
fraction, average flux = water removed / area.

- Constant permeance does **not** fit Table 9: errors -25 % to +69 %.
- Fitted to the five 20 mbar rows with feed water up to 30 wt%, errors are 1 % or less with either parameter set:
  Marzal Q5 = 0.111, n = 0.425; Barbieri Q5 = 0.125, n = 0.371. Two parameters on five rows, so this is weak evidence.
- Not used in the fit: the 50 wt% row (an extrapolation by the authors) is 7-9 % high; the 50 mbar rows are
  **19-34 % high**; Table S13's "~26" at 10 wt% water compares with 23.6; the law is 15-39 % above the
  Table S15 permeances, which were measured at 115-117 °C instead of 130 °C.

Limits:

- No temperature dependence can be derived. Keep the membrane at 130 °C.
- 20 mbar only. 50 mbar needs its own fit, and only two experimental rows exist.
- Product water: every row ends at 0.5 or 5 wt%. Purity above 99.5 wt% is extrapolation.
- IPA flux is an assumption in the paper (0.1 kg/m²/h), not a measurement.
- 130 °C fluxes were partly extrapolated by the authors from lower temperature using VLE data.

## 3. Also found in the same paper

- **Column (Table S9, D-PV case):** 10 stages, feed stage 8, reflux ratio 0.67. First source for the open tray-count item,
  but for a 50 wt% water feed. C2 uses 20 trays and a reflux ratio of 0.330.
- **Chiller:** COP 3.4 (R410A). **Vacuum pump:** Bkw = 3.974 SF^0.963, SF = W/P in lb/h/torr, SF 1-25; the authors also
  use it below 1. The air-leak equation was not readable in our copy.
- **Cost data (Tables S5-S8, S11):** equipment costs in euro and annualized cost, WACC 4.8 %. D-PV: 162 €/t IPA.
- Their NRTL parameters (Table S3) state a range of 25-100 °C, below the 130 °C membrane temperature.

## 4. Second reading (same day)

- **Khan et al., Membranes 15 (2025) 367** (doi:10.3390/membranes15120367, read in full through Europe PMC): repeats the
  IPA fluxes, adds the exact condition of the Table S15 point (114.7 °C, 18.7 mbar). No temperature series.
- **Do Thi, Haaz, Toth, Results in Engineering 25 (2025) 104058** (doi:10.1016/j.rineng.2025.104058, open access, read
  in full): PERVAP 4100 polymer membrane, IPA/water, 1-10 wt% water, 70-90 °C, 3 mbar. Table 5, Model II:
  water D 4.58e-4 kmol/m²/h, E 59,828 kJ/kmol; IPA D 1.68e-4, E 41,178. Total annual cost of its
  distillation-pervaporation plant: 294,000 €/yr for 1000 kg/h of 50 wt% IPA, without labor, membrane at 2007 prices.
  It also quotes Van Hoof et al. 2004: 65.85 €/t for the ceramic-membrane hybrid, 130.04 €/t for azeotropic distillation.
- **Klinov et al. 2017**: Unpaywall lists no open copy. Not read; not needed while the membrane stays at 130 °C.
- **Membrane temperature** therefore stays fixed: the only published activation energies found are for another membrane.
- **Cost basis**: built from Khan et al., see `configs/cost_basis.json` and ADR 0005.

## 5. Still open

- Monograph 6 coefficients not compared with the original page.
- HybSi temperature dependence.
- Residue identity and heat of mixing: not searched.
