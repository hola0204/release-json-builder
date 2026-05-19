from __future__ import annotations

import json
from typing import Any


"""把 Azure DevOps export JSON 攤平成 Streamlit data_editor 可顯示的表格列。

這個 module 只負責「讀取與攤平」，不修改原始 JSON。
真正寫回 JSON 的動作集中在 json_transformer.py，避免讀寫邏輯混在一起。
"""


def _safe_get(mapping: dict[str, Any] | None, key: str, default: Any = "") -> Any:
    if not isinstance(mapping, dict):
        return default
    value = mapping.get(key, default)
    return default if value is None else value


def _json_compact(value: Any) -> str:
    if value in (None, ""):
        return ""
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _definition_ref_id(artifact: dict[str, Any], *names: str) -> str:
    """從 artifact.definitionReference 裡找 id。

    不同 Azure DevOps export 或 task 類型可能用不同 key 名稱，
    所以這裡允許傳入多個候選名稱，例如 definition / buildDefinition。
    """

    definition_reference = artifact.get("definitionReference") or {}
    if not isinstance(definition_reference, dict):
        return ""
    for name in names:
        entry = definition_reference.get(name)
        if isinstance(entry, dict) and entry.get("id") not in (None, ""):
            return str(entry["id"])
    return ""


def parse_basic_settings(definition: dict[str, Any]) -> dict[str, Any]:
    return {
        "name": definition.get("name", ""),
        "path": definition.get("path", ""),
        "releaseNameFormat": definition.get("releaseNameFormat", ""),
        "description": definition.get("description", ""),
    }


def parse_artifacts(definition: dict[str, Any]) -> list[dict[str, Any]]:
    artifacts = definition.get("artifacts") or []
    if not isinstance(artifacts, list):
        return []

    rows: list[dict[str, Any]] = []
    for artifact_index, artifact in enumerate(artifacts):
        if not isinstance(artifact, dict):
            continue
        # artifact_index 是寫回 JSON 時的定位用欄位，不建議讓使用者修改。
        rows.append(
            {
                "artifact_index": artifact_index,
                "alias": artifact.get("alias", ""),
                "type": artifact.get("type", ""),
                "sourceId": artifact.get("sourceId", ""),
                "build_definition_id": _definition_ref_id(
                    artifact,
                    "definition",
                    "buildDefinition",
                    "buildDefinitionId",
                ),
                "project_id": _definition_ref_id(artifact, "project"),
                "definitionReference": _json_compact(
                    artifact.get("definitionReference", {})
                ),
            }
        )
    return rows


def parse_release_variables(definition: dict[str, Any]) -> list[dict[str, Any]]:
    variables = definition.get("variables") or {}
    if not isinstance(variables, dict):
        return []

    rows: list[dict[str, Any]] = []
    for variable_name, value in variables.items():
        # Azure DevOps variable 正常是 {"value": "..."}，但仍容忍純值格式。
        payload = value if isinstance(value, dict) else {"value": value}
        rows.append(
            {
                "scope": "release",
                "variable_name": variable_name,
                "original_variable_name": variable_name,
                "value": payload.get("value", ""),
                "isSecret": bool(payload.get("isSecret", False)),
                "allowOverride": bool(payload.get("allowOverride", False)),
            }
        )
    return rows


def parse_environments(definition: dict[str, Any]) -> list[dict[str, Any]]:
    environments = definition.get("environments") or []
    if not isinstance(environments, list):
        return []

    rows: list[dict[str, Any]] = []
    for environment_index, environment in enumerate(environments):
        if not isinstance(environment, dict):
            continue
        owner = environment.get("owner") or {}
        owner_display = ""
        if isinstance(owner, dict):
            owner_display = owner.get("displayName") or owner.get("uniqueName") or ""
        deploy_phases = environment.get("deployPhases") or []
        if not isinstance(deploy_phases, list) or not deploy_phases:
            # 沒有 deployPhases 也要回傳 stage 本身，讓 GUI 能顯示並由 validator 給 warning。
            rows.append(
                {
                    "environment_index": environment_index,
                    "phase_index": "",
                    "environment_name": environment.get("name", ""),
                    "rank": environment.get("rank", ""),
                    "owner": owner_display,
                    "phase_name": "",
                    "queueId": "",
                    "deploy_phase_count": 0,
                }
            )
            continue

        for phase_index, phase in enumerate(deploy_phases):
            if not isinstance(phase, dict):
                continue
            deployment_input = phase.get("deploymentInput") or {}
            rows.append(
                {
                    "environment_index": environment_index,
                    "phase_index": phase_index,
                    "environment_name": environment.get("name", ""),
                    "rank": environment.get("rank", ""),
                    "owner": owner_display,
                    "phase_name": phase.get("name", ""),
                    "queueId": _safe_get(deployment_input, "queueId", ""),
                    "deploy_phase_count": len(deploy_phases),
                }
            )
    return rows


def parse_environment_variables(definition: dict[str, Any]) -> list[dict[str, Any]]:
    environments = definition.get("environments") or []
    if not isinstance(environments, list):
        return []

    rows: list[dict[str, Any]] = []
    for environment_index, environment in enumerate(environments):
        if not isinstance(environment, dict):
            continue
        variables = environment.get("variables") or {}
        if not isinstance(variables, dict):
            continue
        for variable_name, value in variables.items():
            # environment_index 用來知道這個 variable 屬於哪一個 stage。
            payload = value if isinstance(value, dict) else {"value": value}
            rows.append(
                {
                    "scope": "environment",
                    "environment_index": environment_index,
                    "environment_name": environment.get("name", ""),
                    "variable_name": variable_name,
                    "original_variable_name": variable_name,
                    "value": payload.get("value", ""),
                    "isSecret": bool(payload.get("isSecret", False)),
                    "allowOverride": bool(payload.get("allowOverride", False)),
                }
            )
    return rows


def parse_task_inputs(definition: dict[str, Any]) -> list[dict[str, Any]]:
    environments = definition.get("environments") or []
    if not isinstance(environments, list):
        return []

    rows: list[dict[str, Any]] = []
    for environment_index, environment in enumerate(environments):
        if not isinstance(environment, dict):
            continue
        deploy_phases = environment.get("deployPhases") or []
        if not isinstance(deploy_phases, list):
            continue
        for phase_index, phase in enumerate(deploy_phases):
            if not isinstance(phase, dict):
                continue
            tasks = phase.get("workflowTasks") or []
            if not isinstance(tasks, list):
                continue
            for task_index, task in enumerate(tasks):
                if not isinstance(task, dict):
                    continue
                inputs = task.get("inputs") or {}
                if not isinstance(inputs, dict):
                    inputs = {}
                for input_key, input_value in inputs.items():
                    # 三個 index 加上 input_key，能精準定位回原本 task.inputs 的那一格。
                    rows.append(
                        {
                            "environment_index": environment_index,
                            "phase_index": phase_index,
                            "task_index": task_index,
                            "stage": environment.get("name", ""),
                            "phase": phase.get("name", ""),
                            "task_name": task.get("name", ""),
                            "task_id": task.get("taskId", ""),
                            "version": task.get("version", ""),
                            "enabled": bool(task.get("enabled", True)),
                            "alwaysRun": bool(task.get("alwaysRun", False)),
                            "continueOnError": bool(
                                task.get("continueOnError", False)
                            ),
                            "timeoutInMinutes": task.get("timeoutInMinutes", ""),
                            "input_key": input_key,
                            "input_value": input_value,
                        }
                    )
    return rows
