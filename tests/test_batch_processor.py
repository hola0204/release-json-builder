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
from tests.conftest import PROJECT_ROOT, SAMPLE_BATCH, SAMPLE_RELEASE


FACTORY_BATCH = PROJECT_ROOT / "samples" / "sample_factory_batch.csv"
FACTORY_RELEASE = PROJECT_ROOT / "samples" / "sample_factory_release_export.json"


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


def test_batch_processor_generates_kubernetes_definitions():
    template = load_json_file(FACTORY_RELEASE)
    batch = load_batch_file(FACTORY_BATCH)

    generation = generate_definitions_from_batch(template, batch)
    first = generation["definitions"][0]["definition"]
    inputs = first["environments"][0]["deployPhases"][0]["workflowTasks"][1]["inputs"]

    assert first["name"] == "MES API DEV"
    assert inputs["kubernetesServiceEndpoint"] == "jk8s-dev-service-connection"
    assert inputs["namespace"] == "mes-dev"
    assert inputs["containers"] == "factoryacr.azurecr.io/mes-api:$(Build.BuildNumber)"
    assert generation["results"][0]["status"] == "passed"


def test_batch_file_preserves_string_like_values(tmp_path):
    csv_path = tmp_path / "batch.csv"
    csv_path.write_text(
        "\n".join(
            [
                "new_release_name,app_name,namespace,container_image,release_note",
                "Release 00123,00123,ns-00123,factory/app:00123,00123",
            ]
        ),
        encoding="utf-8",
    )

    batch = load_batch_file(csv_path)

    assert batch.loc[0, "app_name"] == "00123"
    assert batch.loc[0, "namespace"] == "ns-00123"
    assert batch.loc[0, "container_image"] == "factory/app:00123"
    assert batch.loc[0, "release_note"] == "00123"


def test_batch_generation_preserves_release_variable_and_k8s_strings(tmp_path):
    template = load_json_file(FACTORY_RELEASE)
    csv_path = tmp_path / "batch.csv"
    csv_path.write_text(
        "\n".join(
            [
                "new_release_name,environment_index,app_name,namespace,container_image",
                "Release 00123,0,00123,ns-00123,factory/app:00123",
            ]
        ),
        encoding="utf-8",
    )
    batch = load_batch_file(csv_path)

    generation = generate_definitions_from_batch(template, batch)
    definition = generation["definitions"][0]["definition"]
    inputs = definition["environments"][0]["deployPhases"][0]["workflowTasks"][1]["inputs"]

    assert definition["variables"]["app_name"]["value"] == "00123"
    assert inputs["namespace"] == "ns-00123"
    assert inputs["containers"] == "factory/app:00123"
