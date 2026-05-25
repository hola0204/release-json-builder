from __future__ import annotations

from copy import deepcopy

from src.json_loader import load_json_file
from src.json_transformer import apply_batch_row
from src.smart_mapper import (
    build_quick_edit_row,
    get_quick_edit_defaults,
    get_template_insights,
    summarize_common_changes,
)
from tests.conftest import PROJECT_ROOT, SAMPLE_RELEASE


FACTORY_SAMPLE = PROJECT_ROOT / "samples" / "sample_factory_release_export.json"


def test_template_insights_detects_app_service():
    definition = load_json_file(SAMPLE_RELEASE)

    insights = get_template_insights(definition)

    assert insights["artifact_count"] == 1
    assert insights["stage_count"] == 1
    assert insights["task_families"]["Azure App Service"] >= 1
    assert insights["complexity_score"] > 0


def test_template_insights_detects_kubernetes():
    definition = load_json_file(FACTORY_SAMPLE)

    insights = get_template_insights(definition)

    assert insights["task_families"]["Kubernetes / Helm"] >= 1
    assert any("Kubernetes" in warning for warning in insights["warnings"])


def test_quick_edit_defaults_extracts_kubernetes_fields():
    definition = load_json_file(FACTORY_SAMPLE)

    defaults = get_quick_edit_defaults(definition)

    assert defaults["kubernetes_service_connection_id"] == "jk8s-dev-service-connection"
    assert defaults["namespace"] == "mes-dev"
    assert defaults["container_image"] == "factoryacr.azurecr.io/mes-api:$(Build.BuildNumber)"


def test_quick_edit_row_updates_kubernetes_fields_and_summarizes_changes():
    definition = load_json_file(FACTORY_SAMPLE)
    row = build_quick_edit_row(
        {
            "new_release_name": "MES API QA",
            "stage_name": "QA",
            "queue_id": "16",
            "kubernetes_service_connection_id": "jk8s-qa-service-connection",
            "namespace": "mes-qa",
            "container_image": "factoryacr.azurecr.io/mes-api:qa",
        }
    )

    updated = apply_batch_row(definition, row)
    changes = summarize_common_changes(definition, updated)
    task_inputs = updated["environments"][0]["deployPhases"][0]["workflowTasks"][1]["inputs"]

    assert updated["name"] == "MES API QA"
    assert updated["environments"][0]["name"] == "QA"
    assert updated["environments"][0]["deployPhases"][0]["deploymentInput"]["queueId"] == 16
    assert task_inputs["kubernetesServiceEndpoint"] == "jk8s-qa-service-connection"
    assert task_inputs["namespace"] == "mes-qa"
    assert task_inputs["containers"] == "factoryacr.azurecr.io/mes-api:qa"
    assert any(change["field"] == "Kubernetes namespace" for change in changes)


def test_quick_defaults_use_selected_environment_index_without_stage_overwrite():
    definition = load_json_file(SAMPLE_RELEASE)
    definition["environments"].append(deepcopy(definition["environments"][0]))
    definition["environments"][1]["name"] = "QA"
    definition["environments"][1]["deployPhases"][0]["deploymentInput"]["queueId"] = 99
    definition["environments"][1]["deployPhases"][0]["workflowTasks"][0]["inputs"][
        "WebAppName"
    ] = "qa-web"

    defaults = get_quick_edit_defaults(definition, artifact_index=0, environment_index=1)
    row = build_quick_edit_row(defaults)
    updated = apply_batch_row(definition, row)
    changes = summarize_common_changes(
        definition,
        updated,
        artifact_index=0,
        environment_index=1,
    )

    assert defaults["stage_name"] == "QA"
    assert defaults["queue_id"] == 99
    assert defaults["web_app_name"] == "qa-web"
    assert updated["environments"][0]["name"] == "Dev"
    assert updated["environments"][1]["name"] == "QA"
    assert not any(change["field"] == "Stage name" for change in changes)


def test_quick_defaults_use_selected_artifact_index_without_alias_overwrite():
    definition = load_json_file(SAMPLE_RELEASE)
    definition["artifacts"].append(deepcopy(definition["artifacts"][0]))
    definition["artifacts"][1]["alias"] = "_second-ci"
    definition["artifacts"][1]["definitionReference"]["definition"]["id"] = "900"

    defaults = get_quick_edit_defaults(definition, artifact_index=1, environment_index=0)
    row = build_quick_edit_row(defaults)
    updated = apply_batch_row(definition, row)
    changes = summarize_common_changes(
        definition,
        updated,
        artifact_index=1,
        environment_index=0,
    )

    assert defaults["artifact_alias"] == "_second-ci"
    assert defaults["build_definition_id"] == "900"
    assert updated["artifacts"][0]["alias"] == "_demo-ci"
    assert updated["artifacts"][1]["alias"] == "_second-ci"
    assert updated["artifacts"][1]["definitionReference"]["definition"]["id"] == "900"
    assert not any(change["field"] == "Artifact alias" for change in changes)
