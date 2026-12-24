# ADR 0003: reduced-order dehydration unit (pervaporation split)

- **Status:** accepted for C2 (written before any flowsheet result)
- **Date:** 2026-12-24
- **Gate:** C2

## Context

Distillation cannot pass the azeotrope, so a second unit takes the distillate to 99.5 wt% IPA.
Overview 5.1 allows a reduced-order separator bounded by literature values, provided it is not
presented as a rigorous design.

## Decision

A split block with pervaporation performance data. **It is a reduced-order model, not a rigorous
adsorption or membrane design:** no flux, area, module, selectivity or ageing equations.

Source: Khan et al., "Unlocking the Benefits of Hybrid and Standalone Pervaporation for
Sustainable Isopropanol Dehydration with HybSi AR Membranes", *Membranes* 15 (2025) 224,
doi:10.3390/membranes15080224. Table cells were read from the Europe PMC full text (PMC12388116).

| quantity | value | where |
|---|---|---|
| retentate (product) water | 0.5 wt% | Tables 2, 9 |
| permeate water, 20 mbar, feed water 15 / 20 / 25 / 30 wt% | 98.77 / 99.06 / 99.25 / 99.37 wt%, linear in between | Table 9 |
| permeate water, 50 mbar, feed water 15 wt% | 98.19 wt% | Table 9 |
| operating temperature | 130 C | section 2.1, Table 2 |
| permeate condensate temperature | 17 C at 20 mbar; 32 C at 50 mbar | Table 2; discussion of Table 12 |

Flows follow from the water and IPA balances: with D the distillate and w mass fractions of
water, permeate = D (w_D - w_product) / (w_permeate - w_product).

Energy, from the ADR 0002 enthalpies: a feed heater takes the distillate to 130 C; the unit is
isothermal, so interstage heat supplies the latent heat of the permeate; the permeate is then condensed
and cooled to the temperature above. The product leaves at 130 C, as in the source.

## Limits

- **Validity:** feed water 15-30 wt% and product water 0.5 wt%, nothing else. Outside it, `simulate` returns
  `dehydrator_out_of_range`. The parameter comparison alone may extend the 20 mbar line down to 10 wt% feed water, labelled as
  extrapolated, because it runs at fixed operation and cannot choose its distillate composition.
- The source tabulates single values. It assumes an IPA flux of 0.1 kg/h/m2 for all cases "due to
  difficulties in determination", so the permeate purity, and the IPA loss derived from it, is an
  assumption of the source rather than a direct measurement.
- `open`: vacuum-pump, chiller and feed-pump power (the unit runs at about 6 bar), membrane life, effect of residue
  carry-over. These are not in the reported energy.
- No recycle of the permeate; its IPA counts as lost.

## Alternatives considered

- **Molecular sieve (PSA/TSA)** - needs cycle, regeneration and purge data; no source for this
  system was checked in C2.
- **Fixed IPA loss with an assumed specific energy** - two unsourced numbers.

## Rollback trigger

If later work (C3) needs product purity as a variable, or distillate wetter or drier than the table, this
block must be replaced by a model with flux equations, not stretched.
