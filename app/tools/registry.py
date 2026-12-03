"""工具注册表、参数校验与统一执行入口。"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

from .assignments import get_assignments
from .base import (
    ConfirmationRequired,
    DuplicateTask,
    ToolContext,
    ToolError,
    ToolExecutionError,
    ToolTimeout,
    ValidationError,
)
from .create_task import create_task
from .materials import search_materials
from .tasks import get_tasks
from .validators import validate


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict
    func: Callable[..., dict]
    mutating: bool = False


SPECS: dict[str, ToolSpec] = {
    "get_assignments": ToolSpec(
        name="get_assignments",
        description=(
            "查询 SQLite 数据库中的课程作业及截止日期。可选按课程名、截止日期上界筛选。"
            "返回结构化 JSON；只能使用返回的真实记录，不得编造不存在的作业。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "course": {"type": "string", "description": "课程名，支持模糊匹配，如“数据结构”"},
                "due_before": {
                    "type": "string",
                    "description": "截止日期上界，格式 YYYY-MM-DD，含当天",
                    "pattern": r"^\d{4}-\d{2}-\d{2}$",
                },
                "status": {
                    "type": "string",
                    "description": "作业状态筛选",
                    "enum": ["未完成", "已提交"],
                },
            },
            "additionalProperties": False,
        },
        func=get_assignments,
    ),
    "get_tasks": ToolSpec(
        name="get_tasks",
        description=(
            "读取用户已有的待办任务及完成情况。可按状态、课程、优先级筛选。"
            "用于避免重复创建或重复建议已经完成的任务。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "status": {
                    "type": "string",
                    "description": "任务状态",
                    "enum": ["待完成", "进行中", "已完成"],
                },
                "course": {"type": "string", "description": "课程名，支持模糊匹配"},
                "priority": {
                    "type": "string",
                    "description": "优先级",
                    "enum": ["高", "中", "低"],
                },
            },
            "additionalProperties": False,
        },
        func=get_tasks,
    ),
    "create_task": ToolSpec(
        name="create_task",
        description=(
            "向数据库写入一条待办任务，返回真实任务 ID。属于写操作："
            "必须先把计划呈现给用户并获得明确确认，确认动作由系统注入，模型不得自行假定已确认。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "任务名称，1-100 字", "minLength": 1, "maxLength": 100},
                "course": {"type": "string", "description": "所属课程，1-60 字", "minLength": 1, "maxLength": 60},
                "due_at": {
                    "type": "string",
                    "description": "截止日期，格式 YYYY-MM-DD",
                    "pattern": r"^\d{4}-\d{2}-\d{2}$",
                },
                "priority": {
                    "type": "string",
                    "description": "优先级，默认中",
                    "enum": ["高", "中", "低"],
                },
                "description": {"type": "string", "description": "任务描述，可选，不超过 1000 字", "maxLength": 1000},
            },
            "required": ["title", "course", "due_at"],
            "additionalProperties": False,
        },
        func=create_task,
        mutating=True,
    ),
    "search_materials": ToolSpec(
        name="search_materials",
        description=(
            "选做工具：在本地课程资料目录中做关键词检索，返回文件名、行号与原文片段。"
            "回答时须注明来源文件。"
        ),
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "检索关键词", "minLength": 1, "maxLength": 80},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        func=search_materials,
    ),
}


def openai_tools() -> list[dict]:
    return [
        {
            "type": "function",
            "function": {
                "name": spec.name,
                "description": spec.description,
                "parameters": spec.parameters,
            },
        }
        for spec in SPECS.values()
    ]


def tool_names() -> list[str]:
    return list(SPECS.keys())


class ToolRegistry:
    """所有工具调用的唯一入口，负责校验、故障注入、异常归一化和轨迹记录。"""

    def __init__(self, db_path: str):
        self.db_path = db_path

    def call(self, name: str, args: dict[str, Any] | None, ctx: ToolContext) -> dict:
        from ..db import connect

        args = args or {}
        started = time.perf_counter()
        ctx.log("tool_call", tool=name, arguments=args)

        if name not in SPECS:
            result = {"ok": False, "error": {"code": "unknown_tool", "message": f"不存在工具 {name}"}}
            ctx.log("tool_result", tool=name, ok=False, result=result)
            return result

        spec = SPECS[name]
        try:
            if ctx.faults.get(name) == "timeout":
                raise ToolTimeout(f"{name} 调用超时（测试注入）")
            if ctx.faults.get(name) == "error":
                raise ToolExecutionError(f"{name} 执行失败（测试注入）")

            validate(args, spec.parameters)
            conn = connect(self.db_path)
            try:
                if name == "create_task":
                    data = spec.func(conn, ctx=ctx, **args)
                else:
                    data = spec.func(conn, **args)
            finally:
                conn.close()
            result = {"ok": True, "data": data}
        except ConfirmationRequired as exc:
            result = {
                "ok": False,
                "error": {"code": exc.code, "message": str(exc)},
                "staged": exc.staged,
            }
        except DuplicateTask as exc:
            result = {
                "ok": False,
                "error": {"code": exc.code, "message": str(exc)},
                "existing_id": exc.existing_id,
            }
        except (ValidationError, ToolTimeout, ToolExecutionError) as exc:
            result = {"ok": False, "error": {"code": exc.code, "message": str(exc)}}
        except ToolError as exc:
            result = {"ok": False, "error": {"code": exc.code, "message": str(exc)}}
        except Exception as exc:  # 防御性兜底：任何异常都转换为可观测错误
            result = {"ok": False, "error": {"code": "internal_error", "message": str(exc)}}

        result["elapsed_ms"] = round((time.perf_counter() - started) * 1000, 2)
        result["tool"] = name
        result["mutating"] = spec.mutating
        ctx.log("tool_result", tool=name, ok=result["ok"], result=result)
        return result
