# Azure DevOps Classic Release JSON Builder

這是一個給內部使用的 Streamlit 小工具，用來編輯 Azure DevOps Classic Release Pipeline 匯出的 JSON。

你不需要手動打開大型 JSON 找欄位，也不需要每次進 Azure DevOps Web UI 重複建立相似的 Classic Release Pipeline。流程是：

1. 先從 Azure DevOps Classic Release Pipeline 匯出 JSON。
2. 把 JSON 上傳到這個工具。
3. 在像 Excel 一樣的表格裡修改 release name、folder path、artifact、stage、variables、task inputs、queueId。
4. 產生新的 Release Definition JSON。
5. 單筆下載 JSON，或用 CSV/Excel 批次產生多份 JSON。

這個工具不會從零建立 Release Definition。它會以你上傳的 export JSON 當 template，使用 deep copy 後再修改，盡量保留未知欄位。

## 專案結構

```text
ado-release-json-builder/
├─ app.py                         # Streamlit GUI 主程式
├─ requirements.txt               # Python 套件清單
├─ README.md                      # 本文件
├─ .streamlit/config.toml         # 關閉 Streamlit usage telemetry
├─ src/
│  ├─ json_loader.py              # 讀寫 JSON
│  ├─ json_parser.py              # 把 Azure JSON 解析成表格資料
│  ├─ json_transformer.py         # 把表格修改套回 JSON
│  ├─ validator.py                # 驗證 JSON 欄位
│  ├─ batch_processor.py          # 批次產生多份 JSON 與 ZIP
│  ├─ azure_devops_client.py      # Azure DevOps API client
│  └─ models.py                   # 共用資料模型
├─ tests/                         # pytest 測試
├─ samples/
│  ├─ sample_release_export.json  # 測試用 release export JSON
│  ├─ sample_factory_release_export.json # 較接近工廠 JK8S 情境的假資料
│  ├─ sample_batch.csv            # 測試用批次 CSV
│  └─ sample_factory_batch.csv    # 工廠情境批次 CSV 假資料
├─ outputs/                       # 本機輸出資料夾
└─ docs/
   └─ usage.md                    # 更詳細的操作與排錯說明
```

## 安裝方式 Windows

建議在專案資料夾內建立虛擬環境，避免影響公司電腦上的其他 Python 專案。

```powershell
cd G:\codex_agent\azure_release\ado-release-json-builder
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

如果公司 PowerShell 不允許啟用 venv，可能會看到 execution policy 錯誤。可以改用：

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## 安裝方式 Ubuntu 24.04

```bash
cd /path/to/ado-release-json-builder
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

如果 Ubuntu 沒有 venv 套件：

```bash
sudo apt update
sudo apt install python3-venv python3-pip
```

## 離線或內網安裝方式

如果公司環境不能連 PyPI，請先在可上網的機器下載套件：

```bash
pip download -r requirements.txt -d wheelhouse
```

把整個專案和 `wheelhouse/` 複製到公司環境後：

```bash
pip install --no-index --find-links wheelhouse -r requirements.txt
```

如果公司有內部 PyPI mirror，可以使用：

```bash
pip install -r requirements.txt -i https://your-company-pypi/simple
```

## 啟動 Streamlit

Windows：

```powershell
cd G:\codex_agent\azure_release\ado-release-json-builder
streamlit run app.py
```

Ubuntu 只給本機使用：

```bash
streamlit run app.py --server.address 127.0.0.1 --server.port 8501
```

Ubuntu 要讓同網段其他人連：

```bash
streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

啟動後瀏覽器打開：

```text
http://localhost:8501
```

如果使用遠端 Ubuntu，請用伺服器 IP：

```text
http://<server-ip>:8501
```

## Streamlit 第一次問 Email 是什麼

那是 Streamlit 自己的 onboarding 與 usage statistics 提示，不是本工具要求，也不是 Azure DevOps 要求。

本專案已加入 `.streamlit/config.toml`：

```toml
[browser]
gatherUsageStats = false
```

如果你的電腦還是看到 email prompt，可以直接留空按 Enter。也可以在使用者層級新增設定。

Windows：

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.streamlit"
@"
[browser]
gatherUsageStats = false
"@ | Set-Content "$env:USERPROFILE\.streamlit\config.toml" -Encoding UTF8
```

Ubuntu：

```bash
mkdir -p ~/.streamlit
cat > ~/.streamlit/config.toml <<'EOF'
[browser]
gatherUsageStats = false
EOF
```

## 基本使用流程

1. 開啟 Streamlit。
2. 到 **Upload Template**。
3. 上傳 `samples/sample_release_export.json`，或你從 Azure DevOps 匯出的 JSON。
4. 點 **Load Template**。
5. 回到 **首頁 / 智慧總覽**，先看複雜度、部署類型、風險提示。
6. 優先到 **Quick Builder** 修改常用欄位。
7. 如果 Quick Builder 不夠，再到各 Advanced Table tab 修改細節：
   - **Basic Settings**：修改 `name`、`path`、`releaseNameFormat`、`description`
   - **Artifacts**：修改 artifact alias、build definition id、sourceId
   - **Stages / Variables**：修改 stage name、queueId、release variables、environment variables
   - **Task Inputs**：修改 workflow task inputs，例如 service connection、resource group、package path
8. 每個 tab 修改後，記得點對應的 **Apply** button。
9. 到 **Validate / Preview / Export**。
10. 確認 validation 結果。
11. 預覽 JSON。
12. 點 **Download JSON**。

## 產品化操作設計

只把 JSON 攤平成表格，對工程師可用，但對生產線使用者仍然太接近原始 JSON。現在 GUI 分成兩層：

- **Quick Builder**：給一般使用者。只需要填 release name、folder path、artifact、stage、queueId、App Service 或 K8S 常見欄位。
- **Advanced Table**：給 DevOps/平台工程師。需要細修未知 task input、自訂 plugin task、特殊 variables 時使用。

首頁會顯示：

- artifacts 數量
- stages 數量
- task inputs 數量
- variables 數量
- complexity score
- 偵測到的部署類型，例如 Azure App Service、Kubernetes / Helm、Script
- 風險提示與建議操作模式

### Quick Builder 可處理的常見欄位

Azure App Service：

- service connection
- resource group
- web app name
- package path

Kubernetes / Helm：

- Kubernetes service connection
- namespace
- manifest path
- container image
- Helm chart path

通用：

- release name
- folder path
- release name format
- artifact alias
- build definition id
- stage name
- queueId
- `app_name`
- `env_name`

## JK8S / Kubernetes Sample 測試

如果想觀察比較像工廠生產情境、欄位也比較雜的 template，可以改上傳：

```text
samples/sample_factory_release_export.json
```

這份假資料包含：

- 廠區：`factory_site`
- JK8S cluster：`jk8s_cluster`
- 程式名稱：`app_name`
- namespace
- Kubernetes service connection
- manifest path
- container image
- render manifest、deploy manifest、smoke test 等 workflow tasks

批次測試可以上傳：

```text
samples/sample_factory_batch.csv
```

這樣可以驗證 Quick Builder / Batch 對 K8S 欄位的自動替換是否符合預期。

## 批次產生 JSON

1. 先載入 template JSON。
2. 到 **Batch Generate**。
3. 上傳 `samples/sample_batch.csv` 或自己的 CSV/Excel。
4. 點 **Batch Preview** 檢查每列結果。
5. 點 **Generate ZIP**。
6. 下載 ZIP。

如果你使用工廠情境 sample，也可以搭配：

```text
samples/sample_factory_batch.csv
```

ZIP 內容：

```text
generated_jsons/
result.csv
validation_report.csv
```

支援的 batch 欄位如下，欄位不存在會保留 template 原值：

```text
new_release_name
artifact_index
environment_index
folder_path
release_name_format
artifact_alias
build_definition_id
stage_name
queue_id
app_name
env_name
service_connection_id
resource_group
web_app_name
package_path
kubernetes_service_connection_id
namespace
manifest_path
container_image
helm_chart_path
```

`artifact_index` 與 `environment_index` 是可選欄位。Batch CSV 未填時，`artifact_alias` / `build_definition_id` 會修改第 0 個 artifact，`stage_name` / `queue_id` 會修改第 0 個 stage；但 matching task inputs / environment variables 會維持既有批次相容行為，套用到所有 environments。Quick Builder 會永遠送出明確 index，所以只修改目前選到的 artifact / stage。

## Azure DevOps API 使用方式

Azure API 是 optional。預設勾選 **Dry-run only**，不會真的建立 release definition。

環境變數：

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

也可以用 `.streamlit/secrets.toml`：

```toml
AZDO_PAT = "your-pat"
AZDO_ORGANIZATION = "your-organization"
AZDO_PROJECT = "your-project"
```

不要 commit `.streamlit/secrets.toml`。

API endpoint：

```text
https://vsrm.dev.azure.com/{organization}/{project}/_apis/release/definitions?api-version=7.1
```

建立前建議勾選 **Clean definition before create**，會移除 `id`、`revision`、`url`、`_links`、`createdBy`、`modifiedBy`、`lastRelease` 等不適合複製的欄位。

## 測試方式

```powershell
python -m compileall .
python -m pytest -q
```

目前測試包含：

- 讀取 sample JSON
- 解析 basic settings、artifacts、environments、task inputs
- 修改 release name、artifact alias、build definition id、stage name、queueId、variables、task inputs
- clean function 不修改原始 template
- batch 產生多份 JSON、result.csv、ZIP
- Azure API client mock tests，不會呼叫真實 Azure DevOps
- validator 可抓出缺少 artifacts 或 environments

## Python 套件

直接依賴：

```text
streamlit
pandas
numpy<1.25
openpyxl
requests
pytest
requests-mock
```

`numpy<1.25` 是為了相容 Python 3.9 / pandas 1.4.x 類型的公司電腦環境。

Streamlit 會額外帶入一些間接依賴，例如 `altair`、`pyarrow`、`protobuf`、`tornado`、`pydeck`、`watchdog`、`gitpython`。

## 安全注意事項

- 不要把 PAT 寫進程式碼。
- 不要 commit `.env` 或 `.streamlit/secrets.toml`。
- 不要把 PAT 貼到 batch CSV、result.csv、README、issue、email。
- 不要把產出的敏感 JSON 上傳到公開 repo。
- Azure API 預設 dry-run，確認內容後再取消 dry-run。

## 常見問題與處理方式

### `streamlit` 不是內部或外部命令

代表 streamlit 沒安裝在目前使用的 Python 環境。

```powershell
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

### `pip install` 連不上網路

公司可能擋外網或 PyPI。請改用內部 PyPI mirror，或用上面「離線或內網安裝方式」。

### SSL certificate verify failed

公司 proxy 或 SSL inspection 常見。請詢問 IT 是否有公司 CA 憑證，或使用公司核准的 pip mirror。

### Port 8501 already in use

換 port：

```powershell
streamlit run app.py --server.port 8502
```

### 瀏覽器打不開 Network URL

可能是防火牆或 server address 綁定問題。

本機使用：

```bash
streamlit run app.py --server.address 127.0.0.1
```

讓別人連：

```bash
streamlit run app.py --server.address 0.0.0.0
```

如果仍不通，請確認公司防火牆是否允許該 port。

### Upload JSON 後 validation failed

代表 JSON 格式可以讀，但缺少必要結構，例如 `artifacts` 或 `environments`。請確認你上傳的是 Azure DevOps Classic Release Definition export，不是 release instance、build pipeline 或其他 JSON。

### Batch CSV 中文亂碼

建議 CSV 儲存為 UTF-8。Excel 另存 CSV 時可選 `CSV UTF-8`。

### Azure API 顯示 `AZDO_PAT is not configured`

代表沒有設定 `AZDO_PAT`。如果只要產生 JSON，可以忽略。只有要真的呼叫 Azure API 才需要 PAT。

### Azure API 401 / 403

常見原因：

- PAT 過期
- PAT scope 不足
- organization/project 輸入錯
- 公司網路擋到 `vsrm.dev.azure.com`

先保持 dry-run，確認 URL 與 JSON，再請 Azure DevOps 管理員檢查權限。

## 已知限制

- Azure DevOps Classic Release JSON 會因 task、project、plugin 不同而有差異，本工具盡量容錯，但無法預先知道所有 custom task input 名稱。
- Batch replacement 主要支援常見 Azure App Service Deploy 欄位。
- 多 artifact 的 pipeline 目前 batch 預設修改第一個 artifact；GUI 仍可顯示並修改多個 artifact。
- 本工具不替代 Azure DevOps 權限控管與審核流程。
