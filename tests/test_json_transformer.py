from __future__ import annotations

from copy import deepcopy

from src.json_loader import load_json_file
from src.json_parser import (
    parse_artifacts,
    parse_environment_variables,
    parse_environments,
    parse_release_variables,
    parse_task_inputs,
)
from src.json_transformer import (
    apply_artifact_changes,
    apply_batch_row,
    apply_basic_settings,
    apply_environment_changes,
    apply_task_input_changes,
    apply_variable_changes,
    clean_definition_for_create,
)
from tests.conftest import SAMPLE_RELEASE


def test_modify_release_name_does_not_mutate_original():
    definition = load_json_file(SAMPLE_RELEASE)
    original = deepcopy(definition)

    updated = apply_basic_settings(definition, {"name": "New Release"})

    assert updated["name"] == "New Release"
    assert definition == original
    assert definition["name"] == "Sample Classic Release"


def test_modify_artifact_alias_and_build_definition_id():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_artifacts(definition)
    rows[0]["alias"] = "_new-ci"
    rows[0]["build_definition_id"] = "777"

    updated = apply_artifact_changes(definition, rows)

    artifact = updated["artifacts"][0]
    assert artifact["alias"] == "_new-ci"
    assert artifact["definitionReference"]["definition"]["id"] == "777"
    assert definition["artifacts"][0]["alias"] == "_demo-ci"


def test_modify_stage_name_and_queue_id():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_environments(definition)
    rows[0]["environment_name"] = "QA"
    rows[0]["queueId"] = 22

    updated = apply_environment_changes(definition, rows)

    environment = updated["environments"][0]
    assert environment["name"] == "QA"
    assert environment["deployPhases"][0]["deploymentInput"]["queueId"] == 22


def test_modify_release_variable():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_release_variables(definition)
    app_row = next(row for row in rows if row["variable_name"] == "app_name")
    app_row["value"] = "changed-app"

    updated = apply_variable_changes(definition, rows)

    assert updated["variables"]["app_name"]["value"] == "changed-app"
    assert definition["variables"]["app_name"]["value"] == "demo-web"


def test_modify_environment_variable():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_environment_variables(definition)
    rg_row = next(row for row in rows if row["variable_name"] == "resource_group")
    rg_row["value"] = "rg-updated"

    updated = apply_variable_changes(definition, rows)

    assert updated["environments"][0]["variables"]["resource_group"]["value"] == "rg-updated"


def test_modify_task_input():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_task_inputs(definition)
    package_row = next(row for row in rows if row["input_key"] == "Package")
    package_row["input_value"] = "$(System.DefaultWorkingDirectory)/new/drop/app.zip"

    updated = apply_task_input_changes(definition, rows)

    inputs = updated["environments"][0]["deployPhases"][0]["workflowTasks"][0]["inputs"]
    assert inputs["Package"] == "$(System.DefaultWorkingDirectory)/new/drop/app.zip"
    assert (
        definition["environments"][0]["deployPhases"][0]["workflowTasks"][0]["inputs"]["Package"]
        == "$(System.DefaultWorkingDirectory)/_demo-ci/drop/**/*.zip"
    )


def test_boolean_string_values_are_converted_correctly():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_release_variables(definition)
    app_row = next(row for row in rows if row["variable_name"] == "app_name")
    app_row["isSecret"] = "False"
    app_row["allowOverride"] = "0"

    updated = apply_variable_changes(definition, [app_row])

    assert updated["variables"]["app_name"]["isSecret"] is False
    assert updated["variables"]["app_name"]["allowOverride"] is False


def test_boolean_true_and_one_values_are_converted_correctly():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_release_variables(definition)
    env_row = next(row for row in rows if row["variable_name"] == "env_name")
    env_row["isSecret"] = "true"
    env_row["allowOverride"] = "1"

    updated = apply_variable_changes(definition, [env_row])

    assert updated["variables"]["env_name"]["isSecret"] is True
    assert updated["variables"]["env_name"]["allowOverride"] is True


def test_task_boolean_string_values_are_converted_correctly():
    definition = load_json_file(SAMPLE_RELEASE)
    rows = parse_task_inputs(definition)
    package_row = next(row for row in rows if row["input_key"] == "Package")
    package_row["enabled"] = "False"
    package_row["alwaysRun"] = "true"
    package_row["continueOnError"] = "1"

    updated = apply_task_input_changes(definition, [package_row])
    task = updated["environments"][0]["deployPhases"][0]["workflowTasks"][0]

    assert task["enabled"] is False
    assert task["alwaysRun"] is True
    assert task["continueOnError"] is True


def test_batch_row_environment_index_only_updates_target_stage():
    definition = load_json_file(SAMPLE_RELEASE)
    definition["environments"].append(deepcopy(definition["environments"][0]))
    definition["environments"][1]["name"] = "QA"
    definition["environments"][1]["deployPhases"][0]["deploymentInput"]["queueId"] = 99

    updated = apply_batch_row(
        definition,
        {
            "environment_index": "1",
            "stage_name": "PROD",
            "queue_id": "123",
            "web_app_name": "target-stage-only",
        },
    )

    assert updated["environments"][0]["name"] == "Dev"
    assert updated["environments"][0]["deployPhases"][0]["deploymentInput"]["queueId"] == 7
    assert (
        updated["environments"][0]["deployPhases"][0]["workflowTasks"][0]["inputs"]["WebAppName"]
        == "demo-web-dev"
    )
    assert updated["environments"][1]["name"] == "PROD"
    assert updated["environments"][1]["deployPhases"][0]["deploymentInput"]["queueId"] == 123
    assert (
        updated["environments"][1]["deployPhases"][0]["workflowTasks"][0]["inputs"]["WebAppName"]
        == "target-stage-only"
    )


def test_batch_row_without_environment_index_updates_matching_inputs_in_all_stages():
    definition = load_json_file(SAMPLE_RELEASE)
    definition["environments"].append(deepcopy(definition["environments"][0]))
    definition["environments"][1]["name"] = "QA"
    definition["environments"][1]["deployPhases"][0]["workflowTasks"][0]["inputs"][
        "WebAppName"
    ] = "qa-web"

    updated = apply_batch_row(
        definition,
        {
            "web_app_name": "all-stages-web",
        },
    )

    assert (
        updated["environments"][0]["deployPhases"][0]["workflowTasks"][0]["inputs"]["WebAppName"]
        == "all-stages-web"
    )
    assert (
        updated["environments"][1]["deployPhases"][0]["workflowTasks"][0]["inputs"]["WebAppName"]
        == "all-stages-web"
    )


def test_batch_row_artifact_index_only_updates_target_artifact():
    definition = load_json_file(SAMPLE_RELEASE)
    definition["artifacts"].append(deepcopy(definition["artifacts"][0]))
    definition["artifacts"][1]["alias"] = "_second-ci"
    definition["artifacts"][1]["definitionReference"]["definition"]["id"] = "900"

    updated = apply_batch_row(
        definition,
        {
            "artifact_index": "1",
            "artifact_alias": "_target-ci",
            "build_definition_id": "901",
        },
    )

    assert updated["artifacts"][0]["alias"] == "_demo-ci"
    assert updated["artifacts"][0]["definitionReference"]["definition"]["id"] == "42"
    assert updated["artifacts"][1]["alias"] == "_target-ci"
    assert updated["artifacts"][1]["definitionReference"]["definition"]["id"] == "901"


def test_clean_definition_for_create_removes_export_fields_without_mutating_original():
    definition = load_json_file(SAMPLE_RELEASE)
    original = deepcopy(definition)

    cleaned = clean_definition_for_create(definition)

    for field in ("id", "revision", "url", "_links", "createdBy", "createdOn", "modifiedBy", "modifiedOn", "lastRelease", "projectReference"):
        assert field not in cleaned
    for field in ("id", "badgeUrl", "currentRelease", "deployStep"):
        assert field not in cleaned["environments"][0]
    assert cleaned["environments"][0]["preDeployApprovals"]["approvals"][0]["id"] == 0
    assert cleaned["environments"][0]["postDeployApprovals"]["approvals"][0]["id"] == 0
    assert definition == original
