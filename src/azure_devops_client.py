from __future__ import annotations

import os
from typing import Any

import requests

from .json_transformer import clean_definition_for_create


class AzureDevOpsClient:
    """Azure DevOps Release Definition Create API client。

    預設不直接打 API；呼叫 create_release_definition 時 dry_run=True。
    PAT 只從參數或 AZDO_PAT 讀取，不會寫死在程式碼。
    """

    def __init__(
        self,
        organization: str | None = None,
        project: str | None = None,
        pat: str | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self.organization = organization or os.getenv("AZDO_ORGANIZATION", "")
        self.project = project or os.getenv("AZDO_PROJECT", "")
        self.pat = pat if pat is not None else os.getenv("AZDO_PAT", "")
        self.session = session or requests.Session()

    @property
    def base_url(self) -> str:
        return f"https://vsrm.dev.azure.com/{self.organization}/{self.project}"

    @property
    def create_url(self) -> str:
        return f"{self.base_url}/_apis/release/definitions?api-version=7.1"

    def _sanitize(self, message: str) -> str:
        """錯誤訊息回 UI 前先把 PAT 遮掉，避免出現在畫面或 log。"""

        if self.pat:
            return message.replace(self.pat, "[REDACTED]")
        return message

    def create_release_definition(
        self,
        definition: dict[str, Any],
        dry_run: bool = True,
        clean: bool = True,
    ) -> dict[str, Any]:
        """建立 Classic Release Definition。

        dry_run=True 時只回傳即將使用的 URL 與名稱，不送出 HTTP request。
        clean=True 時會先移除 Azure export 的系統欄位。
        """

        payload = clean_definition_for_create(definition) if clean else definition
        name = payload.get("name")

        if dry_run:
            return {
                "status": "dry-run",
                "dry_run": True,
                "name": name,
                "request_url": self.create_url,
                "message": "Dry-run only; Azure DevOps API was not called.",
            }

        if not self.organization or not self.project:
            return {
                "status": "failed",
                "dry_run": False,
                "name": name,
                "message": "AZDO_ORGANIZATION and AZDO_PROJECT are required.",
            }
        if not self.pat:
            return {
                "status": "skipped",
                "dry_run": False,
                "name": name,
                "message": "AZDO_PAT is not configured.",
            }

        try:
            response = self.session.post(
                self.create_url,
                json=payload,
                auth=("", self.pat),
                headers={"Content-Type": "application/json"},
                timeout=30,
            )
        except requests.RequestException as exc:
            return {
                "status": "failed",
                "dry_run": False,
                "name": name,
                "message": self._sanitize(str(exc)),
            }

        if response.status_code not in (200, 201):
            return {
                "status": "failed",
                "dry_run": False,
                "name": name,
                "http_status": response.status_code,
                "message": self._sanitize(response.text),
            }

        data = response.json() if response.content else {}
        return {
            "status": "created",
            "dry_run": False,
            "created_definition_id": data.get("id"),
            "name": data.get("name", name),
            "url": data.get("url"),
            "message": "Release definition created.",
        }
