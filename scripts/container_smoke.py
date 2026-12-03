"""Solver smoke test for the release reference runtime (Dockerfile default command).

Builds one T-dependent NRTL flash (Barbieri 2024 set, 60 kPa, z_IPA = 0.4, temperature at the
middle of the two-phase window), initializes it with fabchem.nrtl_start, solves with IPOPT and
checks the answer against the independent reference (`nrtl_start.is_valid`: IPOPT optimal AND
physical AND agreement to 1e-5; an IPOPT "optimal" alone is not a pass, ADR 0001 Finding 2).

Prints the solver version and termination condition. Exit 0 only if the state is valid.
This checks the solver stack in the container; it is not the C1 VLE gate.
"""

from __future__ import annotations

import sys

from fabchem import ipa_water as w
from fabchem.nrtl_start import agreement, initialize_flash, is_valid, state_summary
from fabchem.nrtl_tdep import build_flash_model

P = 60e3
Z_IPA = 0.4


def main() -> int:
    import idaes  # noqa: F401  (puts the IDAES extensions directory on PATH)
    from pyomo.environ import SolverFactory

    version = SolverFactory("ipopt").version()
    if not version:
        print("FAIL: ipopt is not runnable (missing shared libraries or extensions?)")
        return 1
    print("solver: ipopt", ".".join(str(v) for v in version))

    nrtl = w.BARBIERI_2024
    t_bub, _ = w.bubble(Z_IPA, P, nrtl)
    t_dew, _ = w.dew(Z_IPA, P, nrtl)
    T = 0.5 * (t_bub + t_dew)
    print(f"case: {nrtl.key}, P = {P / 1e3:.0f} kPa, z_IPA = {Z_IPA}, T = {T:.3f} K")
    print(f"window: T_bubble = {t_bub:.3f} K, T_dew = {t_dew:.3f} K")

    m, st = build_flash_model(nrtl, T, P, Z_IPA)
    r = initialize_flash(m, st, nrtl)
    solved = state_summary(st)
    valid = is_valid(r["termination_condition"], solved, r["reference"])
    print("termination:", r["termination_condition"], "| iterations:", r["ipopt_iterations"])
    print(f"V = {solved['V']:.6f}, agreement with reference: {agreement(solved, r['reference'])}")
    print("RESULT:", "PASS" if valid else "FAIL")
    return 0 if valid else 1


if __name__ == "__main__":
    sys.exit(main())
