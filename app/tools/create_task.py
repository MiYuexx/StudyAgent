"""业务工具 3：创建待办（写入，必须经过用户确认）。"""
from __future__ import annotations

import sqlite3
from datetime import date, datetime
from typing import Optional

from .base import ConfirmationRequired, DuplicateTask, ToolExecutionError, ToolContext, ValidationError

PRIORITIES = ("高", "中", "低")


def create_task(
    conn: sqlite3.Connection,
    title: str,
    course: str,
    due_at: str,
    priority: str = "中",
    description: str = "",
    ctx: Optional[ToolContext] = None,
) -> dict:
    title = (title or "").strip()
    course = (course or "").strip()
    description = (description or "").strip()
    priority = (priority or "中").strip()

    if not title:
        raise ValidationError("任务名称不能为空")
    if len(title) > 100:
        raise ValidationError("任务名称不能超过 100 字")
    if not course:
        raise ValidationError("所属课程不能为空")
    if len(course) > 60:
        raise ValidationError("所属课程不能超过 60 字")
    if len(description) > 1000:
        raise ValidationError("任务描述不能超过 1000 字")
    if priority not in PRIORITIES:
        raise ValidationError("优先级必须是 高/中/低 之一")
    try:
        date.fromisoformat(due_at)
    except (ValueError, TypeError) as exc:
        raise ValidationError("截止日期必须是 YYYY-MM-DD 格式的有效日期") from exc

    staged = {
        "title": title,
        "course": course,
        "due_at": due_at,
        "priority": priority,
        "description": description,
    }
    if ctx is None or not ctx.confirmed:
        raise ConfirmationRequired("写入操作尚未获得用户确认", staged)

    existing = conn.execute(
        "SELECT id FROM tasks WHERE title=? AND course=? AND due_at=?",
        (title, course, due_at),
    ).fetchone()
    if existing:
        raise DuplicateTask(f"已存在相同待办（ID={existing['id']}）", existing["id"])

    now = datetime.now().isoformat(timespec="seconds")
    try:
        cur = conn.execute(
            "INSERT INTO tasks(title,course,description,due_at,priority,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (title, course, description, due_at, priority, "待完成", now, now),
        )
        conn.commit()
    except sqlite3.Error as exc:
        conn.rollback()
        raise ToolExecutionError(f"写入数据库失败：{exc}") from exc

    return {
        "created": True,
        "task_id": cur.lastrowid,
        "title": title,
        "course": course,
        "due_at": due_at,
        "priority": priority,
        "status": "待完成",
    }
