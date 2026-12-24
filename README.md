# fabchem-optimizer

Equation-oriented IPA/water recovery-and-dehydration flowsheet (IDAES + Pyomo),
optimized for minimum total annualized cost, with a screening-level TEA layer.
Built to demonstrate chemical process modeling, thermodynamics, and
techno-economic analysis competency.

**Status: C2 (baseline flowsheet) accepted by the owner on 2026-12-24, with its open items kept open.**
C1 is closed out by owner decision with Gate B kept as FAIL (`docs/c1-gate-evidence.md`). A
baseline flowsheet runs through `simulate(scenario) -> RunResult` and is checked by an
independent verifier. No optimization or cost model exists yet. Nothing in this repo should be
treated as a released result until a `v1.0.0` tag exists.

<!-- c2:readme -->
- Baseline (Marzal 1996 set, 1 atm): 400.1 kg/h at 99.5 wt% IPA, overall IPA recovery 99.53 %, 296.6 kW heating (2.68 MJ per kg IPA).
- Worst normalized mass/component/energy residual over units, column stages and the whole flowsheet: 6.2e-16 (limit 1e-6).
- Cold starts: 10/10, 10/10 for the two parameter sets. Scenarios: 23/30 succeed; the others are kept as failures.
- Switching to the Barbieri 2024 set changes total heating by +9.3 kW (+3.1 %). At 1 atm both sets are outside their fitted pressure, so both runs are labelled extrapolated.
<!-- /c2:readme -->

The dehydration step is a **reduced-order model** (literature pervaporation split), not a rigorous
adsorption or membrane design. Details, residuals, failures and limits: `docs/c2-gate-evidence.md`.

```python
from fabchem.flowsheet import simulate
from fabchem.scenario import Scenario

r = simulate(Scenario.baseline(feed_kg_h=2000.0))
r.status, r.kpis, r.streams, r.verification["passed"]
```

## What this project demonstrates

- Staged-fidelity modeling: NRTL property model validated against public VLE
  data *before* any flowsheet/optimization work is allowed to start
- Equation-oriented flowsheeting (IDAES) and NLP optimization (Pyomo/IPOPT)
  with independent re-verification of every "optimal" result — solver
  termination status is never treated as engineering validation on its own
- Screening-level TEA with honest cost-basis provenance
- Rigorous parameter provenance: multi-source NRTL comparison + sensitivity
  analysis, cross-check against a newly published (2024) VLE dataset,
  Monte Carlo uncertainty quantification instead of point-estimate cost
  numbers, and independent cross-validation against DWSIM — see
  `FabChem 差异化维度选择.md` in the planning vault for why

## C0 feasibility spike: done (GO) — read its findings before writing flowsheet code

Per the Overview doc's risk table, IDAES/IPOPT environment stability is the
single highest-risk item in this project and was validated *first*.
`docs/adr/0001-c0-feasibility-spike.md` records **GO** (2026-10-07): the stack
solves an NRTL flash reliably on Windows 11 and a Debian 12 container. It also
records seven findings that C1/C2 must respect — notably that IDAES's default
initialization and default smoothing are not safe near the IPA/water azeotrope,
and that an IPOPT `optimal` status must always be re-checked independently. The
spike used placeholder NRTL parameters, so it says nothing about IPA/water
thermodynamics; that is Gate C1. To re-run it: `idaes get-extensions` then
`python scripts/c0_flash_spike.py`.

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
make cases     # rebuild all frozen case tables/figures from configs
make app       # run the Streamlit dashboard
make report    # build the technical report from evidence + cases only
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
| C3 | Optimization + TEA | ⬜ not started |
| C4 | Scenarios + demo + 3 cases | ⬜ not started |
| C5 | v1.0.0 release | ⬜ not started |

## Non-goals (v1)

Rigorous adsorption/membrane design for the dehydration stage (uses a
reduced-order separator, explicitly labeled as such), integer tray-count
optimization, Class 3/industrial-grade cost estimates. See the risk table in
the Overview doc for what gets cut first if a gate slips.

## License

MIT — see `LICENSE`.
