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
| Clean run on Linux and in Docker, CI green | **not done**, needs a push | `.github/workflows/solver.yml` is prepared |
| v1.0.0 tag | **not done**, owner | - |
| DWSIM cross-check | moved to post-v1 | ADR 0005 |
