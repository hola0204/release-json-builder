from __future__ import annotations

from src.json_loader import load_json_file
from src.json_parser import (
    parse_artifacts,
    parse_basic_settings,
    parse_environment_variables,
    parse_environments,
    parse_release_variables,
    parse_task_inputs,
)
from tests.conftest import SAMPLE_RELEASE


def test_parse_basic_settings():
    definition = load_json_file(SAMPLE_RELEASE)

    basic = parse_basic_settings(definition)

    assert basic["name"] == "Sample Classic Release"
    assert basic["path"] == "\\Internal\\Apps"
    assert basic["releaseNameFormat"] == "$(Build.BuildNumber)-$(rev:r)"
    assert "Sample Azure DevOps" in basic["description"]


def test_parse_artifacts():
    definition = load_json_file(SAMPLE_RELEASE)

    artifacts = parse_artifacts(definition)

    assert len(artifacts) == 1
    assert artifacts[0]["alias"] == "_demo-ci"
    assert artifacts[0]["type"] == "Build"
    assert artifacts[0]["build_definition_id"] == "42"
    assert artifacts[0]["project_id"] == "11111111-1111-1111-1111-111111111111"


def test_parse_environments_and_variables():
    definition = load_json_file(SAMPLE_RELEASE)

    environments = parse_environments(definition)
    release_vars = parse_release_variables(definition)
    env_vars = parse_environment_variables(definition)

    assert environments[0]["environment_name"] == "Dev"
    assert environments[0]["rank"] == 1
    assert environments[0]["queueId"] == 7
    assert any(row["variable_name"] == "app_name" for row in release_vars)
    assert any(row["variable_name"] == "resource_group" for row in env_vars)


def test_parse_workflow_task_inputs():
    definition = load_json_file(SAMPLE_RELEASE)

    task_inputs = parse_task_inputs(definition)

    assert len(task_inputs) >= 6
    web_app = next(row for row in task_inputs if row["input_key"] == "WebAppName")
    assert web_app["stage"] == "Dev"
    assert web_app["phase"] == "Agent phase"
    assert web_app["task_name"] == "Azure App Service Deploy"
    assert web_app["input_value"] == "demo-web-dev"

