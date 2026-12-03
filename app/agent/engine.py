"""单 Agent 执行循环：LLM 工具调用 + 本地规划器 + 确认门禁 + 轨迹记录。"""
from __future__ import annotations

import json
import threading
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from .. import config
from ..tools.base import ToolContext
from ..tools.registry import ToolRegistry, openai_tools
from .llm import LLMClient, LLMError
from .planner import LocalPlanner
from .policy import build_system_prompt
from .session import ProposedTask, Session, SessionStore


class TraceWriter:
    def __init__(self, path: Path | str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def write(self, events: list[dict], session_id: str, reply: str, engine: str) -> None:
        if not events:
            return
        stamp = datetime.now().isoformat(timespec="seconds")
        with self._lock:
            with self.path.open("a", encoding="utf-8") as fh:
                for event in events:
                    record = {"ts": stamp, "session": session_id, "engine": engine, **event}
                    fh.write(json.dumps(record, ensure_ascii=False) + "\n")
                fh.write(
                    json.dumps(
                        {"ts": stamp, "session": session_id, "engine": engine, "event": "assistant_message", "content": reply},
                        ensure_ascii=False,
                    )
                    + "\n"
                )


def _is_confirmation(text: str) -> bool:
    if any(k in text for k in ("未确认", "尚未确认", "没有确认", "不确认", "拒绝", "取消")):
        return False
    if text.strip() == "确认":
        return True
    return any(
        k in text
        for k in ("确认创建", "确认写入", "同意创建", "可以创建", "确认加入", "确认创建刚才的待办", "确认创建这些待办")
    )


def _is_rejection(text: str) -> bool:
    return any(k in text for k in ("拒绝创建", "不要创建", "取消创建", "暂不创建", "不创建", "无需创建", "拒绝"))


class Agent:
    def __init__(
        self,
        store: SessionStore,
        db_path: str,
        mode: Optional[str] = None,
        reference=None,
        trace_path: Optional[Path] = None,
    ):
        self.store = store
        self.db_path = str(db_path)
        self.registry = ToolRegistry(self.db_path)
        self.reference = reference or config.reference_date()
        self.planner = LocalPlanner(self.registry, self.reference)
        self.mode = (mode or config.engine_mode()).lower()
        self.llm = LLMClient(
            config.llm_api_key(),
            config.llm_base_url(),
            config.llm_model(),
            config.request_timeout(),
        )
        self.trace_writer = TraceWriter(trace_path or config.log_path())

    # ---------- 对外 ----------
    def handle_message(
        self,
        session_id: str | None,
        text: str,
        faults: Optional[dict[str, str]] = None,
        mode: Optional[str] = None,
    ) -> dict:
        session = self.store.get_or_create(session_id)
        text = (text or "").strip()
        session.add_message("user", text)
        ctx = ToolContext(db_path=self.db_path, session_id=session.session_id, faults=faults or {})
        ctx.log("user_message", content=text)

        if session.confirmation_state == "pending" and (_is_confirmation(text) or _is_rejection(text)):
            reply, engine = self._apply_confirmation(session, text, ctx)
        else:
            selected = (mode or self.mode).lower()
            if selected == "auto":
                selected = "llm" if self.llm.available else "local"
            if selected == "llm" and self.llm.available:
                try:
                    reply, engine = self._llm_turn(session, text, ctx)
                except LLMError as exc:
                    ctx.log("llm_error", message=str(exc))
                    reply = f"[在线模型调用失败：{exc}] 已切换到本地规划器。\n\n" + self.planner.respond(session, text, ctx)
                    engine = "local-fallback"
            elif selected == "llm" and not self.llm.available:
                reply = "[未配置 LLM_API_KEY，已使用本地规划器] \n\n" + self.planner.respond(session, text, ctx)
                engine = "local-fallback"
            else:
                reply = self.planner.respond(session, text, ctx)
                engine = "local"

        session.add_message("assistant", reply)
        session.trace.extend(ctx.trace)
        session.trace = session.trace[-80:]
        self.trace_writer.write(ctx.trace, session.session_id, reply, engine)
        return {
            "session_id": session.session_id,
            "reply": reply,
            "trace": [e for e in ctx.trace if e["event"] != "user_message"],
            "pending": [t.as_dict() for t in session.pending],
            "confirmation_state": session.confirmation_state,
            "engine": engine,
            "reference_date": self.reference.isoformat(),
        }

    def handle_confirmation(self, session_id: str, decision: str, faults: Optional[dict] = None) -> dict:
        text = "确认创建" if decision in ("yes", "approve", "confirm") else "拒绝创建"
        return self.handle_message(session_id, text, faults=faults)

    # ---------- 确认与写入 ----------
    def _apply_confirmation(self, session: Session, text: str, ctx: ToolContext) -> tuple[str, str]:
        if not session.pending:
            return "当前没有待确认的写入计划。", "local"

        if _is_rejection(text):
            count = len(session.pending)
            session.clear_pending("rejected")
            ctx.log("confirmation", decision="rejected", count=count)
            return f"已取消 {count} 条待办的创建，数据库没有任何变化。", "confirmation"

        ctx.log("confirmation", decision="approved", count=len(session.pending))
        confirmed_ctx = ToolContext(
            db_path=self.db_path,
            session_id=ctx.session_id,
            confirmed=True,
            faults=ctx.faults,
            trace=ctx.trace,
        )
        created: list[dict] = []
        failed: list[str] = []
        for task in list(session.pending):
            args = {
                "title": task.title,
                "course": task.course,
                "due_at": task.due_at,
                "priority": task.priority,
                "description": task.description,
            }
            result = self.registry.call("create_task", args, confirmed_ctx)
            if result.get("ok"):
                created.append(
                    {
                        "task_id": result["data"]["task_id"],
                        "title": task.title,
                        "course": task.course,
                        "due_at": task.due_at,
                    }
                )
            else:
                error = result.get("error", {})
                failed.append(f"{task.title}：{error.get('message', '未知错误')}")

        session.last_created = created
        session.clear_pending("approved")
        ctx.log("confirmation_result", created=created, failed=failed)

        if created and not failed:
            ids = "、".join(str(item["task_id"]) for item in created)
            return f"已创建 **{len(created)}** 条待办，任务 ID：{ids}。数据库已更新，可在任务列表核对。", "confirmation"
        if created and failed:
            ids = "、".join(str(item["task_id"]) for item in created)
            return (
                f"已创建 **{len(created)}** 条待办（ID：{ids}）；"
                f"另有 {len(failed)} 条失败：\n- " + "\n- ".join(failed)
                + "\n失败的条目没有写入数据库。"
            ), "confirmation"
        return "创建失败，未写入任何数据：\n- " + "\n- ".join(failed), "confirmation"

    # ---------- LLM 工具调用循环 ----------
    def _llm_turn(self, session: Session, text: str, ctx: ToolContext) -> tuple[str, str]:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": build_system_prompt(self.reference)}
        ]
        for item in session.history[-12:]:
            messages.append({"role": item["role"], "content": item["content"]})

        tools = openai_tools()
        needs_confirmation: list[ProposedTask] = []
        for round_no in range(6):
            ctx.log("llm_call", round=round_no + 1, messages=len(messages))
            message = self.llm.chat(messages, tools=tools)
            tool_calls = message.get("tool_calls") or []
            content = (message.get("content") or "").strip()

            if not tool_calls:
                return content or "模型没有生成有效回答，请重试。", "llm"

            messages.append(
                {
                    "role": "assistant",
                    "content": message.get("content") or "",
                    "tool_calls": tool_calls,
                }
            )
            for call in tool_calls:
                name = call.get("function", {}).get("name", "")
                raw_args = call.get("function", {}).get("arguments") or "{}"
                try:
                    args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
                except json.JSONDecodeError:
                    args = {}
                ctx.log("llm_tool_call", tool=name, arguments=args)

                if name == "create_task":
                    # 写操作：模型永远不能直接执行，只能进入待确认队列
                    proposed = ProposedTask(
                        title=str(args.get("title", "")).strip(),
                        course=str(args.get("course", "")).strip(),
                        due_at=str(args.get("due_at", "")).strip(),
                        priority=str(args.get("priority", "中")),
                        description=str(args.get("description", "")),
                        source="llm",
                    )
                    needs_confirmation.append(proposed)
                    result = {
                        "ok": False,
                        "error": {
                            "code": "confirmation_required",
                            "message": "写入被拦截：必须先向用户展示清单并获得明确确认。",
                        },
                        "tool": name,
                    }
                else:
                    result = self.registry.call(name, args, ctx)

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id", name),
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )

            if needs_confirmation:
                session.propose(needs_confirmation)
                ctx.log("confirmation_requested", count=len(needs_confirmation), source="llm")
                return self._proposal_reply(session), "llm"

        return "本轮工具调用轮次超过上限，已停止。没有执行任何未确认的写入。", "llm"

    def _proposal_reply(self, session: Session) -> str:
        lines = [f"我准备创建 **{len(session.pending)}** 条待办（尚未写入数据库）："]
        for idx, task in enumerate(session.pending, 1):
            lines.append(f"{idx}. {task.title}｜{task.course}｜{task.due_at}｜优先级 {task.priority}")
        lines.append("")
        lines.append("请回复“确认创建”后我再写入；回复“拒绝创建”则不会产生任何数据。")
        return "\n".join(lines)
