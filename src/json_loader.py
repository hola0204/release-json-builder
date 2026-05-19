from __future__ import annotations

import json
from pathlib import Path
from typing import Any, BinaryIO, TextIO, Union


# Streamlit 上傳檔、bytes、一般檔案路徑都會進到同一套讀取流程。
# 這樣 GUI、單元測試、未來 CLI 都能共用同一個 loader。
JsonSource = Union[str, Path, bytes, bytearray, BinaryIO, TextIO]


def _read_text(source: JsonSource) -> str:
    """把不同來源統一轉成文字。

    Azure DevOps 匯出的 JSON 有時可能帶 UTF-8 BOM，所以使用 utf-8-sig。
    """

    if isinstance(source, (str, Path)):
        return Path(source).read_text(encoding="utf-8-sig")
    if isinstance(source, (bytes, bytearray)):
        return bytes(source).decode("utf-8-sig")

    if hasattr(source, "seek"):
        source.seek(0)
    content = source.read()
    if isinstance(content, bytes):
        return content.decode("utf-8-sig")
    return str(content)


def load_json_file(source: JsonSource) -> dict[str, Any]:
    """讀取 JSON，並確認最外層是 dict。

    Azure DevOps Release Definition export 正常會是一個 JSON object；
    如果使用者上傳 array 或純文字，後面的 parser 會無法定位欄位，因此先擋下。
    """

    data = json.loads(_read_text(source))
    if not isinstance(data, dict):
        raise ValueError("Azure DevOps release export must be a JSON object.")
    return data


def save_json_file(definition: dict[str, Any], path: str | Path) -> Path:
    """儲存 JSON 檔，保留中文並用縮排方便人工 review。"""

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(definition, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return output_path


def validate_json_format(source: JsonSource) -> tuple[bool, str]:
    """只檢查 JSON 格式，不做 Azure DevOps 欄位完整性驗證。"""

    try:
        load_json_file(source)
    except json.JSONDecodeError as exc:
        return False, f"Invalid JSON: {exc.msg}"
    except Exception as exc:  # pragma: no cover - exercised through callers
        return False, str(exc)
    return True, "JSON format is valid."
