from __future__ import annotations

from typing import Any

from .models import ValidationResult


def validate_required_fields(definition: dict[str, Any]) -> ValidationResult:
    """檢查最基本欄位，這些欄位缺少時通常不適合產生新 definition。"""

    result = ValidationResult()
    if not isinstance(definition, dict):
        result.add_error("Release definition must be a JSON object.")
        return result
    for field in ("name", "path", "releaseNameFormat"):
        if definition.get(field) in (None, ""):
            result.add_error(f"Missing required field: {field}")
    if "description" not in definition:
        result.add_warning("description is missing; Azure DevOps allows it, but review output.")
    return result


def validate_artifacts(definition: dict[str, Any]) -> ValidationResult:
    """檢查 artifacts 是否存在，以及常見欄位是否可讀。"""

    result = ValidationResult()
    artifacts = definition.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        result.add_error("Missing artifacts.")
        return result
    for index, artifact in enumerate(artifacts):
        if not isinstance(artifact, dict):
            result.add_warning(f"Artifact #{index + 1} is not an object.")
            continue
        if artifact.get("alias") in (None, ""):
            result.add_warning(f"Artifact #{index + 1} is missing alias.")
        if artifact.get("type") in (None, ""):
            result.add_warning(f"Artifact #{index + 1} is missing type.")
        if not isinstance(artifact.get("definitionReference", {}), dict):
            result.add_warning(f"Artifact #{index + 1} has invalid definitionReference.")
    return result


def validate_environments(definition: dict[str, Any]) -> ValidationResult:
    """檢查 Classic Release 的 Stage，也就是 JSON 裡的 environments。"""

    result = ValidationResult()
    environments = definition.get("environments")
    if not isinstance(environments, list) or not environments:
        result.add_error("Missing environments.")
        return result
    for env_index, environment in enumerate(environments):
        if not isinstance(environment, dict):
            result.add_warning(f"Environment #{env_index + 1} is not an object.")
            continue
        name = environment.get("name") or f"#{env_index + 1}"
        if environment.get("name") in (None, ""):
            result.add_warning(f"Environment {name} is missing name.")
        deploy_phases = environment.get("deployPhases")
        if not isinstance(deploy_phases, list) or not deploy_phases:
            result.add_warning(f"Environment {name} has no deployPhases.")
            continue
        for phase_index, phase in enumerate(deploy_phases):
            if not isinstance(phase, dict):
                result.add_warning(f"Environment {name} phase #{phase_index + 1} is invalid.")
                continue
            deployment_input = phase.get("deploymentInput") or {}
            if not isinstance(deployment_input, dict) or deployment_input.get("queueId") in (
                None,
                "",
            ):
                result.add_warning(
                    f"Environment {name} phase #{phase_index + 1} is missing queueId."
                )
            workflow_tasks = phase.get("workflowTasks")
            if not isinstance(workflow_tasks, list) or not workflow_tasks:
                result.add_warning(
                    f"Environment {name} phase #{phase_index + 1} has no workflowTasks."
                )
    return result


def validate_task_inputs(definition: dict[str, Any]) -> ValidationResult:
    """檢查 workflowTasks.inputs 是否是可處理的 dict 結構。"""

    result = ValidationResult()
    environments = definition.get("environments") or []
    if not isinstance(environments, list):
        result.add_warning("environments is not a list; task input validation skipped.")
        return result

    for env_index, environment in enumerate(environments):
        if not isinstance(environment, dict):
            continue
        env_name = environment.get("name") or f"#{env_index + 1}"
        for phase_index, phase in enumerate(environment.get("deployPhases") or []):
            if not isinstance(phase, dict):
                continue
            for task_index, task in enumerate(phase.get("workflowTasks") or []):
                if not isinstance(task, dict):
                    result.add_warning(
                        f"{env_name} phase #{phase_index + 1} task #{task_index + 1} is invalid."
                    )
                    continue
                if task.get("name") in (None, ""):
                    result.add_warning(
                        f"{env_name} phase #{phase_index + 1} task #{task_index + 1} has no name."
                    )
                if "inputs" not in task:
                    result.add_warning(
                        f"{env_name} task {task.get('name', task_index + 1)} has no inputs."
                    )
                elif not isinstance(task.get("inputs"), dict):
                    result.add_warning(
                        f"{env_name} task {task.get('name', task_index + 1)} inputs is not an object."
                    )
    return result


def validate_release_definition(definition: dict[str, Any]) -> dict[str, Any]:
    """整合所有 validator，回傳 GUI 好顯示的 dict。"""

    result = ValidationResult()
    for validator in (
        validate_required_fields,
        validate_artifacts,
        validate_environments,
        validate_task_inputs,
    ):
        result.extend(validator(definition))
    return result.to_dict()
