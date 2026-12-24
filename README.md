# fabchem-optimizer

How should a distillation column and a membrane share the work of drying used isopropanol (IPA), and how sure can we be of the answer?
This project models the process (IDAES, Pyomo, IPOPT), optimizes the operating point, and estimates cost with uncertainty.
**Screening level, simulated results only.**

![Process](docs/report/figures/stream-diagram.png)

**Version 1.0.0; released once the tag `v1.0.0` exists.** C1 is closed with Gate B kept as FAIL; C2, C3 and C4 are accepted.
The demo video is still a draft with a computer voice, and the interview rehearsals are planned for after the release.

## Results

| | Baseline | Optimized |
|---|---|---|
| Distillate, wt% IPA | 85.00 | 83.72 |
| IPA recovery | 99.53 % | 99.72 % |
| Heating | 293 kW | 285 kW |
| Annual cost including lost IPA | 601 k€ | 587 k€ |
| 5-95 % range of that cost | 532-790 k€ | 519-778 k€ |

- The optimum saves 13.8 k€/yr (2.3 %), mostly because less IPA leaves with the waste water.
- The cost distributions overlap by 92 %, but on equal assumptions the optimum is cheaper in all 5,000 draws.
- At the operating point of a published Aspen Plus study, steam, electricity and cooling water agree within 5 %.

Read more: [report (PDF)](docs/report/report.pdf), [cases](cases/), [draft demo video](docs/demo/).

## Limits

- No plant data. One of four vapor-liquid checks fails and is reported as failed (Gate B).
- The membrane is a **reduced-order model** fitted to five published rows, not a membrane design. No product above 99.5 wt%.
- 20 trays are assumed. About 12 look cheaper, by more than the optimization saves.
- At 1 atm both NRTL parameter sets are used slightly outside their fitted pressure.

## Quick start

Python 3.11. The solver is a separate download of IDAES binaries.

```bash
make setup
.venv/bin/idaes get-extensions
make test
make app
```

```python
from fabchem.flowsheet import simulate
from fabchem.optimize import optimize
from fabchem.scenario import Scenario

base = Scenario.baseline(basis="c3")  # "c3": membrane flux law and cost
r = simulate(base)
r.status, r.kpis, r.verification["passed"]
o = optimize(base)  # eight starts, about 5 s
o.decisions, o.active, o.optimum["kpis"]["tac_with_loss_EUR_yr"]
```

A failed or infeasible case returns a status and a reason; it does not raise and does not return numbers.

## How it works

![Architecture](docs/report/figures/architecture.png)

1. Thermodynamics first: two published parameter sets are tested on other laboratories' data, with limits set beforehand.
2. The column is one equation system. The membrane follows from a fitted flux law, the cost from a sourced cost basis.
3. A solver's "optimal" is not trusted. `fabchem.verify` recalculates balances, equilibrium, area and cost with separate code.
4. Inputs, tolerances and starting points were committed before the first result. Decisions are recorded in `docs/adr/`.

### Accepted C2 baseline

<!-- c2:readme -->
- Baseline (Marzal 1996 set, 1 atm): 400.1 kg/h at 99.5 wt% IPA, overall IPA recovery 99.53 %, 293.1 kW heating (2.65 MJ per kg IPA).
- Worst normalized mass/component/energy residual over units, column stages and the whole flowsheet: 5.2e-16 (limit 1e-6).
- Cold starts: 10/10, 10/10 for the two parameter sets. Scenarios: 23/30 succeed; the others are kept as failures.
- Switching to the Barbieri 2024 set changes total heating by +9.3 kW (+3.2 %). At 1 atm both sets are outside their fitted pressure, so both runs are labelled extrapolated.
<!-- /c2:readme -->

Details, residuals and failures: `docs/c2-gate-evidence.md`.

## Repository layout

```text
src/fabchem/      # property package config, flowsheet builders, service layer — no UI logic
app/              # Streamlit dashboard; calls simulate()/optimize() only, never touches Pyomo vars directly
configs/          # feed scenarios, cost_basis, NRTL parameter sets (versioned)
tests/unit/       # fast, no network — single function / formula tests
tests/validation/ # VLE dataset comparison, balance/residual checks, solver-availability checks
cases/            # frozen case-study inputs, results, figures, short conclusions
docs/             # architecture notes, ADRs, model-basis memo, report source, interview pack
evidence/         # machine-readable validation-summary + run manifests
scripts/          # reproduce_cases, export_figures, build_report
```

## Commands

```bash
make setup     # create venv, install pinned deps from requirements.lock + project (does NOT install IDAES binary extensions — see docs/adr/0001)
make lock      # regenerate requirements.lock from pyproject.toml (uv)
make test      # fast unit tests, no network — PR gate
make validate  # run engineering validation, write evidence/validation-summary.json
make evidence-c2  # rebuild evidence/c2-*.json and the generated tables (needs IPOPT)
make evidence-c3  # rebuild evidence/c3-*.json and docs/c3-gate-evidence.md (needs IPOPT)
make cases     # rebuild the three frozen cases (needs IPOPT, about 2 min)
make check-cases  # solve the cases again and compare with the committed results
make app       # run the Streamlit dashboard
make report    # build the technical report from evidence + cases only
make release-files  # report PDF, checksum, license list, SBOM
```

Docker/Linux is the reference runtime for anything solver-related (`Dockerfile`; default
command `scripts/container_smoke.py`). The image was first built and smoke-tested by the manual
`docker-smoke` job in `.github/workflows/solver.yml` (GitHub Actions run 47052595990 (2026-12-03)); the base image is pinned by
digest. macOS/Windows
are development-only environments and IDAES binary extension availability is
not guaranteed there (section 5.6 of the Overview doc).

## Status against the roadmap

| Gate | Deliverable | Status |
|---|---|---|
| P0 | Repo skeleton, ADR template, CI empty-run | ✅ this commit |
| C1 | Thermo spike: IPA/water VLE match, NRTL provenance, solver smoke test | Closed out by owner decision (2026-12-24): Gates A and C pass, **Gate B stays FAIL** as a data-quality finding; both Barbieri 2024 and Marzal 1996 are carried as sensitivity inputs. `docs/c1-gate-evidence.md` |
| C2 | Baseline flowsheet, mass/energy closure | ✅ accepted by the owner (2026-12-24); limits and open items in `docs/c2-gate-evidence.md`, ADR 0002, ADR 0003 |
| C3 | Optimization + TEA | ✅ accepted by the owner (2026-12-24); limits and open items in `docs/c3-gate-evidence.md`, ADR 0004, ADR 0005 |
| C4 | Dashboard + 3 cases | ✅ accepted by the owner (2026-12-24): `docs/c4-gate-evidence.md`, ADR 0006 |
| C5 | v1.0.0 release | Release commit prepared, waiting for the owner's acceptance and tag: `docs/c5-gate-evidence.md` |

## Non-goals (v1)

Rigorous adsorption/membrane design for the dehydration stage (uses a
reduced-order separator, explicitly labeled as such), integer tray-count
optimization, Class 3/industrial-grade cost estimates. See the risk table in
the Overview doc for what gets cut first if a gate slips.

## License

MIT — see `LICENSE`.
