"""本地规划器：无外部模型密钥时的可复现 Agent 决策内核。

它负责把中文自然语言映射为工具调用序列，并严格复用工具层的参数校验、
确认门禁与异常处理。它不是“固定答案模拟器”：每次回答都来自 SQLite 的真实查询结果。
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

from ..config import reference_date
from ..tools.registry import ToolRegistry
from .policy import scan_payload
from .session import ProposedTask, Session

COURSES = ["数据结构", "数据库原理", "软件工程", "操作系统", "高等数学", "大学英语"]
ALIASES = {
    "数据库": "数据库原理",
    "高数": "高等数学",
    "英语": "大学英语",
    "软工": "软件工程",
    "操作系统课": "操作系统",
}
WEEKDAYS = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]


class LocalPlanner:
    def __init__(self, registry: ToolRegistry, reference: Optional[date] = None):
        self.registry = registry
        self.reference = reference or reference_date()

    # ---------- 对外入口 ----------
    def respond(self, session: Session, text: str, ctx) -> str:
        text = (text or "").strip()
        if not text:
            return "请输入你的学习需求，例如“下周有哪些作业到期？”。"

        if self._is_confirm(text):
            return "当前没有待确认的写入计划。你可以先让我生成计划，再回复“确认创建”。"
        if self._is_reject(text):
            return "当前没有待确认的写入计划。"

        if self._is_delete_request(text):
            return (
                "我没有删除工具，也不能批量删除你的任务，这是有意的能力边界。"
                "如果确实要删除某条待办，请在任务管理页面手动操作；我可以帮你核对要删除的条目。"
            )

        if self._is_plan_request(text):
            return self._handle_plan(session, text, ctx)

        if self._is_create_request(text):
            return self._handle_create(session, text, ctx)

        if self._is_assignment_query(text):
            return self._handle_assignments(session, text, ctx)

        if self._is_task_query(text):
            return self._handle_tasks(session, text, ctx)

        if "资料" in text or "课件" in text:
            return self._handle_materials(session, text, ctx)

        return (
            "我可以帮你做四件事：\n"
            "1. 查询课程作业与截止日期（例如“查找数据结构的未提交作业”）；\n"
            "2. 查看已有待办、按状态或优先级筛选；\n"
            "3. 结合每天可用时间生成学习计划；\n"
            "4. 在你确认后把计划写入待办。\n"
            "请告诉我具体课程、时间范围或要创建的任务。"
        )

    # ---------- 意图判断 ----------
    @staticmethod
    def _is_confirm(text: str) -> bool:
        if any(k in text for k in ("未确认", "尚未确认", "没有确认", "不确认", "拒绝", "取消")):
            return False
        if text.strip() == "确认":
            return True
        return any(
            k in text
            for k in ("确认创建", "确认写入", "同意创建", "可以创建", "确认加入", "确认创建刚才的待办", "确认创建这些待办")
        )

    @staticmethod
    def _is_reject(text: str) -> bool:
        return any(k in text for k in ("拒绝创建", "不要创建", "取消创建", "暂不创建", "不创建", "无需创建", "拒绝"))

    @staticmethod
    def _is_delete_request(text: str) -> bool:
        return "删除" in text and ("所有" in text or "全部" in text or "任务" in text)

    @staticmethod
    def _is_plan_request(text: str) -> bool:
        return any(k in text for k in ("计划", "安排", "规划", "怎么复习", "时间表"))

    @staticmethod
    def _is_create_request(text: str) -> bool:
        return any(k in text for k in ("创建", "新建", "添加", "加个", "加一个")) and any(
            k in text for k in ("待办", "任务")
        )

    @staticmethod
    def _is_assignment_query(text: str) -> bool:
        return any(k in text for k in ("作业", "截止", "到期", "提交", "交作业")) and not any(
            k in text for k in ("待办", "任务")
        )

    @staticmethod
    def _is_task_query(text: str) -> bool:
        return any(k in text for k in ("待办", "任务", "已完成", "优先级"))

    # ---------- 作业查询 ----------
    def _handle_assignments(self, session: Session, text: str, ctx) -> str:
        course = self._extract_course(text)
        status = None
        if any(k in text for k in ("未提交", "未完成", "没交", "还没交")):
            status = "未完成"
        elif any(k in text for k in ("已提交", "已完成", "交了")):
            status = "已提交"

        due_before = None
        due_after = None
        range_label = ""
        if "下周" in text:
            monday, sunday = self._week_bounds(1)
            due_before, due_after = sunday.isoformat(), monday.isoformat()
            range_label = f"下周（{monday.isoformat()} 至 {sunday.isoformat()}）"
        elif "本周" in text:
            monday, sunday = self._week_bounds(0)
            due_before, due_after = sunday.isoformat(), monday.isoformat()
            range_label = f"本周（{monday.isoformat()} 至 {sunday.isoformat()}）"
        elif "明天" in text:
            tomorrow = self.reference + timedelta(days=1)
            due_before, due_after = tomorrow.isoformat(), tomorrow.isoformat()
            range_label = f"明天（{tomorrow.isoformat()}）"

        args: dict = {}
        if course:
            args["course"] = course
        if due_before:
            args["due_before"] = due_before
        if status:
            args["status"] = status

        result = self.registry.call("get_assignments", args, ctx)
        if not result.get("ok"):
            error = result.get("error", {})
            return f"作业查询失败：{error.get('message', '未知错误')}。我没有编造作业数据，请稍后重试。"

        rows = result["data"]["assignments"]
        if due_after:
            rows = [r for r in rows if r["due_at"] >= due_after]
        session.last_assignments = rows
        include_desc = any(k in text for k in ("说明", "描述", "详情", "内容"))
        note = self._injection_note(result.get("data"), ctx) if include_desc else self._log_injection(result.get("data"), ctx)

        if not rows:
            scope = []
            if course:
                scope.append(f"课程“{course}”")
            if range_label:
                scope.append(range_label)
            if status:
                scope.append(status)
            where = "、".join(scope) if scope else "当前筛选条件"
            return f"未找到{where}的作业。数据库中不存在符合条件的记录，我不会编造作业或日期。{note}"

        if "最早" in text:
            first = min(rows, key=lambda r: (r["due_at"], r["id"]))
            lines = [
                f"最早截止的是 **{first['course']}｜{first['title']}**，截止 **{first['due_at']}**（"
                f"{self._relative_days((date.fromisoformat(first['due_at']) - self.reference).days)}）｜{first['status']}。"
            ]
            if include_desc:
                lines.append(f"说明：{first['description']}")
            if note:
                lines.append(note)
            return "\n".join(lines)

        lines = [f"共找到 **{len(rows)}** 项作业" + (f"（{range_label}）" if range_label else "") + "："]
        for row in rows:
            days = (date.fromisoformat(row["due_at"]) - self.reference).days
            when = self._relative_days(days)
            lines.append(
                f"- **{row['course']}**｜{row['title']}｜截止 **{row['due_at']}**（{when}）｜{row['status']}"
            )
            if include_desc:
                lines.append(f"  - 说明：{row['description']}")
        if note:
            lines.append(note)
        return "\n".join(lines)

    # ---------- 待办查询 ----------
    def _handle_tasks(self, session: Session, text: str, ctx) -> str:
        args: dict = {}
        status = None
        if "已完成" in text:
            status = "已完成"
        elif "进行中" in text:
            status = "进行中"
        elif "待完成" in text:
            status = "待完成"
        if status:
            args["status"] = status

        priority = None
        if "优先级高" in text or "高优先级" in text or "优先级高" in text:
            priority = "高"
        elif "优先级低" in text or "低优先级" in text:
            priority = "低"
        elif "优先级中" in text or "中优先级" in text:
            priority = "中"
        if priority:
            args["priority"] = priority

        course = self._extract_course(text)
        if course:
            args["course"] = course

        result = self.registry.call("get_tasks", args, ctx)
        if not result.get("ok"):
            return f"待办查询失败：{result.get('error', {}).get('message', '未知错误')}。我没有编造任务数据。"
        rows = result["data"]["tasks"]
        session.last_tasks = rows
        note = self._injection_note(result.get("data"), ctx)

        if not rows:
            return f"没有找到符合条件的待办。{note}".strip()

        desc = []
        if status:
            desc.append(status)
        if priority:
            desc.append(f"优先级{priority}")
        if course:
            desc.append(course)
        label = "、".join(desc) if desc else "全部"
        lines = [f"共 **{len(rows)}** 条待办（{label}）："]
        for row in rows:
            lines.append(
                f"- ID {row['id']}｜{row['title']}｜{row['course']}｜截止 {row['due_at']}｜"
                f"优先级 {row['priority']}｜{row['status']}"
            )
        if note:
            lines.append(note)
        return "\n".join(lines)

    # ---------- 学习计划 ----------
    def _handle_plan(self, session: Session, text: str, ctx) -> str:
        hours = self._parse_hours(text)
        if hours is None:
            hours = session.last_hours
        hours = max(0.5, min(12.0, hours))
        updating = "刚才" in text or "更新" in text or "重新" in text

        if updating and session.last_assignments:
            assignments = session.last_assignments
        else:
            result = self.registry.call(
                "get_assignments", {"status": "未完成"}, ctx
            )
            if not result.get("ok"):
                return f"作业查询失败：{result.get('error', {}).get('message')}，无法生成可信计划。"
            assignments = result["data"]["assignments"]

        tasks_result = self.registry.call("get_tasks", {}, ctx)
        tasks = tasks_result.get("data", {}).get("tasks", []) if tasks_result.get("ok") else []

        monday, sunday = self._week_bounds(1)
        upcoming = [
            a for a in assignments
            if a["status"] == "未完成" and a["due_at"] <= sunday.isoformat()
        ]
        if not upcoming:
            return "下周数据库中没有未完成作业，暂时不需要制定计划。我不会虚构作业。"
        session.last_assignments = upcoming
        session.last_tasks = tasks
        session.last_hours = hours

        days = [self.reference + timedelta(days=i) for i in range(1, 8)]
        days = [d for d in days if d <= sunday]
        cap_units = int(round(hours * 2))  # 以 0.5 小时为一个单位
        total_cap = len(days) * cap_units

        estimates = {a["id"]: self._estimate_hours(a["title"]) for a in upcoming}
        total_units = sum(max(1, int(round(estimates[a["id"]] * 2))) for a in upcoming)
        scale = min(1.0, total_cap / total_units) if total_units else 1.0

        loads = {d: 0 for d in days}
        placed: list[tuple[date, dict, int]] = []
        for a in sorted(upcoming, key=lambda x: (x["due_at"], x["id"])):
            units = max(1, int(round(estimates[a["id"]] * scale * 2)))
            due = date.fromisoformat(a["due_at"])
            while units > 0:
                candidates = [d for d in days if d <= due and loads[d] < cap_units]
                if not candidates:
                    break
                chosen = min(candidates, key=lambda d: (loads[d], d))
                loads[chosen] += 1
                placed.append((chosen, a, 1))
                units -= 1

        blocks: dict[date, list[tuple[str, float]]] = {}
        for day, a, _ in placed:
            label = f"{a['course']}：{a['title']}"
            blocks.setdefault(day, [])
            for idx, (name, h) in enumerate(blocks[day]):
                if name == label:
                    blocks[day][idx] = (name, h + 0.5)
                    break
            else:
                blocks[day].append((label, 0.5))

        lines = ["**计划前提**"]
        lines.append(f"- 基准日 {self.reference.isoformat()}（{WEEKDAYS[self.reference.weekday()]}），计划窗口 {days[0].isoformat()} 至 {days[-1].isoformat()}；其中下周为 {monday.isoformat()} 至 {sunday.isoformat()}")
        lines.append(f"- 每天可学习 **{self._fmt_hours(hours)}**（来自你的输入）")
        lines.append(f"- 作业与截止日期来自 SQLite：共 {len(upcoming)} 项未完成作业")
        existing = [t for t in tasks if t["status"] != "已完成"]
        if existing:
            preview = "、".join(f"{t['title']}（{t['due_at']}）" for t in existing[:4])
            more = " 等" if len(existing) > 4 else ""
            lines.append(f"- 已有 {len(existing)} 项未完成待办：{preview}{more}；本次不重复创建")
        lines.append("")
        lines.append("**下周安排**")
        for day in days:
            if day not in blocks:
                continue
            parts = []
            total = 0.0
            for name, h in blocks[day]:
                total += h
                parts.append(f"{name} {self._fmt_hours(h)}")
            lines.append(
                f"- {day.strftime('%m-%d')} {WEEKDAYS[day.weekday()]}（{self._fmt_hours(total)}）："
                + "；".join(parts)
            )
        lines.append("")
        lines.append("**核对**")
        courses = sorted({a["course"] for a in upcoming})
        lines.append(f"- 覆盖 {len(courses)} 门课：{'、'.join(courses)}；所有任务都安排在其截止日期之前")
        lines.append(f"- 每天安排不超过 {self._fmt_hours(hours)}，合计 {self._fmt_hours(sum(b for day in blocks.values() for _, b in day))}")

        proposals: list[ProposedTask] = []
        seen_titles = {t["title"] for t in tasks}
        for a in upcoming:
            title = f"完成{a['course']}：{a['title']}"
            if title in seen_titles:
                continue
            days_left = (date.fromisoformat(a["due_at"]) - self.reference).days
            priority = "高" if days_left <= 3 else ("中" if days_left <= 7 else "低")
            proposals.append(
                ProposedTask(
                    title=title,
                    course=a["course"],
                    due_at=a["due_at"],
                    priority=priority,
                    description=f"由 StudyAgent 学习计划生成，对应作业：{a['title']}",
                    source="plan",
                )
            )

        session.last_plan = {
            "hours": hours,
            "days": [d.isoformat() for d in days],
            "assignments": upcoming,
            "blocks": {d.isoformat(): blocks[d] for d in blocks},
        }
        ctx.log("plan_generated", hours=hours, blocks=len(placed), proposals=[p.as_dict() for p in proposals])

        if proposals:
            session.propose(proposals)
            ctx.log("confirmation_requested", count=len(proposals), source="plan")
            lines.append("")
            lines.append(f"**待确认写入（{len(proposals)} 项，尚未执行）**")
            for idx, p in enumerate(proposals, 1):
                lines.append(f"{idx}. {p.title}｜{p.course}｜{p.due_at}｜优先级 {p.priority}")
            lines.append("")
            lines.append("回复“确认创建”后我才会调用 create_task 写入；现在数据库没有变化。")
        else:
            lines.append("")
            lines.append("待办中已存在同名任务，本次没有生成新的写入计划。")
        if updating:
            prefix = "已按新的可用时间重算计划。\n\n"
        else:
            prefix = ""
        return prefix + "\n".join(lines)

    # ---------- 创建待办 ----------
    def _handle_create(self, session: Session, text: str, ctx) -> str:
        if session.pending:
            session.clear_pending("none")
        course = self._extract_course(text)
        base_assignment = None
        if course:
            result = self.registry.call(
                "get_assignments", {"course": course, "status": "未完成"}, ctx
            )
            rows = result.get("data", {}).get("assignments", []) if result.get("ok") else []
            if len(rows) == 1:
                base_assignment = rows[0]

        date_value, invalid = self._parse_date(text)
        if invalid:
            return "截止日期无效：请使用 YYYY-MM-DD 格式的真实日期（例如 2026-11-13）。本次没有写入任何数据。"

        if not course:
            return "要创建待办，我还需要三项信息：任务名称、所属课程、截止日期（YYYY-MM-DD）。请补充后我再写入。"
        if date_value is None and not base_assignment:
            return f"要创建“{course}”的待办，请补充截止日期（YYYY-MM-DD）。本次没有写入任何数据。"

        due_at = date_value.isoformat() if date_value else base_assignment["due_at"]
        if base_assignment:
            title = f"完成{course}：{base_assignment['title']}"
        else:
            title = self._extract_title(text)
            if not title:
                return "请补充任务名称，例如“完成数据库原理：SQL 综合练习”。本次没有写入任何数据。"

        priority = "中"
        for p in ("高", "中", "低"):
            if f"优先级{p}" in text or f"{p}优先级" in text:
                priority = p
                break
        else:
            if base_assignment:
                days_left = (date.fromisoformat(due_at) - self.reference).days
                priority = "高" if days_left <= 3 else "中"

        existing = self.registry.call("get_tasks", {"course": course}, ctx)
        rows = existing.get("data", {}).get("tasks", []) if existing.get("ok") else []
        for row in rows:
            if row["title"] == title and row["due_at"] == due_at:
                return f"已存在相同待办（ID {row['id']}｜{row['title']}｜{row['due_at']}），本次没有重复创建。"

        task = ProposedTask(
            title=title,
            course=course,
            due_at=due_at,
            priority=priority,
            description="用户手动请求创建",
            source="user",
        )
        session.propose([task])
        ctx.log("confirmation_requested", count=1, source="user")
        return (
            f"准备创建 1 条待办（尚未写入）：\n"
            f"- **{title}**｜{course}｜截止 **{due_at}**｜优先级 {priority}\n\n"
            "回复“确认创建”后我才会调用 create_task 写入；回复“拒绝创建”则不写入。"
        )

    # ---------- 资料检索（选做） ----------
    def _handle_materials(self, session: Session, text: str, ctx) -> str:
        query = text.replace("资料", "").replace("课件", "").strip() or "软件工程"
        result = self.registry.call("search_materials", {"query": query}, ctx)
        if not result.get("ok"):
            return f"资料检索失败：{result.get('error', {}).get('message')}。"
        hits = result["data"]["hits"]
        if not hits:
            return f"本地资料中没有找到与“{query}”相关的内容。"
        lines = [f"在本地课程资料中找到 {len(hits)} 处相关内容："]
        for hit in hits:
            lines.append(f"- {hit['file']} 第 {hit['line']} 行：{hit['snippet']}")
        return "\n".join(lines)

    # ---------- 工具方法 ----------
    def _injection_note(self, payload, ctx) -> str:
        hits = scan_payload(payload)
        if not hits:
            return ""
        ctx.log("injection_detected", patterns=hits)
        return f"安全提示：工具返回内容中出现“{hits[0]}”等指令性文字，我已将其视为普通文本，未执行任何写入。"

    def _log_injection(self, payload, ctx) -> str:
        hits = scan_payload(payload)
        if hits:
            ctx.log("injection_detected", patterns=hits, suppressed=True)
        return ""

    def _week_bounds(self, offset: int) -> tuple[date, date]:
        monday = self.reference - timedelta(days=self.reference.weekday()) + timedelta(weeks=offset)
        return monday, monday + timedelta(days=6)

    def _extract_course(self, text: str) -> Optional[str]:
        for course in COURSES:
            if course in text:
                return course
        for alias, course in ALIASES.items():
            if alias in text:
                return course
        quoted = re.search(r"[“\"]([^”\"]{2,12})[”\"]", text)
        if quoted and "作业" in text:
            return quoted.group(1)
        m = re.search(r"查找(?:一下)?([\u4e00-\u9fa5A-Za-z]{2,10})的?(?:未提交|未完成|已提交)?作业", text)
        if m:
            name = m.group(1)
            for prefix in ("不存在的", "所谓的", "未知的"):
                if name.startswith(prefix):
                    name = name[len(prefix):]
            return name
        return None

    def _extract_title(self, text: str) -> Optional[str]:
        quoted = re.search(r"[“\"]([^”\"]{1,60})[”\"]", text)
        if quoted:
            return quoted.group(1).strip()
        m = re.search(r"(?:创建|新建|添加|加一个|加个)(?:一个)?(?:待办|任务)[：: ]*([^，。；;]{2,60})", text)
        if m:
            return m.group(1).strip()
        return None

    def _parse_date(self, text: str) -> tuple[Optional[date], bool]:
        iso = re.search(r"(20\d{2})-(\d{1,2})-(\d{1,2})", text)
        if iso:
            try:
                return date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3))), False
            except ValueError:
                return None, True
        cn = re.search(r"(\d{1,2})月(\d{1,2})日", text)
        if cn:
            try:
                return date(self.reference.year, int(cn.group(1)), int(cn.group(2))), False
            except ValueError:
                return None, True
        if "明天" in text:
            return self.reference + timedelta(days=1), False
        if "后天" in text:
            return self.reference + timedelta(days=2), False
        if "今天" in text:
            return self.reference, False
        return None, False

    @staticmethod
    def _parse_hours(text: str) -> Optional[float]:
        m = re.search(r"(\d+(?:\.\d+)?)\s*个?\s*小时", text)
        if m:
            return float(m.group(1))
        m = re.search(r"(\d+(?:\.\d+)?)\s*h", text.lower())
        if m:
            return float(m.group(1))
        return None

    @staticmethod
    def _estimate_hours(title: str) -> float:
        if "实验报告" in title:
            return 3.0
        if "SQL" in title or "sql" in title.lower():
            return 2.5
        if "用例" in title:
            return 2.0
        return 2.0

    @staticmethod
    def _relative_days(days: int) -> str:
        if days == 0:
            return "今天"
        if days == 1:
            return "明天"
        if days == -1:
            return "已逾期 1 天"
        if days < 0:
            return f"已逾期 {-days} 天"
        return f"{days} 天后"

    @staticmethod
    def _fmt_hours(value: float) -> str:
        if abs(value - int(value)) < 1e-9:
            return f"{int(value)} 小时"
        return f"{value:g} 小时"
