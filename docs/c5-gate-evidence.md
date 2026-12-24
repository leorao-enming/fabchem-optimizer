# C5 gate evidence: release material

**Status: prepared, not released.** Several items need the owner; see `docs/release/v1.0.0-checklist.md`.

| Requirement (Overview 3, 7, 9) | State | Evidence |
|---|---|---|
| README, quick start | ready | `README.md` |
| Report, 8-15 pages, given structure | ready: about 11 pages plus appendix | `docs/report/report.pdf` |
| Headline numbers traceable | ready | report Appendix B; `tests/unit/test_c5_release.py` |
| Architecture diagram | ready | `docs/report/figures/architecture.png` |
| PDF checksum, case manifests | ready | `docs/release/SHA256SUMS`, `cases/*/manifest.json` |
| Frozen dependencies, license list, SBOM | ready | `requirements.lock`, `docs/release/licenses.md`, `sbom.json` |
| CHANGELOG, release notes | ready (notes are a draft) | `CHANGELOG.md`, `docs/release/release-notes-draft.md` |
| Demo video, 2-3 minutes | **draft** with computer voice | `docs/demo/` |
| Resume bullets, introductions, 12 cards | ready | `docs/interview/` |
| Two rehearsals | **not done**, owner | - |
| Clean run on Linux and in Docker, CI green | **not passed** | run 51528496988, see "First Linux and Docker run" |
| v1.0.0 tag | **not done**, owner | - |
| DWSIM cross-check | moved to post-v1 | ADR 0005 |

## First Linux and Docker run (2026-12-24)

GitHub Actions run 51528496988 on commit `22af60d`. The pull request CI passed. On the Linux runner all 236 tests
passed, none skipped, and both C1 checks passed. The image built and its smoke test passed.
**The case comparison failed in both jobs**, so the run counts as failed:

| Where | KPI | macOS (committed) | There |
|---|---|---|---|
| Linux runner | `baseline-vs-optimized`: `verified_starts` | 7 | 8 |
| Container | `stress-scenarios`: `map_iteration_limit` | 6 | 5 |
| Container | `stress-scenarios`: `surface_points_without_result` | 1 | 0 |

- The other KPIs agree within the comparison rule (relative 1e-5 for costs, energy and compositions): 116 of 117 on
  the runner, 115 of 117 in the container. The number of valid designs in the map is the same.
- All three are counts of solves that end at the iteration limit. The runner and the container also differ from each
  other, so these counts depend on the machine. The likely cause is floating-point differences in hard solves; it was not
  isolated.
- The point 20 wt% IPA, 10 EUR/t steam has no result on macOS but is solved in the container. The missing point is a
  solver failure, not proof that the design is infeasible.
- After this run the owner approved ADR 0006: these three counts are now reported only. This relaxes the check; this run stays recorded as failed.
- The validation summary and the dashboard start were skipped by the failure. The workflow now runs them anyway; the
  job still fails when the comparison fails.
