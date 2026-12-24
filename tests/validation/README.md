# Validation tests

VLE dataset comparisons, mass/energy balance residual checks, solver
availability/termination checks — not ordinary unit tests. Each test in this
directory should be traceable to a specific acceptance-criterion bullet in
`FabTwin & FabChem Overview.md` section 5.6.

These tests need IPOPT and are skipped without it.
