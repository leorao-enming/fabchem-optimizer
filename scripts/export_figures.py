"""Collect the case figures and draw the architecture diagram into docs/report/figures/."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from case_figures import architecture

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "report" / "figures"


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    architecture(OUT)
    pictures = sorted(ROOT.glob("cases/*/figures/*.png"))
    if not pictures:
        print("no case figures: run `make cases` first", file=sys.stderr)
        return 1
    for p in pictures:
        shutil.copyfile(p, OUT / p.name)
    print(f"{len(pictures) + 1} figures in {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
