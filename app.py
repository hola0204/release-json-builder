from __future__ import annotations

import json
import os
from copy import deepcopy
from typing import Any

import pandas as pd
import streamlit as st

from src.azure_devops_client import AzureDevOpsClient
from src.batch_processor import (
    create_zip_output,
    generate_definitions_from_batch,
    load_batch_file,
)
from src.json_loader import load_json_file
from src.json_parser import (
    parse_artifacts,
    parse_basic_settings,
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
from src.smart_mapper import (
    build_quick_edit_row,
    get_quick_edit_defaults,
    get_template_insights,
    summarize_common_changes,
)
from src.validator import validate_release_definition


st.set_page_config(
    page_title="Azure DevOps Classic Release JSON Builder",
    layout="wide",
)


def _init_state() -> None:
    """初始化 Streamlit session state。

    Streamlit 每次互動都會重新執行整個 app.py，所以需要把目前工作中的 JSON
    放在 session_state，避免使用者切 tab 或按按鈕後資料消失。
    """

    st.session_state.setdefault("template_definition", None)
    st.session_state.setdefault("working_definition", None)
    st.session_state.setdefault("operation_log", [])
    st.session_state.setdefault("batch_generation", None)
    st.session_state.setdefault("batch_zip", None)
    st.session_state.setdefault("quick_preview", None)


def add_log(message: str) -> None:
    """保留簡短操作紀錄，但不要寫入 PAT 或其他敏感值。"""

    st.session_state.operation_log.append(message)
    st.session_state.operation_log = st.session_state.operation_log[-80:]


def current_definition() -> dict[str, Any] | None:
    """取得目前工作中的 JSON；沒有上傳 template 時會是 None。"""

    definition = st.session_state.get("working_definition")
    return definition if isinstance(definition, dict) else None


def require_definition() -> dict[str, Any] | None:
    """每個 tab 共用的 guard：還沒載入 JSON 時提醒使用者先上傳。"""

    definition = current_definition()
    if definition is None:
        st.info("Upload and load a release definition JSON first.")
    return definition


def as_json_bytes(definition: dict[str, Any]) -> bytes:
    """Streamlit download_button 需要 bytes。"""

    return json.dumps(definition, ensure_ascii=False, indent=2).encode("utf-8")


def df_from_rows(rows: list[dict[str, Any]]) -> pd.DataFrame:
    """parser 會回傳 list[dict]，GUI 表格需要 DataFrame。"""

    return pd.DataFrame(rows)


def secret_value(name: str) -> str:
    """讀取環境變數或 Streamlit secrets。

    PAT 不在畫面輸入，也不顯示實際值；Azure API tab 只顯示是否已設定。
    """

    if os.getenv(name):
        return os.getenv(name, "")
    try:
        value = st.secrets.get(name, "")
        return str(value) if value else ""
    except Exception:
        return ""


def render_validation(validation: dict[str, Any]) -> None:
    """把 validator 結果轉成畫面上的成功、錯誤、警告訊息。"""

    if validation["passed"]:
        st.success("Validation passed.")
    else:
        st.error("Validation failed.")

    if validation["errors"]:
        st.subheader("Errors")
        for message in validation["errors"]:
            st.error(message)
    if validation["warnings"]:
        st.subheader("Warnings")
        for message in validation["warnings"]:
            st.warning(message)


def render_template_insights(definition: dict[str, Any]) -> None:
    """產品化總覽：用少量指標讓使用者知道這份 JSON 複雜度。"""

    insights = get_template_insights(definition)
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Artifacts", insights["artifact_count"])
    c2.metric("Stages", insights["stage_count"])
    c3.metric("Task inputs", insights["task_input_count"])
    c4.metric("Variables", insights["release_variable_count"] + insights["environment_variable_count"])
    c5.metric("Complexity", insights["complexity_score"])

    st.info(f"建議操作模式：{insights['recommended_mode']}")
    if insights["task_families"]:
        st.write("偵測到的部署類型")
        st.dataframe(
            pd.DataFrame(
                [
                    {"部署類型": family, "欄位數": count}
                    for family, count in insights["task_families"].items()
                ]
            ),
            use_container_width=True,
            hide_index=True,
        )
    for warning in insights["warnings"]:
        st.warning(warning)


def render_quick_builder(definition: dict[str, Any]) -> None:
    """引導式表單：讓使用者不用理解完整 JSON 也能完成常見替換。"""

    artifacts = parse_artifacts(definition)
    environments = parse_environments(definition)
    max_artifact_index = max((row["artifact_index"] for row in artifacts), default=0)
    max_environment_index = max((row["environment_index"] for row in environments), default=0)

    st.caption(
        "Quick Builder 是 single target quick mode：只修改目前選到的 artifact / stage。"
        "Batch CSV 未填 environment_index 時則維持相容行為，會更新所有 matching environment task inputs / variables。"
    )
    st.subheader("0. 選擇修改目標")
    c1, c2 = st.columns(2)
    selected_artifact_index = c1.number_input(
        "artifact_index",
        min_value=0,
        max_value=max_artifact_index,
        value=0,
        step=1,
        help="Quick Builder 只會修改這個 artifact。預設 0。",
    )
    selected_environment_index = c2.number_input(
        "environment_index",
        min_value=0,
        max_value=max_environment_index,
        value=0,
        step=1,
        help="Quick Builder 只會修改這個 environment/stage。預設 0。",
    )
    defaults = get_quick_edit_defaults(
        definition,
        artifact_index=selected_artifact_index,
        environment_index=selected_environment_index,
    )
    artifact_index = str(selected_artifact_index)
    environment_index = str(selected_environment_index)

    with st.form("quick_builder_form"):
        st.subheader("1. Release 基本資料")
        c1, c2 = st.columns(2)
        new_release_name = c1.text_input("Release name", value=str(defaults.get("new_release_name", "")))
        folder_path = c2.text_input("Folder path", value=str(defaults.get("folder_path", "")))
        release_name_format = st.text_input(
            "Release name format",
            value=str(defaults.get("release_name_format", "")),
        )

        st.subheader("2. Artifact 與 Stage")
        c1, c2, c3, c4 = st.columns(4)
        artifact_alias = c1.text_input("Artifact alias", value=str(defaults.get("artifact_alias", "")))
        build_definition_id = c2.text_input(
            "Build definition id",
            value=str(defaults.get("build_definition_id", "")),
        )
        stage_name = c3.text_input("Stage name", value=str(defaults.get("stage_name", "")))
        queue_id = c4.text_input("Queue id", value=str(defaults.get("queue_id", "")))
        st.caption(
            f"目前 Quick Builder 目標：artifact_index={artifact_index}, "
            f"environment_index={environment_index}"
        )

        st.subheader("3. 常用部署參數")
        deploy_tab_app, deploy_tab_k8s, deploy_tab_common = st.tabs(
            ["Azure App Service", "Kubernetes / Helm", "Variables"]
        )
        with deploy_tab_app:
            c1, c2 = st.columns(2)
            service_connection_id = c1.text_input(
                "Service connection id/name",
                value=str(defaults.get("service_connection_id", "")),
            )
            resource_group = c2.text_input("Resource group", value=str(defaults.get("resource_group", "")))
            c3, c4 = st.columns(2)
            web_app_name = c3.text_input("Web app name", value=str(defaults.get("web_app_name", "")))
            package_path = c4.text_input("Package path", value=str(defaults.get("package_path", "")))
        with deploy_tab_k8s:
            c1, c2 = st.columns(2)
            kubernetes_service_connection_id = c1.text_input(
                "Kubernetes service connection",
                value=str(defaults.get("kubernetes_service_connection_id", "")),
            )
            namespace = c2.text_input("Namespace", value=str(defaults.get("namespace", "")))
            c3, c4 = st.columns(2)
            manifest_path = c3.text_input("Manifest path", value=str(defaults.get("manifest_path", "")))
            container_image = c4.text_input("Container image", value=str(defaults.get("container_image", "")))
            helm_chart_path = st.text_input("Helm chart path", value=str(defaults.get("helm_chart_path", "")))
        with deploy_tab_common:
            c1, c2 = st.columns(2)
            app_name = c1.text_input("app_name variable", value=str(defaults.get("app_name", "")))
            env_name = c2.text_input("env_name variable", value=str(defaults.get("env_name", "")))

        action = st.radio(
            "執行方式",
            ["只預覽變更", "套用到目前 JSON"],
            horizontal=True,
        )
        submitted = st.form_submit_button("產生 Quick Builder 結果", type="primary")

    if submitted:
        quick_row = build_quick_edit_row(
            {
                "new_release_name": new_release_name,
                "artifact_index": artifact_index,
                "environment_index": environment_index,
                "folder_path": folder_path,
                "release_name_format": release_name_format,
                "artifact_alias": artifact_alias,
                "build_definition_id": build_definition_id,
                "stage_name": stage_name,
                "queue_id": queue_id,
                "service_connection_id": service_connection_id,
                "resource_group": resource_group,
                "web_app_name": web_app_name,
                "package_path": package_path,
                "kubernetes_service_connection_id": kubernetes_service_connection_id,
                "namespace": namespace,
                "manifest_path": manifest_path,
                "container_image": container_image,
                "helm_chart_path": helm_chart_path,
                "app_name": app_name,
                "env_name": env_name,
            }
        )
        preview_definition = apply_batch_row(definition, quick_row)
        changes = summarize_common_changes(
            definition,
            preview_definition,
            artifact_index=artifact_index,
            environment_index=environment_index,
        )
        validation = validate_release_definition(preview_definition)
        st.session_state.quick_preview = {
            "definition": preview_definition,
            "changes": changes,
            "validation": validation,
        }
        if action == "套用到目前 JSON":
            st.session_state.working_definition = preview_definition
            add_log("Quick Builder changes applied.")
            st.success("Quick Builder 已套用到目前 JSON。")
        else:
            add_log("Quick Builder preview generated.")
            st.success("Quick Builder 預覽已產生，尚未修改目前 JSON。")

    preview = st.session_state.get("quick_preview")
    if preview:
        st.subheader("變更摘要")
        if preview["changes"]:
            st.dataframe(pd.DataFrame(preview["changes"]), use_container_width=True, hide_index=True)
        else:
            st.info("目前沒有偵測到常用欄位變更。")
        render_validation(preview["validation"])
        with st.expander("預覽 Quick Builder JSON"):
            st.code(json.dumps(preview["definition"], ensure_ascii=False, indent=2), language="json")


_init_state()

st.title("Azure DevOps Classic Release JSON Builder")
st.caption("用產品化 GUI 編輯 Azure DevOps Classic Release export JSON，降低手動修改大型 JSON 的風險。")

tabs = st.tabs(
    [
        "首頁 / 智慧總覽",
        "Quick Builder",
        "Upload Template",
        "Basic Settings",
        "Artifacts",
        "Stages / Variables",
        "Task Inputs",
        "Batch Generate",
        "Validate / Preview / Export",
        "Azure API",
    ]
)

with tabs[0]:
    st.header("首頁 / 智慧總覽")
    definition = current_definition()
    if definition is None:
        st.markdown(
            """
            **建議使用流程**

            1. 到 **Upload Template** 上傳 Azure DevOps Classic Release export JSON。
            2. 回到本頁看 template 複雜度與風險提示。
            3. 到 **Quick Builder** 用少量欄位完成常見修改。
            4. 需要細修時，再使用後面的 Advanced Table tabs。
            5. 最後到 **Validate / Preview / Export** 下載 JSON。
            """
        )
        st.info("目前尚未載入 template。可以先用 samples/sample_release_export.json 或 samples/sample_factory_release_export.json 測試。")
    else:
        render_template_insights(definition)

with tabs[1]:
    st.header("Quick Builder")
    definition = require_definition()
    if definition is not None:
        render_quick_builder(definition)

with tabs[2]:
    st.header("Upload Template")
    uploaded_json = st.file_uploader("Azure DevOps Classic Release Export JSON", type=["json"])
    if uploaded_json is not None and st.button("Load Template", type="primary"):
        try:
            definition = load_json_file(uploaded_json)
            # template_definition 保留原始上傳內容；working_definition 是使用者編輯中的副本。
            st.session_state.template_definition = deepcopy(definition)
            st.session_state.working_definition = deepcopy(definition)
            st.session_state.batch_generation = None
            st.session_state.batch_zip = None
            st.session_state.quick_preview = None
            add_log("Template loaded successfully.")
            st.success("Template parsed successfully.")
            # Upload tab 在首頁之後才 render；載入成功後重跑一次，
            # 首頁 / 智慧總覽 才會立刻看到新的 working_definition。
            st.rerun()
        except Exception as exc:
            st.error(f"Unable to load JSON: {exc}")

    definition = current_definition()
    if definition is not None:
        basic = parse_basic_settings(definition)
        validation = validate_release_definition(definition)
        st.subheader("JSON Summary")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Name", basic.get("name") or "-")
        c2.metric("Artifacts", len(parse_artifacts(definition)))
        c3.metric("Stages", len({row["environment_index"] for row in parse_environments(definition)}))
        c4.metric("Task inputs", len(parse_task_inputs(definition)))
        st.write(
            {
                "path": basic.get("path", ""),
                "releaseNameFormat": basic.get("releaseNameFormat", ""),
                "validation": "passed" if validation["passed"] else "failed",
                "warnings": len(validation["warnings"]),
            }
        )

with tabs[3]:
    st.header("Basic Settings")
    definition = require_definition()
    if definition is not None:
        basic_df = df_from_rows([parse_basic_settings(definition)])
        # data_editor 回傳修改後的 DataFrame；按 Apply 時才真的寫回 working_definition。
        edited_basic = st.data_editor(
            basic_df,
            key="basic_editor",
            use_container_width=True,
            hide_index=True,
        )
        if st.button("Apply Basic Settings"):
            st.session_state.working_definition = apply_basic_settings(definition, edited_basic)
            add_log("Basic settings applied.")
            st.success("Basic settings applied to working JSON.")

with tabs[4]:
    st.header("Artifacts")
    definition = require_definition()
    if definition is not None:
        artifact_df = df_from_rows(parse_artifacts(definition))
        if artifact_df.empty:
            st.warning("No artifacts found in template.")
        else:
            # artifact_index / definitionReference 是定位與參考欄位，避免使用者誤改。
            edited_artifacts = st.data_editor(
                artifact_df,
                key="artifact_editor",
                use_container_width=True,
                hide_index=True,
                disabled=["artifact_index", "type", "definitionReference"],
            )
            if st.button("Apply Artifact Changes"):
                st.session_state.working_definition = apply_artifact_changes(
                    definition,
                    edited_artifacts,
                )
                add_log("Artifact changes applied.")
                st.success("Artifact changes applied to working JSON.")

with tabs[5]:
    st.header("Stages / Variables")
    definition = require_definition()
    if definition is not None:
        st.subheader("Stages")
        stages_df = df_from_rows(parse_environments(definition))
        if stages_df.empty:
            st.warning("No environments/stages found in template.")
        else:
            edited_stages = st.data_editor(
                stages_df,
                key="stages_editor",
                use_container_width=True,
                hide_index=True,
                disabled=["environment_index", "phase_index", "owner", "deploy_phase_count"],
            )
            if st.button("Apply Stage Changes"):
                st.session_state.working_definition = apply_environment_changes(
                    definition,
                    edited_stages,
                )
                add_log("Stage changes applied.")
                st.success("Stage changes applied to working JSON.")

        st.subheader("Release Variables")
        release_var_df = df_from_rows(parse_release_variables(definition))
        # original_variable_name 用來支援變數改名後仍能找到原本的位置。
        edited_release_vars = st.data_editor(
            release_var_df,
            key="release_vars_editor",
            use_container_width=True,
            hide_index=True,
            disabled=["scope", "original_variable_name"],
            num_rows="dynamic",
        )
        if st.button("Apply Release Variables"):
            st.session_state.working_definition = apply_variable_changes(
                definition,
                edited_release_vars,
            )
            add_log("Release variables applied.")
            st.success("Release variables applied to working JSON.")

        st.subheader("Environment Variables")
        env_var_df = df_from_rows(parse_environment_variables(definition))
        edited_env_vars = st.data_editor(
            env_var_df,
            key="env_vars_editor",
            use_container_width=True,
            hide_index=True,
            disabled=["scope", "environment_index", "environment_name", "original_variable_name"],
            num_rows="dynamic",
        )
        if st.button("Apply Environment Variables"):
            st.session_state.working_definition = apply_variable_changes(
                definition,
                edited_env_vars,
            )
            add_log("Environment variables applied.")
            st.success("Environment variables applied to working JSON.")

with tabs[6]:
    st.header("Task Inputs")
    definition = require_definition()
    if definition is not None:
        task_inputs_df = df_from_rows(parse_task_inputs(definition))
        if task_inputs_df.empty:
            st.warning("No workflow task inputs found.")
        else:
            # input_value 是主要可編輯欄位；其他 index 欄位負責精準寫回 JSON。
            edited_task_inputs = st.data_editor(
                task_inputs_df,
                key="task_inputs_editor",
                use_container_width=True,
                hide_index=True,
                disabled=[
                    "environment_index",
                    "phase_index",
                    "task_index",
                    "stage",
                    "phase",
                    "task_name",
                    "task_id",
                    "version",
                    "input_key",
                ],
            )
            if st.button("Apply Task Input Changes"):
                st.session_state.working_definition = apply_task_input_changes(
                    definition,
                    edited_task_inputs,
                )
                add_log("Task input changes applied.")
                st.success("Task input changes applied to working JSON.")

with tabs[7]:
    st.header("Batch Generate")
    definition = require_definition()
    if definition is not None:
        uploaded_batch = st.file_uploader("Batch CSV or Excel", type=["csv", "xlsx", "xls"])
        batch_df: pd.DataFrame | None = None
        if uploaded_batch is not None:
            try:
                batch_df = load_batch_file(uploaded_batch)
                st.dataframe(batch_df, use_container_width=True)
            except Exception as exc:
                st.error(f"Unable to read batch file: {exc}")

        col1, col2 = st.columns(2)
        with col1:
            if st.button("Batch Preview", disabled=batch_df is None):
                # preview 只在記憶體產生結果，不寫檔、不打 Azure API。
                generation = generate_definitions_from_batch(definition, batch_df)
                st.session_state.batch_generation = generation
                st.session_state.batch_zip = None
                add_log("Batch preview generated.")
        with col2:
            if st.button("Generate ZIP", disabled=batch_df is None, type="primary"):
                # ZIP 內容包含多份 JSON、result.csv、validation_report.csv。
                generation = generate_definitions_from_batch(definition, batch_df)
                st.session_state.batch_generation = generation
                st.session_state.batch_zip = create_zip_output(generation)
                add_log("Batch ZIP generated.")

        generation = st.session_state.get("batch_generation")
        if generation:
            st.subheader("Batch Result")
            st.dataframe(pd.DataFrame(generation["results"]), use_container_width=True)
            st.subheader("Validation Report")
            st.dataframe(pd.DataFrame(generation["validation_report"]), use_container_width=True)

        if st.session_state.get("batch_zip"):
            st.download_button(
                "Download ZIP",
                data=st.session_state.batch_zip,
                file_name="release_definitions.zip",
                mime="application/zip",
            )

with tabs[8]:
    st.header("Validate / Preview / Export")
    definition = require_definition()
    if definition is not None:
        validation = validate_release_definition(definition)
        render_validation(validation)

        clean_before_download = st.checkbox(
            "Clean Azure-generated fields for create payload",
            value=False,
        )
        # 勾選 clean 時，下載的 JSON 更接近 Azure Create API payload。
        export_definition = clean_definition_for_create(definition) if clean_before_download else definition

        st.subheader("JSON Preview")
        st.code(json.dumps(export_definition, ensure_ascii=False, indent=2), language="json")
        st.download_button(
            "Download JSON",
            data=as_json_bytes(export_definition),
            file_name=f"{export_definition.get('name', 'release_definition')}.json",
            mime="application/json",
        )

with tabs[9]:
    st.header("Azure API")
    definition = require_definition()
    if definition is not None:
        env_org = secret_value("AZDO_ORGANIZATION")
        env_project = secret_value("AZDO_PROJECT")
        pat = secret_value("AZDO_PAT")

        organization = st.text_input("Organization", value=env_org)
        project = st.text_input("Project", value=env_project)
        st.write({"AZDO_PAT configured": bool(pat)})
        dry_run = st.checkbox("Dry-run only", value=True)
        clean_payload = st.checkbox("Clean definition before create", value=True)

        if st.button("Create Release Definition"):
            # Azure API 是 optional；dry-run 預設開啟，避免誤建真實 release definition。
            client = AzureDevOpsClient(
                organization=organization,
                project=project,
                pat=pat,
            )
            result = client.create_release_definition(
                definition,
                dry_run=dry_run,
                clean=clean_payload,
            )
            if result["status"] in ("created", "dry-run"):
                st.success(result["message"])
            elif result["status"] == "skipped":
                st.warning(result["message"])
            else:
                st.error(result["message"])
            st.json(result)
            add_log(f"Azure API action finished with status: {result['status']}.")

with st.sidebar:
    st.header("Operation Log")
    if st.session_state.operation_log:
        for item in reversed(st.session_state.operation_log):
            st.write(f"- {item}")
    else:
        st.caption("No operations yet.")
