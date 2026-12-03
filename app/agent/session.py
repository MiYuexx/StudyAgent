"""会话状态：多轮上下文、待确认计划与执行轨迹。"""
from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any


@dataclass
class ProposedTask:
    title: str
    course: str
    due_at: str
    priority: str = "中"
    description: str = ""
    source: str = "plan"

    def as_dict(self) -> dict[str, Any]:
        return {
            "title": self.title,
            "course": self.course,
            "due_at": self.due_at,
            "priority": self.priority,
            "description": self.description,
            "source": self.source,
        }


@dataclass
class Session:
    session_id: str
    created_at: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    history: list[dict[str, str]] = field(default_factory=list)
    trace: list[dict[str, Any]] = field(default_factory=list)
    last_assignments: list[dict] = field(default_factory=list)
    last_tasks: list[dict] = field(default_factory=list)
    last_plan: dict[str, Any] | None = None
    last_hours: float = 2.0
    pending: list[ProposedTask] = field(default_factory=list)
    confirmation_state: str = "none"  # none / pending / approved / rejected
    last_created: list[dict] = field(default_factory=list)

    def add_message(self, role: str, content: str) -> None:
        self.history.append({"role": role, "content": content})
        self.history = self.history[-16:]

    def propose(self, tasks: list[ProposedTask], note: str = "") -> None:
        self.pending = tasks
        self.confirmation_state = "pending" if tasks else "none"
        self.last_plan = self.last_plan or {}
        if note:
            self.last_plan["note"] = note

    def clear_pending(self, state: str) -> None:
        self.pending = []
        self.confirmation_state = state

    def public_state(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "confirmation_state": self.confirmation_state,
            "pending": [t.as_dict() for t in self.pending],
            "last_hours": self.last_hours,
            "turns": len([m for m in self.history if m["role"] == "user"]),
        }


class SessionStore:
    def __init__(self) -> None:
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def get_or_create(self, session_id: str | None = None) -> Session:
        with self._lock:
            sid = session_id or f"s-{uuid.uuid4().hex[:12]}"
            if sid not in self._sessions:
                self._sessions[sid] = Session(session_id=sid)
            return self._sessions[sid]

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def reset(self) -> None:
        with self._lock:
            self._sessions.clear()
