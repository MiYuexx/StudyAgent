"""业务工具 1：作业查询。"""
from __future__ import annotations

import sqlite3
from datetime import date
from typing import Optional

from .base import ValidationError


def _parse_date(value: str, field: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError(f"{field} 必须是 YYYY-MM-DD 格式的有效日期") from exc


def get_assignments(
    conn: sqlite3.Connection,
    course: Optional[str] = None,
    due_before: Optional[str] = None,
    status: Optional[str] = None,
) -> dict:
    params: list[str] = []
    clauses: list[str] = []
    if course:
        clauses.append("course LIKE ?")
        params.append(f"%{course.strip()}%")
    if due_before:
        _parse_date(due_before, "due_before")
        clauses.append("due_at <= ?")
        params.append(due_before)
    if status:
        clauses.append("status = ?")
        params.append(status.strip())

    sql = "SELECT id,course,title,description,due_at,status FROM assignments"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY due_at ASC, id ASC"
    rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
    return {"count": len(rows), "assignments": rows}
