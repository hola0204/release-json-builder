from __future__ import annotations

from src.json_loader import load_json_file
from src.validator import validate_release_definition
from tests.conftest import SAMPLE_RELEASE


def test_validate_release_definition_passes_sample():
    definition = load_json_file(SAMPLE_RELEASE)

    result = validate_release_definition(definition)

    assert result["passed"] is True
    assert result["errors"] == []


def test_validate_release_definition_detects_missing_artifacts_and_environments():
    definition = load_json_file(SAMPLE_RELEASE)
    definition.pop("artifacts")
    definition.pop("environments")

    result = validate_release_definition(definition)

    assert result["passed"] is False
    assert "Missing artifacts." in result["errors"]
    assert "Missing environments." in result["errors"]

