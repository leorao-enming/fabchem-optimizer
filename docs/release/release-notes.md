# fabchem-optimizer v1.0.0: release notes

These notes apply once the tag `v1.0.0` exists.

**What it is.** A screening-level model for recovering 99.5 wt% isopropanol from a wet solvent stream: distillation below the
azeotrope, then a reduced-order membrane model, with optimization, cost estimate and uncertainty.

**Contents**

- `simulate(scenario)` and `optimize(scenario, objective)`, each result checked by an independent verifier
- Two published NRTL parameter sets, tested against data of other laboratories
- Cost model with sources and ranges for every value, 5,000-draw Monte Carlo
- Three frozen cases with manifest, data, figures and conclusion (`cases/`)
- Dashboard with four pages, technical report (PDF), silent draft demo video, interview package
- Lock file, license list, SBOM, PDF checksum

**Main results.** Baseline 293 kW heating and 99.53 % recovery. The optimum costs 13.8 k€/yr (2.3 %) less. The cost itself is
uncertain between 519 and 778 k€/yr (5-95 %).

**Known limits**

- One of four vapor-liquid checks fails (Gate B) and is reported as failed.
- Membrane model: five published rows, 130 °C, 20 mbar, product up to 99.5 wt% only.
- 20 trays are assumed; about 12 look cheaper in this cost model.
- Three solver counts depend on the machine and are reported, not compared (ADR 0006).
- No plant data. The DWSIM cross-check is postponed to after v1.

**Not finished in this release** (owner decision, 2026-12-24)

- The demo video is a silent draft with text. A version with the owner's narration follows later.
- The two interview rehearsals have not been done.

**Note.** Most of the code was written with an AI assistant under the owner's direction.
