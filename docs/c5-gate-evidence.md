# C5 gate evidence: release material

**Status: accepted by the owner on 2026-12-24, after the Linux and Docker run of the release passed.** Two items are moved to after the release by owner decision (2026-12-24) and stay open; see `docs/release/v1.0.0-checklist.md`.

| Requirement (Overview 3, 7, 9) | State | Evidence |
|---|---|---|
| README, quick start | ready | `README.md` |
| Report, 8-15 pages, given structure | ready: about 11 pages plus appendix | `docs/report/report.pdf` |
| Headline numbers traceable | ready | report Appendix B; `tests/unit/test_c5_release.py` |
| Architecture diagram | ready | `docs/report/figures/architecture.png` |
| PDF checksum, case manifests | ready | `docs/release/SHA256SUMS`, `cases/*/manifest.json` |
| Frozen dependencies, license list, SBOM | ready | `requirements.lock`, `docs/release/licenses.md`, `sbom.json` |
| CHANGELOG, release notes | ready | `CHANGELOG.md`, `docs/release/release-notes.md` |
| Demo video, 2-3 minutes | **not finished**: silent draft with text; the narrated version is moved to after the release | `docs/demo/` |
| Resume bullets, introductions, 12 cards | ready | `docs/interview/` |
| Two rehearsals | **not done**; moved to after the release | - |
| Clean run on Linux and in Docker, CI green | passed after ADR 0006 relaxed three counts | run 51544693168; first run failed, see below |
| v1.0.0 tag | set on the merge commit of pull request 6 | GitHub release `v1.0.0` |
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

## Later runs (2026-12-24)

| Run | Commit | Comparison rule | Result |
|---|---|---|---|
| 51529681129 | `35cda87` | original | comparison failed in both jobs, on the same three counts only; validation and dashboard start passed |
| 51530463645 | `02f517d` | ADR 0006 | **passed**: 242 tests, C1 checks, 117 KPIs, validation, image build, dashboard start |
| 51534264296 | `17544c6` | ADR 0006 | **passed**: as before, plus all 242 tests and the validation inside the container (clean clone) |
| 51539952119 | `93899f4` | ADR 0006 | **passed**: version 1.0.0 |
| 51544693168 | `c7bd9e3` | ADR 0006 | **passed**: with the silent demo video. After it only the acceptance and release text changed |

- The counts also changed between runs of the same job: the runner gave 8 / 6 / 1 first and 7 / 5 / 0 in the second run (order as in the table above).
- Up to run 51530463645 the container ran only the smoke test, the cases and the dashboard; since run 51534264296 also the tests and the validation.
- Validation took 13 to 15 minutes on the runner, against 2 to 7 on macOS.
