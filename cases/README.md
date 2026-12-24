# Cases

Three frozen case studies, written by `make cases` from `configs/cases/` and never edited by hand. Each folder has
`README.md` (conclusion and figures), `manifest.json` (origin and key results), `results.json`, `results.csv` and `figures/`.

- `validated-baseline/`
- `baseline-vs-optimized/` (includes the Monte Carlo runs and the second parameter set)
- `stress-scenarios/`

`make check-cases` solves everything again and compares it with the manifests. The comparison with published costs is in
`evidence/c3-literature.json` and `docs/c3-gate-evidence.md`. The DWSIM cross-check is postponed to after v1.
