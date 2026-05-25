# 使用方法與排錯指南

這份文件給無法使用 Codex 的公司環境使用。照著步驟操作，不需要 AI 工具也能啟動、測試、產生 JSON。

## 一、第一次安裝

### Windows

```powershell
cd G:\codex_agent\azure_release\ado-release-json-builder
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

如果不能啟用 venv：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

### Ubuntu 24.04

```bash
cd /path/to/ado-release-json-builder
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## 二、啟動 GUI

Windows：

```powershell
streamlit run app.py
```

Ubuntu 本機：

```bash
streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Ubuntu 內網分享：

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

開啟：

```text
http://localhost:8501
```

## 三、用 sample JSON 測試

1. 進入 **Upload Template**。
2. 上傳 `samples/sample_release_export.json`。
3. 點 **Load Template**。
4. 畫面應該顯示：
   - Artifacts: 1
   - Stages: 1
   - Task inputs: 多筆
5. 進入 **Validate / Preview / Export**。
6. 應該看到 validation passed。

如果 sample JSON 都無法通過，先執行：

```powershell
python -m pytest -q
```

## 四、用工廠情境 sample 觀察 GUI 痛點

如果要模擬比較像生產環境的 Classic Release Pipeline，可以上傳：

```text
samples/sample_factory_release_export.json
```

這份資料是假的，但刻意放入常見工廠部署會關心的欄位：

- 廠區：`factory_site`
- JK8S cluster：`jk8s_cluster`
- 部署環境：`deploy_env`
- 程式名稱：`app_name`
- namespace
- Kubernetes service connection
- image repository / image tag
- ingress host
- DEV / QA / PROD stages
- approval
- render manifest / deploy manifest / smoke test / audit tasks

觀察重點：

1. **Basic Settings** 是否足夠清楚。
2. **Stages / Variables** 裡 release variables 和 environment variables 是否太混。
3. **Task Inputs** 是否太像原始 JSON，少用的人是否難以知道該改哪幾格。
4. 是否需要新增一個更簡單的「Factory Friendly」頁面，只顯示廠區、cluster、環境、app、namespace、service connection 等常用欄位。
5. batch CSV 欄位是否應該改成公司內部習慣名稱，例如 `廠區`、`Cluster`、`部署環境`、`程式代號`。

## 五、修改單一 Release JSON

建議先用 **Quick Builder**。只有 Quick Builder 沒有涵蓋的欄位，才進 Advanced Table 手動修改。

### Quick Builder

Quick Builder 是給一般使用者的主要入口，不需要理解完整 JSON。

可修改：

- Release name
- Folder path
- Release name format
- Artifact alias
- Build definition id
- Stage name
- Queue id
- Azure App Service service connection
- Resource group
- Web app name
- Package path
- Kubernetes service connection
- Namespace
- Manifest path
- Container image
- Helm chart path
- `app_name`
- `env_name`

操作方式：

1. 填入要修改的欄位。
2. 選 **只預覽變更** 或 **套用到目前 JSON**。
3. 點 **產生 Quick Builder 結果**。
4. 先看變更摘要與 validation。
5. 確認後再下載 JSON。

如果 JSON 很複雜，首頁會建議你優先使用 Quick Builder，避免直接面對大量 task inputs。

### Basic Settings

可修改：

- `name`
- `path`
- `releaseNameFormat`
- `description`

修改完點 **Apply Basic Settings**。

### Artifacts

可修改：

- `alias`
- `sourceId`
- `build_definition_id`
- `project_id`

修改完點 **Apply Artifact Changes**。

### Stages / Variables

可修改：

- stage name
- queueId
- release variables
- environment variables

修改完點對應的 Apply button。

### Task Inputs

可修改：

- `input_value`
- `enabled`
- `alwaysRun`
- `continueOnError`
- `timeoutInMinutes`

`environment_index`、`phase_index`、`task_index`、`input_key` 是定位欄位，不建議修改。

修改完點 **Apply Task Input Changes**。

### 下載 JSON

1. 進入 **Validate / Preview / Export**。
2. 確認 validation 結果。
3. 如果是要給 Azure API create 使用，可勾選 **Clean Azure-generated fields for create payload**。
4. 點 **Download JSON**。

## 六、批次產生 JSON

1. 先載入 template JSON。
2. 進入 **Batch Generate**。
3. 上傳 `samples/sample_batch.csv`。
4. 點 **Batch Preview**。
5. 檢查 Batch Result。
6. 點 **Generate ZIP**。
7. 下載 ZIP。

ZIP 內會有：

```text
generated_jsons/
result.csv
validation_report.csv
```

`result.csv` 用來看每一列是否成功產生。`validation_report.csv` 用來看每一列是否有 error 或 warning。

工廠情境 sample 可以搭配：

```text
samples/sample_factory_release_export.json
samples/sample_factory_batch.csv
```

這組 sample 會測：

- Kubernetes service connection
- namespace
- manifest path
- container image
- stage name
- queueId
- app/env variables

## 七、Batch CSV 欄位說明

欄位都不是必填。沒有的欄位會保留 template 原值。

| 欄位 | 用途 |
| --- | --- |
| `new_release_name` | 新 release definition name |
| `artifact_index` | 目標 artifact index；未填時 artifact alias / build id 預設修改第 0 個 artifact |
| `environment_index` | 目標 environment/stage index；未填時 stage name / queueId 預設修改第 0 個 stage，但 matching task inputs / env vars 會套用到所有 environments |
| `folder_path` | Azure DevOps folder path |
| `release_name_format` | releaseNameFormat |
| `artifact_alias` | 第一個 artifact alias |
| `build_definition_id` | 第一個 artifact build definition id |
| `stage_name` | 第一個 stage name |
| `queue_id` | 第一個 stage 裡 deploy phase 的 queueId |
| `app_name` | 更新同名 variable 或常見 task input |
| `env_name` | 更新同名 variable 或常見 task input |
| `service_connection_id` | 常見 Azure service connection input |
| `resource_group` | 常見 resource group input |
| `web_app_name` | 常見 web app name input |
| `package_path` | 常見 package path input |
| `kubernetes_service_connection_id` | 常見 Kubernetes service connection input |
| `namespace` | Kubernetes namespace |
| `manifest_path` | Kubernetes manifest path |
| `container_image` | Kubernetes container image |
| `helm_chart_path` | Helm chart path |

## 八、Azure API Dry-run

如果只要產生 JSON，不需要設定 PAT。

如果要測試 Azure API tab：

Windows：

```powershell
$env:AZDO_PAT = "your-pat"
$env:AZDO_ORGANIZATION = "your-organization"
$env:AZDO_PROJECT = "your-project"
streamlit run app.py
```

Ubuntu：

```bash
export AZDO_PAT="your-pat"
export AZDO_ORGANIZATION="your-organization"
export AZDO_PROJECT="your-project"
streamlit run app.py
```

建議先保持 **Dry-run only** 勾選。確認 URL、project、definition name 都正確後，再取消 dry-run。

## 九、測試

```powershell
python -m compileall .
python -m pytest -q
```

正常結果類似：

```text
21 passed in 0.72s
```

## 十、常見錯誤處理

### Streamlit 問 Email

直接留空按 Enter。這不是本工具或 Azure DevOps 要求。

本專案已設定：

```toml
[browser]
gatherUsageStats = false
```

### `streamlit` 找不到

改用：

```powershell
python -m streamlit run app.py
```

若還是不行：

```powershell
python -m pip install -r requirements.txt
```

### `ModuleNotFoundError`

代表套件沒裝到目前 Python。

```powershell
python -m pip install -r requirements.txt
python -m pytest -q
```

### `pip install` 被公司網路擋住

請使用公司內部 PyPI mirror，或離線安裝。

可上網機器：

```bash
pip download -r requirements.txt -d wheelhouse
```

公司環境：

```bash
pip install --no-index --find-links wheelhouse -r requirements.txt
```

### `SSL certificate verify failed`

通常是公司 proxy 或 SSL inspection。請找 IT 確認公司 CA 憑證或 pip mirror 設定。

### Port 被占用

```powershell
streamlit run app.py --server.port 8502
```

### 其他人連不到 Ubuntu Streamlit

請確認你是用：

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

並確認防火牆允許 port 8501。

### 上傳 JSON 後沒有資料

請確認你上傳的是 Classic Release Definition export JSON。

不是以下類型：

- Build Pipeline JSON
- Release instance JSON
- YAML pipeline
- 手動整理過但缺少 `artifacts` 或 `environments` 的 JSON

### Validation failed: Missing artifacts

JSON 缺少 `artifacts`。請回 Azure DevOps Classic Release Definition 匯出完整 JSON。

### Validation failed: Missing environments

JSON 缺少 `environments`。Classic Release 的 stage 在 JSON 中叫做 environments。

### Batch CSV 產出的中文亂碼

請用 UTF-8 儲存 CSV。Excel 可選 `CSV UTF-8`。

### Azure API 401

可能原因：

- PAT 錯誤或過期
- PAT 沒有 Release Definition 權限
- Organization / Project 打錯

### Azure API 403

可能原因：

- 帳號沒有建立 release definition 權限
- Project 權限不足
- 公司 proxy 或防火牆擋 Azure DevOps

### 不想讓工具打 Azure API

保持 **Dry-run only** 勾選，或不要設定 `AZDO_PAT`。GUI、單筆 JSON、batch JSON 都可以正常使用。
