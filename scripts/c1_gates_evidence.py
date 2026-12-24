"""Write evidence/c1-gates.json: the frozen C1 gates and in-sample fits as data for the report.

Same functions, data and limits as c1_nrtl_crosscheck.py and c1_gate_c.py; nothing is re-judged.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import c1_gate_c as gc  # noqa: E402
import c1_nrtl_crosscheck as cc  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "evidence" / "c1-gates.json"


def main() -> int:
    marzal, m_alpha = cc.tau_marzal, cc.MARZAL_ALPHA
    barbieri, b_alpha = cc.tau_barbieri, cc.BARBIERI_ALPHA
    cases = [
        ("A", "Barbieri 2024", "Marzal 1996, 60 kPa", "marzal1996_60kpa", barbieri, b_alpha),
        ("B", "Marzal 1996 (60 kPa)", "Barbieri 2024, 60 kPa", "barbieri2024_60kpa", marzal(60),
         m_alpha),
        ("C1", "Marzal 1996 (100 kPa)", "Lin & Tu 2014, 101.3 kPa", "lintu2014_101kpa",
         marzal(100), m_alpha),
        ("C2", "Barbieri 2024 (extrapolated)", "Lin & Tu 2014, 101.3 kPa", "lintu2014_101kpa",
         barbieri, b_alpha),
    ]  # fmt: skip
    gates = []
    for gate, params, data, file, tau, alpha in cases:
        rows = cc.load(file + ".csv")
        dT, dy = cc.evaluate(rows, tau, alpha, cc.psat_wagner)
        ok = dT <= gc.MAD_T_LIMIT and dy <= gc.MAD_Y_LIMIT
        gates.append(
            {
                "gate": gate,
                "parameters": params,
                "data": data,
                "points": len(rows),
                "mad_T_K": float(dT),
                "mad_y_ipa": float(dy),
                "passed": bool(ok),
            }
        )
    limits = {"mad_T_K": gc.MAD_T_LIMIT, "mad_y_ipa": gc.MAD_Y_LIMIT}
    OUT.write_text(json.dumps({"limits": limits, "gates": gates}, indent=1) + "\n", "utf-8")
    for g in gates:
        print(g)
    return 0


if __name__ == "__main__":
    sys.exit(main())
