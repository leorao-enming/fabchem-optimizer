# C1 gate evidence summary (for the gate owner)

Roadmap Gate C1 "FabChem thermo spike": IPA/water VLE comparison, NRTL parameter sources,
solver/container smoke test. This page collects the evidence. It does not pass or fail the
gate; that is the owner's judgement. Numbers are summarized from the linked scripts, model-basis memo and changelog.

## Deliverables and evidence

| Deliverable | Evidence | Status |
|---|---|---|
| NRTL parameter sources | Three sourced sets in `src/fabchem/ipa_water.py` with provenance: Barbieri et al. 2024 (60-80 kPa, alpha 0.47), Marzal et al. 1996 (30/60/100 kPa, alpha 0.30), Lin & Tu 2014 (101.3 kPa, alpha 0.3, informational, added after Gates A/B were frozen and run). Convention checked against printed gammas; Marzal's reported fit reproduced (0.278 / 0.361 / 0.311 K vs 0.28 / 0.36 / 0.31 K). Memo section 4; commit history `data/vle/`, `scripts/c1_extract_vle_tables.py`. Barbieri and Moioli 2021 are from the same lab, so the project's second independent set is Marzal. | verified; one open: Barbieri's own reported fit is not reproduced (0.80 K / 0.042 at 60 kPa, 0.23 K / 0.010 at 80 kPa vs reported 0.29 K / 0.0198; cause not established) |
| VLE comparison, Gate A | `scripts/c1_nrtl_crosscheck.py`, criteria frozen first: Barbieri params on Marzal 60 kPa, 0.245 K / 0.0060 (limits 0.6 K / 0.03) | verified, PASS |
| VLE comparison, Gate B | Marzal(60) params on Barbieri 60 kPa, 0.828 K / 0.0385 (limits 0.6 K / 0.03) | verified, **FAIL**, not loosened |
| Gate B independent recheck and two-set sensitivity | `scripts/c1_gate_b_sensitivity.py`: independently rechecked all 18 original interior points; 0.828112 K / 0.038522, limits unchanged. Barbieri vs Marzal(60) bubble-temperature spread up to 0.866 K at 60 kPa and 1.174 K at 80 kPa (Marzal extrapolation). See the model-basis memo for scope and azeotrope results. | verified; **Gate B still FAIL**; use both sets for sensitivity per owner direction |
| VLE comparison, Gate C | Criteria frozen in `aa4f772` before data were parsed; `d28b4e7`, `scripts/c1_gate_c.py`, data `data/vle/lintu2014_101kpa.csv` (Lin & Tu 2014, 15 interior points, 101.3 kPa). C1: Marzal(100) 0.243 K / 0.0072 PASS. C2: Barbieri (extrapolation) 0.416 K / 0.0119 PASS. In-sample Lin & Tu 0.152 K / 0.0064 (informational) | verified, PASS |
| Post-hoc diagnosis of Gate B (not a gate) | Marzal(60) residuals on Barbieri 60 kPa: x_IPA < 0.10 within about 2.4 u; x_IPA 0.14-0.90 all positive, +0.36 to +0.86 K, 4-17 u. Likeliest reading: bias in Barbieri's 60 kPa mixture temperatures; an inference from three laboratories, not a demonstrated cause | open (inference) |
| Solver smoke, local | ADR 0001 (GO): Windows 11 and Debian 12 container run by hand, IPOPT 3.13.2, IDAES 2.13.0, Pyomo 6.10.1. macOS arm64 re-run: 10/10 cold starts, 8/8 sweep. `scripts/container_smoke.py` on macOS: optimal, PASS | verified |
| T-dependent NRTL in IDAES (implementation check) | `src/fabchem/nrtl_tdep.py`, `nrtl_start.py`; `scripts/c1_tdep_nrtl_check.py`: 72/72 valid, worst difference to reference 1.2e-6 (tol 1e-5). `scripts/c1_tdep_init_check.py`: new initializer 140/140; IDAES `initialize()` + one solve 95/140 (37 are IPOPT `optimal` with a wrong answer, 8 initialization failures). Worst agreement 8.6e-6, close to the 1e-5 tolerance (smoothing, ADR 0001 Finding 4). Verifies the implementation, not the parameters | verified (macOS only) |
| Solver/container smoke, release runtime | `Dockerfile`, `.dockerignore`, `scripts/container_smoke.py`, manual CI job `docker-smoke` in `.github/workflows/solver.yml`. Verified in GitHub Actions run 47052595990 (2026-12-03): `docker-smoke` built the image and the container smoke test passed (IPOPT 3.13.2, `optimal`, RESULT: PASS); the `solver` job ran all 50 tests with IPOPT on Linux, the T-dependence check (72/72) and `validate.py`. Base image pinned by digest | **verified** |

Other limits: no flowsheet (C2); no comparison with real column data; the initializer handles
the binary only; dependencies locked in `requirements.lock` (uv, universal, py3.11); base image pinned by digest.

## Owner decision (Leo, 2026-12-24): C1 closed out with Gate B recorded as FAIL

- C1 close-out is accepted. **Gate B stays FAIL** (0.828112 K / 0.038522 against 0.60 K / 0.030).
  It is kept as a data-quality finding. The criteria are not changed and the result is not
  rewritten as a pass.
- **Both** Barbieri 2024 and Marzal 1996 are used for the sensitivity analysis (Overview 5.5).
  They are not shown to be interchangeable on the other laboratory's 60 kPa data; results are
  reported per set, with extrapolation labelled, and never averaged.
- The container item was already resolved by evidence: GitHub Actions run 47052595990 (2026-12-03).
- The GitHub milestone is not touched by this decision record.
