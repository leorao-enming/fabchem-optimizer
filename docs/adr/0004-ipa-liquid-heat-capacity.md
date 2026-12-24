# ADR 0004: sourced IPA liquid heat capacity

- **Status:** accepted (owner instruction of 2026-12-24 to replace what needs replacing before C3)
- **Date:** 2026-12-24
- **Gate:** C3 preparation; supersedes the two derived IPA rows of the enthalpy table in ADR 0002

## Context

ADR 0002 derived the IPA liquid enthalpy as ideal-gas enthalpy minus heat of vaporization. The
resulting liquid heat capacity is 6-9 % above the recommended values up to 370 K and 18 % above them at
403 K. C3 puts a price on heat, so the bias has to go first.

## Decision

- **Liquid:** recommended saturation heat capacity of Zabransky, Ruzicka, Majer and Domalski, *Heat Capacity of
  Liquids*, JPCRD Monograph 6 (1996). Stated uncertainty below 1 % to 360 K, below 3 % from 360 to 473 K.
- **Form:** one cubic through the recommended values at 280, 320, 360 and 405 K (141.829, 173.206, 205.951,
  233.880 J/mol/K). The source uses two polynomials joined at 360 K; the single cubic avoids a break inside the
  solver and stays within 0.33 % of them over 280-405 K.
- **Vapor:** liquid enthalpy + heat of vaporization (Majer & Svoboda 1985, unchanged). The ideal-gas
  heat capacity is no longer used.
- `fabchem.verify` integrates the same four nodes by another method (Lagrange form, Simpson's rule).

## Limits

- Coefficients were read through the transcription in the `chemicals` Python library, not in the monograph. Checks: the
  two source pieces meet at 360 K within 0.05 %, and the mean over 294-354 K agrees with a measured
  180.3 J/mol/K within 2 %.
- The heat of vaporization is still extrapolated from 380 to 403 K.
- The implied vapor heat capacity is now the derived quantity, and it is below the ideal-gas value. The dehydrator
  permeate holds about 1 % IPA and column vapor is evaluated at its own temperature, so the effect on duties is small.

## Alternatives considered

- **Quasi-polynomial of the same source** (one equation, 185-473 K): 4 % above the spline at 403 K.
- **DIPPR 100 coefficients in the same library:** valid to 355.3 K only.
