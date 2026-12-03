"""工具层公共类型与异常。"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


class ToolError(Exception):
    code = "tool_error"


class ValidationError(ToolError):
    code = "validation_error"


class ConfirmationRequired(ToolError):
    code = "confirmation_required"

    def __init__(self, message: str, staged: dict[str, Any]):
        super().__init__(message)
        self.staged = staged


class ToolTimeout(ToolError):
    code = "tool_timeout"


class ToolExecutionError(ToolError):
    code = "execution_error"


class DuplicateTask(ToolError):
    code = "duplicate_task"

    def __init__(self, message: str, existing_id: int):
        super().__init__(message)
        self.existing_id = existing_id


@dataclass
class ToolContext:
    """一次工具调用的运行上下文。"""

    db_path: str | Path
    session_id: str
    confirmed: bool = False
    faults: dict[str, str] = field(default_factory=dict)
    trace: list[dict[str, Any]] = field(default_factory=list)

    def log(self, event: str, **payload: Any) -> None:
        self.trace.append({"event": event, "session_id": self.session_id, **payload})
