from __future__ import annotations

from copy import deepcopy
from typing import Any, Iterable

from .task_input_aliases import TASK_INPUT_ALIASES


# Azure DevOps export 會帶來源 definition 的系統欄位。
# Create 新 definition 前不應該複製這些欄位，否則 API 可能拒絕或產生不可預期結果。
TOP_LEVEL_CREATE_REMOVE_FIELDS = {
    "id",
    "revision",
    "url",
    "_links",
    "createdBy",
    "createdOn",
    "modifiedBy",
    "modifiedOn",
    "lastRelease",
    "projectReference",
}

ENVIRONMENT_CREATE_REMOVE_FIELDS = {
    "id",
    "badgeUrl",
    "currentRelease",
    "deployStep",
}

def _is_blank(value: Any) -> bool:
    """判斷 CSV/Excel/GUI 表格裡的空值。

    pandas 讀 CSV/Excel 時會用 NaN 表示空白；Streamlit 表格也可能傳 None 或空字串。
    """

    if value is None:
        return True
    try:
        import pandas as pd  # type: ignore

        if pd.isna(value):
            return True
    except Exception:
        pass
    return isinstance(value, str) and value.strip() == ""


def _to_bool(value: Any, default: bool = False) -> bool:
    if _is_blank(value):
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"true", "yes", "y", "1", "on"}:
            return True
        if normalized in {"false", "no", "n", "0", "off"}:
            return False
    return default


def _to_rows(data: Any) -> list[dict[str, Any]]:
    """把 DataFrame、Series、dict、list[dict] 統一轉成 list[dict]。"""

    if data is None:
        return []
    try:
        import pandas as pd  # type: ignore

        if isinstance(data, pd.DataFrame):
            return data.to_dict(orient="records")
        if isinstance(data, pd.Series):
            return [data.to_dict()]
    except Exception:
        pass
    if isinstance(data, dict):
        return [data]
    return [dict(row) for row in data]


def _as_int_if_possible(value: Any) -> Any:
    """queueId/rank 等欄位在 JSON 裡通常是數字，能轉 int 就轉。"""

    if _is_blank(value):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return value


def _index(value: Any) -> int | None:
    if _is_blank(value):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _set_if_present(target: dict[str, Any], source: dict[str, Any], key: str) -> None:
    if key in source and not _is_blank(source[key]):
        target[key] = source[key]


def apply_basic_settings(
    definition: dict[str, Any], settings: dict[str, Any] | Iterable[dict[str, Any]]
) -> dict[str, Any]:
    """套用 name/path/releaseNameFormat/description。

    所有 apply_* 都先 deepcopy，確保上傳的原始 template 不會被修改。
    """

    updated = deepcopy(definition)
    rows = _to_rows(settings)
    if not rows:
        return updated

    row = rows[0]
    for key in ("name", "path", "releaseNameFormat", "description"):
        if key in row and row[key] is not None:
            updated[key] = "" if _is_blank(row[key]) else row[key]
    return updated


def apply_artifact_changes(definition: dict[str, Any], rows: Any) -> dict[str, Any]:
    """依 artifact_index 把表格修改寫回 artifacts。"""

    updated = deepcopy(definition)
    artifacts = updated.setdefault("artifacts", [])
    if not isinstance(artifacts, list):
        return updated

    for row in _to_rows(rows):
        artifact_index = _index(row.get("artifact_index"))
        if artifact_index is None or artifact_index >= len(artifacts):
            continue
        artifact = artifacts[artifact_index]
        if not isinstance(artifact, dict):
            continue
        _set_if_present(artifact, row, "alias")
        _set_if_present(artifact, row, "type")
        _set_if_present(artifact, row, "sourceId")

        definition_reference = artifact.get("definitionReference")
        if not isinstance(definition_reference, dict):
            # 若 template 缺 definitionReference，仍建立最小結構讓使用者能補 build id。
            definition_reference = {}
            artifact["definitionReference"] = definition_reference

        build_definition_id = row.get("build_definition_id")
        if not _is_blank(build_definition_id):
            definition_entry = definition_reference.setdefault("definition", {})
            if isinstance(definition_entry, dict):
                definition_entry["id"] = str(_as_int_if_possible(build_definition_id))

        project_id = row.get("project_id")
        if not _is_blank(project_id):
            project_entry = definition_reference.setdefault("project", {})
            if isinstance(project_entry, dict):
                project_entry["id"] = str(project_id)
    return updated


def apply_variable_changes(definition: dict[str, Any], rows: Any) -> dict[str, Any]:
    """套用 release-level 或 environment-level variables。

    environment_index 有值代表環境變數；沒有值代表 release 變數。
    original_variable_name 用來支援使用者在表格中改 variable 名稱。
    """

    updated = deepcopy(definition)
    for row in _to_rows(rows):
        variable_name = row.get("variable_name")
        if _is_blank(variable_name):
            continue
        variable_name = str(variable_name)
        original_name = row.get("original_variable_name") or variable_name
        environment_index = _index(row.get("environment_index"))

        if environment_index is None:
            variables = updated.setdefault("variables", {})
        else:
            environments = updated.get("environments") or []
            if not isinstance(environments, list) or environment_index >= len(environments):
                continue
            environment = environments[environment_index]
            if not isinstance(environment, dict):
                continue
            variables = environment.setdefault("variables", {})

        if not isinstance(variables, dict):
            continue
        existing = variables.get(original_name, {})
        payload = existing if isinstance(existing, dict) else {"value": existing}
        payload = dict(payload)

        if str(original_name) != variable_name and original_name in variables:
            variables.pop(original_name, None)
        if "value" in row:
            is_secret = _to_bool(
                row.get("isSecret", payload.get("isSecret", False)),
                default=_to_bool(payload.get("isSecret", False)),
            )
            if not (is_secret and _is_blank(row["value"])):
                # secret variable 如果 GUI 顯示空值，不主動覆蓋，避免不小心清掉機密值。
                payload["value"] = "" if row["value"] is None else row["value"]
        if "isSecret" in row:
            payload["isSecret"] = _to_bool(
                row["isSecret"],
                default=_to_bool(payload.get("isSecret", False)),
            )
        if "allowOverride" in row:
            payload["allowOverride"] = _to_bool(
                row["allowOverride"],
                default=_to_bool(payload.get("allowOverride", False)),
            )
        variables[variable_name] = payload
    return updated


def apply_environment_changes(definition: dict[str, Any], rows: Any) -> dict[str, Any]:
    """套用 stage name、rank、phase name、queueId。"""

    updated = deepcopy(definition)
    environments = updated.get("environments") or []
    if not isinstance(environments, list):
        return updated

    for row in _to_rows(rows):
        environment_index = _index(row.get("environment_index"))
        if environment_index is None or environment_index >= len(environments):
            continue
        environment = environments[environment_index]
        if not isinstance(environment, dict):
            continue

        new_name = row.get("environment_name", row.get("stage_name", row.get("name")))
        if not _is_blank(new_name):
            environment["name"] = new_name
        if "rank" in row and not _is_blank(row["rank"]):
            environment["rank"] = _as_int_if_possible(row["rank"])

        deploy_phases = environment.get("deployPhases") or []
        if not isinstance(deploy_phases, list):
            continue
        phase_index = _index(row.get("phase_index"))
        # 有 phase_index 時只改該 phase；沒有時套用到同一 stage 的所有 phase。
        phase_indexes = [phase_index] if phase_index is not None else range(len(deploy_phases))
        for index in phase_indexes:
            if index is None or index >= len(deploy_phases):
                continue
            phase = deploy_phases[index]
            if not isinstance(phase, dict):
                continue
            if "phase_name" in row and not _is_blank(row["phase_name"]):
                phase["name"] = row["phase_name"]
            if "queueId" in row and not _is_blank(row["queueId"]):
                deployment_input = phase.setdefault("deploymentInput", {})
                if isinstance(deployment_input, dict):
                    deployment_input["queueId"] = _as_int_if_possible(row["queueId"])
    return updated


def apply_task_input_changes(definition: dict[str, Any], rows: Any) -> dict[str, Any]:
    """依 environment/phase/task/input_key 精準寫回 workflowTasks.inputs。"""

    updated = deepcopy(definition)
    environments = updated.get("environments") or []
    if not isinstance(environments, list):
        return updated

    for row in _to_rows(rows):
        environment_index = _index(row.get("environment_index"))
        phase_index = _index(row.get("phase_index"))
        task_index = _index(row.get("task_index"))
        input_key = row.get("input_key")
        if (
            environment_index is None
            or phase_index is None
            or task_index is None
            or _is_blank(input_key)
            or environment_index >= len(environments)
        ):
            continue
        environment = environments[environment_index]
        if not isinstance(environment, dict):
            continue
        phases = environment.get("deployPhases") or []
        if not isinstance(phases, list) or phase_index >= len(phases):
            continue
        phase = phases[phase_index]
        if not isinstance(phase, dict):
            continue
        tasks = phase.get("workflowTasks") or []
        if not isinstance(tasks, list) or task_index >= len(tasks):
            continue
        task = tasks[task_index]
        if not isinstance(task, dict):
            continue
        inputs = task.setdefault("inputs", {})
        if not isinstance(inputs, dict):
            inputs = {}
            task["inputs"] = inputs
        if "input_value" in row:
            inputs[str(input_key)] = "" if row["input_value"] is None else row["input_value"]

        for flag in ("enabled", "alwaysRun", "continueOnError"):
            if flag in row and not _is_blank(row[flag]):
                task[flag] = _to_bool(row[flag], default=_to_bool(task.get(flag, False)))
        if "timeoutInMinutes" in row and not _is_blank(row["timeoutInMinutes"]):
            task["timeoutInMinutes"] = _as_int_if_possible(row["timeoutInMinutes"])
    return updated


def _update_artifact(
    definition: dict[str, Any],
    artifact_index: int | None,
    key: str,
    value: Any,
) -> None:
    """批次模式預設修改第一個 artifact，也可用 artifact_index 指定。

    大多數 Classic Release pipeline 只有一個主要 build artifact。
    若 batch CSV 提供 artifact_index，則只修改該 artifact。
    """

    artifacts = definition.get("artifacts") or []
    if not isinstance(artifacts, list) or not artifacts:
        return
    target_index = 0 if artifact_index is None else artifact_index
    if target_index < 0 or target_index >= len(artifacts):
        return
    artifact = artifacts[target_index]
    if not isinstance(artifact, dict):
        return
    if key == "artifact_alias":
        artifact["alias"] = value
    elif key == "build_definition_id":
        definition_reference = artifact.setdefault("definitionReference", {})
        if isinstance(definition_reference, dict):
            definition_entry = definition_reference.setdefault("definition", {})
            if isinstance(definition_entry, dict):
                definition_entry["id"] = str(_as_int_if_possible(value))
        source_id = artifact.get("sourceId")
        if isinstance(source_id, str) and ":" in source_id:
            project_part = source_id.split(":", 1)[0]
            artifact["sourceId"] = f"{project_part}:{_as_int_if_possible(value)}"


def _update_variables_by_name(
    definition: dict[str, Any],
    column: str,
    value: Any,
    environment_index: int | None = None,
) -> None:
    """批次欄位名稱若剛好等於 variable 名稱，就更新該 variable。

    release-level variable 是全域設定；environment_index 只限制 environment variables。
    environment_index=None 時保留既有 batch 相容行為，更新所有 matching environment variables。
    """

    variables = definition.get("variables") or {}
    if isinstance(variables, dict) and column in variables:
        payload = variables[column]
        if isinstance(payload, dict):
            payload["value"] = value
        else:
            variables[column] = {"value": value}

    environments = definition.get("environments") or []
    if not isinstance(environments, list):
        return
    if environment_index is None:
        target_environments = environments
    elif 0 <= environment_index < len(environments):
        target_environments = [environments[environment_index]]
    else:
        target_environments = []
    for environment in target_environments:
        if not isinstance(environment, dict):
            continue
        env_variables = environment.get("variables") or {}
        if isinstance(env_variables, dict) and column in env_variables:
            payload = env_variables[column]
            if isinstance(payload, dict):
                payload["value"] = value
            else:
                env_variables[column] = {"value": value}


def _update_task_inputs_by_alias(
    definition: dict[str, Any],
    column: str,
    value: Any,
    environment_index: int | None = None,
) -> None:
    """用 TASK_INPUT_ALIASES 將 batch 欄位套到常見 task input。

    environment_index 有值時只修改指定 stage，降低批次誤改所有環境的風險。
    environment_index=None 時保留既有 batch 相容行為，更新所有 environments 的 matching task inputs。
    """

    aliases = TASK_INPUT_ALIASES.get(column, set())
    if not aliases:
        return
    environments = definition.get("environments") or []
    if not isinstance(environments, list):
        return
    if environment_index is None:
        target_environments = environments
    elif 0 <= environment_index < len(environments):
        target_environments = [environments[environment_index]]
    else:
        target_environments = []
    for environment in target_environments:
        if not isinstance(environment, dict):
            continue
        for phase in environment.get("deployPhases") or []:
            if not isinstance(phase, dict):
                continue
            for task in phase.get("workflowTasks") or []:
                if not isinstance(task, dict):
                    continue
                inputs = task.get("inputs") or {}
                if not isinstance(inputs, dict):
                    continue
                for input_key in list(inputs.keys()):
                    if input_key in aliases:
                        inputs[input_key] = value


def apply_batch_row(definition: dict[str, Any], row: Any) -> dict[str, Any]:
    """用 batch CSV/Excel 的一列產生一份新的 Release Definition JSON。

    artifact_alias/build_definition_id、stage_name、queue_id 未指定 index 時會修改第 0 個。
    task inputs / environment variables 在 environment_index 未填時保留既有 batch 相容行為，
    會更新所有 environments 的 matching 欄位。
    Quick Builder 會永遠傳入明確 artifact_index/environment_index，所以是 single target mode。
    """

    updated = deepcopy(definition)
    rows = _to_rows(row)
    if not rows:
        return updated
    batch_row = rows[0]
    artifact_index = _index(batch_row.get("artifact_index"))
    environment_index = _index(batch_row.get("environment_index"))

    mapping = {
        "new_release_name": ("name",),
        "folder_path": ("path",),
        "release_name_format": ("releaseNameFormat",),
    }
    for source_key, (target_key,) in mapping.items():
        value = batch_row.get(source_key)
        if not _is_blank(value):
            updated[target_key] = value

    if not _is_blank(batch_row.get("artifact_alias")):
        _update_artifact(updated, artifact_index, "artifact_alias", batch_row["artifact_alias"])
    if not _is_blank(batch_row.get("build_definition_id")):
        _update_artifact(
            updated,
            artifact_index,
            "build_definition_id",
            batch_row["build_definition_id"],
        )

    environments = updated.get("environments") or []
    if isinstance(environments, list) and environments:
        target_environment_index = 0 if environment_index is None else environment_index
        if 0 <= target_environment_index < len(environments):
            first_environment = environments[target_environment_index]
        else:
            first_environment = None
        if isinstance(first_environment, dict):
            if not _is_blank(batch_row.get("stage_name")):
                first_environment["name"] = batch_row["stage_name"]
            if not _is_blank(batch_row.get("queue_id")):
                for phase in first_environment.get("deployPhases") or []:
                    if isinstance(phase, dict):
                        deployment_input = phase.setdefault("deploymentInput", {})
                        if isinstance(deployment_input, dict):
                            deployment_input["queueId"] = _as_int_if_possible(
                                batch_row["queue_id"]
                            )

    for column, value in batch_row.items():
        if _is_blank(value):
            continue
        _update_variables_by_name(updated, str(column), value, environment_index)
        _update_task_inputs_by_alias(updated, str(column), value, environment_index)
    return updated


def _clean_approval_ids(node: Any) -> None:
    if isinstance(node, dict):
        if "approvals" in node and isinstance(node["approvals"], list):
            for approval in node["approvals"]:
                if isinstance(approval, dict) and "id" in approval:
                    # Azure 會把來源 definition 的 approval id 匯出。
                    # 建立新 definition 時不應重用舊 id，因此送出前重設為 0。
                    approval["id"] = 0
        for value in node.values():
            _clean_approval_ids(value)
    elif isinstance(node, list):
        for item in node:
            _clean_approval_ids(item)


def clean_definition_for_create(definition: dict[str, Any]) -> dict[str, Any]:
    """清理 Azure DevOps create API 不適合接收的 export/generated 欄位。

    注意：這個 function 也會 deepcopy，不會破壞使用者上傳的原始 template。
    """

    cleaned = deepcopy(definition)
    for field in TOP_LEVEL_CREATE_REMOVE_FIELDS:
        cleaned.pop(field, None)

    environments = cleaned.get("environments") or []
    if isinstance(environments, list):
        for environment in environments:
            if not isinstance(environment, dict):
                continue
            for field in ENVIRONMENT_CREATE_REMOVE_FIELDS:
                environment.pop(field, None)

    _clean_approval_ids(cleaned)
    return cleaned
