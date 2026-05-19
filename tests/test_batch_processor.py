from __future__ import annotations

import csv
import io
import zipfile

from src.batch_processor import (
    create_zip_output,
    generate_definitions_from_batch,
    load_batch_file,
    write_result_csv,
)
from src.json_loader import load_json_file
from tests.conftest import SAMPLE_BATCH, SAMPLE_RELEASE


def test_batch_processor_generates_definitions_from_sample_csv():
    template = load_json_file(SAMPLE_RELEASE)
    batch = load_batch_file(SAMPLE_BATCH)

    generation = generate_definitions_from_batch(template, batch)

    assert len(generation["definitions"]) == 2
    first = generation["definitions"][0]["definition"]
    assert first["name"] == "Demo Web Dev"
    assert first["artifacts"][0]["definitionReference"]["definition"]["id"] == "101"
    assert first["environments"][0]["name"] == "Dev"
    assert first["environments"][0]["deployPhases"][0]["deploymentInput"]["queueId"] == 8
    assert first["environments"][0]["deployPhases"][0]["workflowTasks"][0]["inputs"]["ConnectedServiceNameARM"] == "svc-dev"
    assert generation["results"][0]["status"] == "passed"


def test_batch_processor_writes_result_csv(tmp_path):
    template = load_json_file(SAMPLE_RELEASE)
    batch = load_batch_file(SAMPLE_BATCH)
    generation = generate_definitions_from_batch(template, batch)

    output = write_result_csv(generation["results"], tmp_path / "result.csv")

    with output.open(encoding="utf-8", newline="") as csvfile:
        rows = list(csv.DictReader(csvfile))
    assert len(rows) == 2
    assert rows[0]["new_release_name"] == "Demo Web Dev"
    assert rows[0]["status"] == "passed"


def test_batch_processor_creates_zip_with_expected_files():
    template = load_json_file(SAMPLE_RELEASE)
    batch = load_batch_file(SAMPLE_BATCH)
    generation = generate_definitions_from_batch(template, batch)

    zip_bytes = create_zip_output(generation)

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as archive:
        names = archive.namelist()
    assert "result.csv" in names
    assert "validation_report.csv" in names
    assert any(name.startswith("generated_jsons/") and name.endswith(".json") for name in names)

