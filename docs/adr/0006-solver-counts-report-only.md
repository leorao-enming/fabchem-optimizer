# ADR 0006: three solver counts are reported, not compared exactly

- **Status:** accepted by the owner on 2026-12-24 (choice delegated to the recommended option). **This relaxes a check after it failed.**
- **Date:** 2026-12-24
- **Gate:** C5

## Context

`make check-cases` solves the three cases again and compares 117 KPIs with the committed ones. Its first run outside
macOS (GitHub Actions 51528496988, commit `22af60d`) failed on three of them:

| KPI | macOS | Linux runner | Container |
|---|---|---|---|
| `verified_starts` | 7 | 8 | 7 |
| `map_iteration_limit` | 6 | 6 | 5 |
| `surface_points_without_result` | 1 | 1 | 0 |

All three count solves that end at the iteration limit. The two Linux environments differ from each other too. Every
cost, energy, composition and design-count KPI agreed within the rule. Floating-point differences are the likely cause;
this was not isolated.

## Decision

- These three KPIs, by name, are printed when they differ and no longer fail the comparison.
- `verified_starts` must still reach the minimum frozen for C3 (5).
- Nothing else changes: relative tolerance 1e-5 for the other numbers, exact equality for the other counts (such as valid
  designs in the map), all frozen configurations, all scenarios. The committed macOS values stay as they are.

## Consequences

- A solver that gets worse at the hard points is no longer caught by this comparison, only shown in its output.
- The first run stays recorded as failed in `docs/c5-gate-evidence.md`.

## Alternatives considered

- **Keep exact equality**: the check then fails on machines where the engineering results agree.
- **Raise the iteration limit**: changes the solver settings behind all committed results, and may only move the problem.
- **Commit separate values per platform**: the two Linux environments already differ.

## Rollback trigger

If any KPI outside these three differs between machines, investigate it; do not extend the list.
