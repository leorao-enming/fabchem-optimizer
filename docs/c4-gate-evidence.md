# C4 gate evidence: cases and dashboard

**Status: accepted by the owner on 2026-12-24, after the Linux and Docker run passed. Accepting it does not close the points to know below.**

| Requirement (Overview 5.4, 5.6, 9) | Evidence |
|---|---|
| Three cases with frozen input | `configs/cases/*.json`, committed in `153baac` before any case run; hash in each manifest |
| Machine-readable results, figures, conclusion | `cases/<case>/`: `results.json`, `results.csv`, `manifest.json`, `figures/`, `README.md`; `make cases` |
| Baseline: streams, closure, purity, recovery, energy, cost | `cases/validated-baseline/` |
| Optimum: every decision, active limits, energy, cost and loss difference | `cases/baseline-vs-optimized/` |
| Stress: prices, feed water, purity, tornado, response surface, infeasible region | `cases/stress-scenarios/` |
| Dashboard with at most four pages, only `simulate` and `optimize` | `app/main.py`; `tests/unit/test_app.py` checks the imports |
| Invalid input and solver failure shown correctly | `tests/unit/test_app.py`, `tests/validation/test_c4_app_solver.py` |
| Default run in under 90 s | simulation about 1 s, optimization about 5 s on a MacBook |

Points to know:

- 67 of 99 points in the feasibility map have no valid design. Six of them ended at the iteration limit, so they are not proven infeasible.
- 1 of 20 response-surface points has no verified optimum and stays empty.
- Conclusions have four to seven sentences; the plan asked for three to five.
- The case text is generated, so its numbers match the manifest. The wording was corrected twice after the first run
  (largest tornado parameter, weight of the feed effect). The inputs were not changed.
