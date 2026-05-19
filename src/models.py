from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ValidationResult:
    """統一的驗證結果格式，讓 tests 和 Streamlit UI 共用。"""

    passed: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def add_error(self, message: str) -> None:
        self.errors.append(message)
        self.passed = False

    def add_warning(self, message: str) -> None:
        self.warnings.append(message)

    def extend(self, other: "ValidationResult") -> None:
        self.errors.extend(other.errors)
        self.warnings.extend(other.warnings)
        self.passed = self.passed and other.passed

    def to_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "failed": not self.passed,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
        }


@dataclass
class ApiCreateResult:
    """API 建立結果格式，目前保留給未來擴充更嚴格的型別使用。"""

    status: str
    name: str | None = None
    created_definition_id: int | str | None = None
    url: str | None = None
    message: str = ""
    dry_run: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "name": self.name,
            "created_definition_id": self.created_definition_id,
            "url": self.url,
            "message": self.message,
            "dry_run": self.dry_run,
        }
