.PHONY: setup lock test validate evidence-c2 evidence-c3 cases app check-cases report release-files demo clean

VENV := .venv
ifeq ($(OS),Windows_NT)
  PY := $(VENV)/Scripts/python.exe
else
  PY := $(VENV)/bin/python
endif

setup:
	python -m venv $(VENV)
	$(PY) -m pip install --upgrade pip
	$(PY) -m pip install -r requirements.lock
	$(PY) -m pip install -e . --no-deps
	@echo "Installed from requirements.lock (regenerate: make lock)."
	@echo "NOTE: IDAES binary extensions (incl. IPOPT) are NOT installed by this"
	@echo "target. Run 'idaes get-extensions' separately and see docs/adr/0001"
	@echo "before relying on solver-dependent commands locally."

lock:
	$(PY) -m pip install uv
	$(PY) -m uv pip compile pyproject.toml --extra dev --universal --python-version 3.11 -o requirements.lock

test:
	$(PY) -m pytest tests/unit -q

validate:
	$(PY) scripts/validate.py

# Gate C2 evidence JSON + the generated tables in docs and README (needs IPOPT)
evidence-c2:
	$(PY) scripts/c2_evidence.py
	$(PY) scripts/c2_report.py

# Gate C3 evidence JSON + docs/c3-gate-evidence.md (needs IPOPT, about 1 minute)
evidence-c3:
	$(PY) scripts/c3_evidence.py
	$(PY) scripts/c3_report.py

cases:
	$(PY) scripts/reproduce_cases.py

app:
	$(PY) -m streamlit run app/main.py

# Solve the cases again and compare with the committed KPIs; writes nothing
check-cases:
	$(PY) scripts/reproduce_cases.py --check

report:
	$(PY) scripts/export_figures.py
	$(PY) scripts/build_report.py

# Report PDF with checksum (needs Chrome), license list, SBOM
release-files: report
	$(PY) scripts/build_report.py --pdf
	$(PY) scripts/release_inventory.py

# Draft demo video from the running app (macOS: Chrome, node, ffmpeg, say)
demo:
	$(PY) scripts/build_demo.py

clean:
	rm -rf $(VENV) .pytest_cache .mypy_cache .ruff_cache
