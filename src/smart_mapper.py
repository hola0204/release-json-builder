from __future__ import annotations

from collections import Counter
from typing import Any, Iterable

from .json_parser import (
    parse_artifacts,
    parse_basic_settings,
    parse_environment_variables,
    parse_environments,
    parse_release_variables,
    parse_task_inputs,
)
from .task_input_aliases import (
    APP_SERVICE_FIELDS,
    KUBERNETES_FIELDS,
    QUICK_FIELD_ALIASES,
    alias_keys_for,
)


APP_SERVICE_KEYS = alias_keys_for(APP_SERVICE_FIELDS)
KUBERNETES_KEYS = alias_keys_for(KUBERNETES_FIELDS)

SCRIPT_TASK_NAMES = {"powershell", "bash", "command line", "shell script"}


def _first_non_blank(values: list[Any], default: str = "") -> Any:
    for value in values:
        if value not in (None, ""):
            return value
    return default


def _task_family(task_name: str, input_key: str) -> str:
    name = (task_name or "").lower()
    key = input_key or ""
    if "kubernetes" in name or "helm" in name or key in KUBERNETES_KEYS:
        return "Kubernetes / Helm"
    if "app service" in name or "web app" in name or key in APP_SERVICE_KEYS:
        return "Azure App Service"
    if any(script_name in name for script_name in SCRIPT_TASK_NAMES):
        return "Script"
    return "Other"


def _find_task_input(task_inputs: list[dict[str, Any]], aliases: Iterable[str]) -> str:
    alias_set = set(aliases)
    for row in task_inputs:
        if row.get("input_key") in alias_set and row.get("input_value") not in (None, ""):
            return str(row["input_value"])
    return ""


def _find_task_input_for_environment(
    task_inputs: list[dict[str, Any]],
    aliases: Iterable[str],
    environment_index: int,
) -> str:
    alias_set = set(aliases)
    for row in task_inputs:
        if row.get("environment_index") != environment_index:
            continue
        if row.get("input_key") in alias_set and row.get("input_value") not in (None, ""):
            return str(row["input_value"])
    return ""


def _find_variable(
    release_variables: list[dict[str, Any]],
    environment_variables: list[dict[str, Any]],
    name: str,
) -> str:
    for row in release_variables + environment_variables:
        if row.get("variable_name") == name and row.get("value") not in (None, ""):
            return str(row["value"])
    return ""


def _find_variable_for_environment(
    release_variables: list[dict[str, Any]],
    environment_variables: list[dict[str, Any]],
    name: str,
    environment_index: int,
) -> str:
    for row in release_variables:
        if row.get("variable_name") == name and row.get("value") not in (None, ""):
            return str(row["value"])
    for row in environment_variables:
        if row.get("environment_index") != environment_index:
            continue
        if row.get("variable_name") == name and row.get("value") not in (None, ""):
            return str(row["value"])
    return ""


def _coerce_index(value: Any, default: int = 0) -> int:
    try:
        index = int(value)
    except (TypeError, ValueError):
        return default
    return index if index >= 0 else default


def _row_by_index(rows: list[dict[str, Any]], key: str, index: int) -> dict[str, Any]:
    for row in rows:
        if row.get(key) == index:
            return row
    return {}


def get_template_insights(definition: dict[str, Any]) -> dict[str, Any]:
    """產生給首頁使用的 template 健康度與複雜度摘要。

    目標是把巨大 JSON 轉成產品化訊號：目前有幾個 stage、幾個 task input、
    偵測到哪些部署技術，以及建議使用 Quick Builder 或 Advanced Table。
    """

    artifacts = parse_artifacts(definition)
    environments = parse_environments(definition)
    task_inputs = parse_task_inputs(definition)
    release_variables = parse_release_variables(definition)
    environment_variables = parse_environment_variables(definition)

    unique_stage_indexes = {row["environment_index"] for row in environments}
    unique_task_keys = {(row["task_name"], row["input_key"]) for row in task_inputs}
    family_counter = Counter(
        _task_family(str(row.get("task_name", "")), str(row.get("input_key", "")))
        for row in task_inputs
    )

    complexity_score = (
        len(unique_stage_indexes) * 10
        + len(artifacts) * 5
        + len(unique_task_keys)
        + len(release_variables)
        + len(environment_variables)
    )

    warnings: list[str] = []
    if not artifacts:
        warnings.append("沒有 artifacts，請確認是否為 Classic Release Definition export。")
    if not unique_stage_indexes:
        warnings.append("沒有 environments/stages，Classic Release 無法部署。")
    if len(task_inputs) > 40:
        warnings.append("task inputs 很多，建議先使用 Quick Builder，只在必要時進 Advanced Table。")
    if family_counter.get("Kubernetes / Helm", 0) > 0:
        warnings.append("偵測到 Kubernetes/Helm task，請特別確認 namespace、service connection、manifest/image。")

    if complexity_score >= 70:
        recommended_mode = "Quick Builder 優先，Advanced Table 僅供工程師微調"
    elif complexity_score >= 35:
        recommended_mode = "Quick Builder + Validate 後再檢查 Task Inputs"
    else:
        recommended_mode = "可直接使用 Quick Builder 或表格編輯"

    return {
        "artifact_count": len(artifacts),
        "stage_count": len(unique_stage_indexes),
        "task_input_count": len(task_inputs),
        "release_variable_count": len(release_variables),
        "environment_variable_count": len(environment_variables),
        "complexity_score": complexity_score,
        "task_families": dict(family_counter),
        "warnings": warnings,
        "recommended_mode": recommended_mode,
    }


def get_quick_edit_defaults(
    definition: dict[str, Any],
    artifact_index: int | str = 0,
    environment_index: int | str = 0,
) -> dict[str, Any]:
    """從 template 抽出 Quick Builder 表單預設值。"""

    selected_artifact_index = _coerce_index(artifact_index)
    selected_environment_index = _coerce_index(environment_index)
    basic = parse_basic_settings(definition)
    artifacts = parse_artifacts(definition)
    stages = parse_environments(definition)
    release_variables = parse_release_variables(definition)
    environment_variables = parse_environment_variables(definition)
    task_inputs = parse_task_inputs(definition)
    artifact = _row_by_index(artifacts, "artifact_index", selected_artifact_index)
    stage = _row_by_index(stages, "environment_index", selected_environment_index)

    defaults = {
        "artifact_index": str(selected_artifact_index),
        "environment_index": str(selected_environment_index),
        "new_release_name": basic.get("name", ""),
        "folder_path": basic.get("path", ""),
        "release_name_format": basic.get("releaseNameFormat", ""),
        "artifact_alias": artifact.get("alias", ""),
        "build_definition_id": artifact.get("build_definition_id", ""),
        "stage_name": stage.get("environment_name", ""),
        "queue_id": stage.get("queueId", ""),
        "app_name": _find_variable_for_environment(
            release_variables,
            environment_variables,
            "app_name",
            selected_environment_index,
        ),
        "env_name": _find_variable_for_environment(
            release_variables,
            environment_variables,
            "env_name",
            selected_environment_index,
        ),
    }

    for field, aliases in QUICK_FIELD_ALIASES.items():
        defaults[field] = _find_task_input_for_environment(
            task_inputs,
            aliases,
            selected_environment_index,
        )
    return defaults


def build_quick_edit_row(values: dict[str, Any]) -> dict[str, Any]:
    """把 Quick Builder 表單轉成 apply_batch_row 可以吃的一列資料。"""

    allowed_keys = {
        "artifact_index",
        "environment_index",
        "new_release_name",
        "folder_path",
        "release_name_format",
        "artifact_alias",
        "build_definition_id",
        "stage_name",
        "queue_id",
        "app_name",
        "env_name",
        "service_connection_id",
        "resource_group",
        "web_app_name",
        "package_path",
        "kubernetes_service_connection_id",
        "namespace",
        "manifest_path",
        "container_image",
        "helm_chart_path",
    }
    return {key: values.get(key, "") for key in allowed_keys}


def summarize_common_changes(
    before: dict[str, Any],
    after: dict[str, Any],
    artifact_index: int | str = 0,
    environment_index: int | str = 0,
) -> list[dict[str, Any]]:
    """產生使用者看得懂的變更摘要，避免直接比對整份巨大 JSON。"""

    before_defaults = get_quick_edit_defaults(before, artifact_index, environment_index)
    after_defaults = get_quick_edit_defaults(after, artifact_index, environment_index)
    labels = {
        "artifact_index": "Target artifact index",
        "environment_index": "Target stage index",
        "new_release_name": "Release name",
        "folder_path": "Folder path",
        "release_name_format": "Release name format",
        "artifact_alias": "Artifact alias",
        "build_definition_id": "Build definition id",
        "stage_name": "Stage name",
        "queue_id": "Queue id",
        "app_name": "App name variable",
        "env_name": "Environment variable",
        "service_connection_id": "App Service connection",
        "resource_group": "Resource group",
        "web_app_name": "Web app name",
        "package_path": "Package path",
        "kubernetes_service_connection_id": "Kubernetes service connection",
        "namespace": "Kubernetes namespace",
        "manifest_path": "Manifest path",
        "container_image": "Container image",
        "helm_chart_path": "Helm chart path",
    }

    changes: list[dict[str, Any]] = []
    for key, label in labels.items():
        before_value = before_defaults.get(key, "")
        after_value = after_defaults.get(key, "")
        if str(before_value) != str(after_value):
            changes.append(
                {
                    "area": "Quick Builder",
                    "field": label,
                    "before": before_value,
                    "after": after_value,
                }
            )
    return changes
