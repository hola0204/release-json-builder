from __future__ import annotations

import csv
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd

from .json_transformer import apply_batch_row
from .validator import validate_release_definition


def load_batch_file(source: Any) -> pd.DataFrame:
    """讀取批次 CSV 或 Excel。

    每一列代表要產生一份新的 Release Definition JSON。
    """

    name = str(getattr(source, "name", "") or source)
    if hasattr(source, "seek"):
        source.seek(0)

    if name.lower().endswith((".xlsx", ".xls")):
        return pd.read_excel(source, dtype=str)
    return pd.read_csv(source, dtype=str)


def _sanitize_filename(value: Any, fallback: str) -> str:
    """把 release name 轉成安全檔名，避免 Windows/Linux 不允許的字元。"""

    text = str(value or fallback).strip() or fallback
    text = re.sub(r"[^A-Za-z0-9._-]+", "_", text)
    return text.strip("._") or fallback


def _records_from_batch(batch: Any) -> list[dict[str, Any]]:
    if isinstance(batch, pd.DataFrame):
        return batch.to_dict(orient="records")
    return [dict(row) for row in batch]


def generate_definitions_from_batch(
    template: dict[str, Any],
    batch: Any,
    output_dir: str | Path | None = None,
) -> dict[str, Any]:
    """批次產生 JSON、result.csv 需要的列、validation report 需要的列。

    這裡不直接呼叫 Azure API；只是用 template + batch row 產生本機 JSON。
    """

    records = _records_from_batch(batch)
    generated: list[dict[str, Any]] = []
    results: list[dict[str, Any]] = []
    validation_rows: list[dict[str, Any]] = []

    output_json_dir: Path | None = None
    if output_dir is not None:
        output_json_dir = Path(output_dir) / "generated_jsons"
        output_json_dir.mkdir(parents=True, exist_ok=True)

    for index, row in enumerate(records, start=1):
        # apply_batch_row 內部會 deepcopy template，所以多列之間不會互相污染。
        definition = apply_batch_row(template, row)
        release_name = definition.get("name") or row.get("new_release_name") or f"release_{index}"
        filename = f"{index:03d}_{_sanitize_filename(release_name, f'release_{index}')}.json"
        validation = validate_release_definition(definition)
        status = "passed" if validation["passed"] else "failed"
        messages = list(validation["errors"]) + list(validation["warnings"])
        message = "; ".join(messages) if messages else "OK"

        if output_json_dir is not None:
            output_file = output_json_dir / filename
            output_file.write_text(
                json.dumps(definition, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            output_file_value = str(output_file)
        else:
            output_file_value = f"generated_jsons/{filename}"

        generated.append({"filename": filename, "definition": definition})
        results.append(
            {
                "row_number": index,
                "new_release_name": release_name,
                "output_file": output_file_value,
                "status": status,
                "message": message,
            }
        )
        for error in validation["errors"]:
            validation_rows.append(
                {
                    "row_number": index,
                    "severity": "error",
                    "message": error,
                    "output_file": output_file_value,
                }
            )
        for warning in validation["warnings"]:
            validation_rows.append(
                {
                    "row_number": index,
                    "severity": "warning",
                    "message": warning,
                    "output_file": output_file_value,
                }
            )

    return {
        "definitions": generated,
        "results": results,
        "validation_report": validation_rows,
    }


def write_result_csv(results: list[dict[str, Any]], path: str | Path) -> Path:
    """將批次結果寫成 result.csv，方便使用者回公司內部留存紀錄。"""

    output_path = Path(path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["row_number", "new_release_name", "output_file", "status", "message"]
    with output_path.open("w", encoding="utf-8", newline="") as csvfile:
        writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
        writer.writeheader()
        for row in results:
            writer.writerow({field: row.get(field, "") for field in fieldnames})
    return output_path


def _csv_bytes(rows: list[dict[str, Any]], fieldnames: list[str]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        writer.writerow({field: row.get(field, "") for field in fieldnames})
    return buffer.getvalue().encode("utf-8")


def create_zip_output(generation: dict[str, Any], zip_path: str | Path | None = None) -> bytes:
    """建立下載用 ZIP。

    Streamlit download_button 需要 bytes，因此即使沒有 zip_path 也會回傳 bytes。
    """

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for item in generation.get("definitions", []):
            archive.writestr(
                f"generated_jsons/{item['filename']}",
                json.dumps(item["definition"], ensure_ascii=False, indent=2),
            )
        archive.writestr(
            "result.csv",
            _csv_bytes(
                generation.get("results", []),
                ["row_number", "new_release_name", "output_file", "status", "message"],
            ),
        )
        archive.writestr(
            "validation_report.csv",
            _csv_bytes(
                generation.get("validation_report", []),
                ["row_number", "severity", "message", "output_file"],
            ),
        )
    zip_bytes = buffer.getvalue()
    if zip_path is not None:
        output_path = Path(zip_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(zip_bytes)
    return zip_bytes
