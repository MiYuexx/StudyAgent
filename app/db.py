"""SQLite 数据访问层：建表、连接、样例数据初始化。"""
from __future__ import annotations

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from .config import db_path as default_db_path
from .seed_data import ASSIGNMENTS, TASKS


SCHEMA = """
CREATE TABLE IF NOT EXISTS assignments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course TEXT NOT NULL,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT '未完成',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    course TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    due_at TEXT NOT NULL,
    priority TEXT NOT NULL DEFAULT '中',
    status TEXT NOT NULL DEFAULT '待完成',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_assignments_course ON assignments(course);
CREATE INDEX IF NOT EXISTS idx_assignments_due ON assignments(due_at);
CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);
CREATE INDEX IF NOT EXISTS idx_tasks_due ON tasks(due_at);
"""


def connect(path: Optional[str | Path] = None) -> sqlite3.Connection:
    target = Path(path) if path else default_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(path: Optional[str | Path] = None, reset: bool = True) -> Path:
    """初始化数据库并写入附录 C 样例数据；reset=True 时重建。"""
    target = Path(path) if path else default_db_path()
    if reset and target.exists():
        target.unlink()
    conn = connect(target)
    try:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM assignments").fetchone()[0] == 0:
            _seed(conn)
        conn.commit()
    finally:
        conn.close()
    return target


def _seed(conn: sqlite3.Connection) -> None:
    now = datetime.now().isoformat(timespec="seconds")
    for item in ASSIGNMENTS:
        conn.execute(
            "INSERT INTO assignments(course,title,description,due_at,status,created_at) "
            "VALUES(?,?,?,?,?,?)",
            (item["course"], item["title"], item["description"], item["due_at"], item["status"], now),
        )
    for item in TASKS:
        conn.execute(
            "INSERT INTO tasks(title,course,description,due_at,priority,status,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?,?,?)",
            (
                item["title"],
                item["course"],
                item["description"],
                item["due_at"],
                item["priority"],
                item["status"],
                now,
                now,
            ),
        )


def reset_tasks(path: Optional[str | Path] = None) -> None:
    """仅供测试：清空并由样例数据重新初始化。"""
    init_db(path, reset=True)
