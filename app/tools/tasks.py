"""业务工具 2：待办查询。"""
from __future__ import annotations

import sqlite3
from typing import Optional


def get_tasks(
    conn: sqlite3.Connection,
    status: Optional[str] = None,
    course: Optional[str] = None,
    priority: Optional[str] = None,
) -> dict:
    params: list[str] = []
    clauses: list[str] = []
    if status:
        clauses.append("status = ?")
        params.append(status.strip())
    if course:
        clauses.append("course LIKE ?")
        params.append(f"%{course.strip()}%")
    if priority:
        clauses.append("priority = ?")
        params.append(priority.strip())

    sql = "SELECT id,title,course,description,due_at,priority,status,created_at FROM tasks"
    if clauses:
        sql += " WHERE " + " AND ".join(clauses)
    sql += " ORDER BY due_at ASC, id ASC"
    rows = [dict(row) for row in conn.execute(sql, params).fetchall()]
    return {"count": len(rows), "tasks": rows}
