"""P0 smoke test — proves the package installs and CI is wired correctly.

Delete this once real unit tests exist for C1 (property model) modules.
"""

import tomllib
from pathlib import Path

import fabchem


def test_package_has_version():
    text = (Path(__file__).resolve().parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    assert fabchem.__version__ == tomllib.loads(text)["project"]["version"]
