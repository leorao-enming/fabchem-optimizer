"""The case-manifest schema accepts a hand-written fixture and rejects an incomplete one.
The real manifests are checked in test_c4_cases.py."""

import json
from pathlib import Path

import jsonschema

ROOT = Path(__file__).resolve().parent.parent.parent
SCHEMA_PATH = ROOT / "evidence" / "case-manifest.schema.json"
FIXTURE_PATH = Path(__file__).resolve().parent / "fixtures" / "case_manifest_example.json"


def test_hand_written_fixture_conforms_to_case_manifest_schema():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    jsonschema.validate(instance=fixture, schema=schema)


def test_schema_rejects_missing_required_field():
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    fixture = json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))
    del fixture["solver"]
    try:
        jsonschema.validate(instance=fixture, schema=schema)
    except jsonschema.ValidationError:
        return
    raise AssertionError("schema should reject a manifest missing solver")
