from __future__ import annotations

from src.json_loader import load_json_file, save_json_file, validate_json_format
from tests.conftest import SAMPLE_RELEASE


def test_load_sample_release_export_json(tmp_path):
    definition = load_json_file(SAMPLE_RELEASE)

    assert definition["name"] == "Sample Classic Release"
    assert definition["artifacts"][0]["alias"] == "_demo-ci"

    output = save_json_file(definition, tmp_path / "copy.json")
    assert output.exists()


def test_validate_json_format():
    assert validate_json_format(SAMPLE_RELEASE) == (True, "JSON format is valid.")

    ok, message = validate_json_format(b"{broken")
    assert ok is False
    assert "Invalid JSON" in message

