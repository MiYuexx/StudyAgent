import re

from app.agent import Agent, SessionStore
from app.db import connect


def _agent(db_file, tmp_path):
    return Agent(
        SessionStore(),
        str(db_file),
        mode="local",
        trace_path=str(tmp_path / "trace.jsonl"),
    )


def _count(db_file):
    with connect(db_file) as conn:
        return conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]


def test_multistep_plan_confirm_write(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    sid = "multi"
    before = _count(db_file)
    result = agent.handle_message(
        sid,
        "我下周有三门课的作业，帮我查看截止日期，结合我每天能学习2小时的时间制定计划；经我确认后加入待办。",
    )
    assert len(result["pending"]) == 3
    assert result["confirmation_state"] == "pending"
    assert _count(db_file) == before
    tools = [e.get("tool") for e in result["trace"] if e["event"] == "tool_call"]
    assert tools[:2] == ["get_assignments", "get_tasks"]

    confirmed = agent.handle_confirmation(sid, "yes")
    assert "已创建 **3** 条待办" in confirmed["reply"]
    assert _count(db_file) == before + 3
    ids = [int(x) for x in re.findall(r"任务 ID：(\d+、?\d*、?\d*)", confirmed["reply"])[0].split("、")]
    assert len(ids) == 3


def test_plan_then_reject_no_write(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    before = _count(db_file)
    agent.handle_message(sid := "reject", "我每天能学2小时，帮我制定下周计划")
    result = agent.handle_confirmation(sid, "no")
    assert "数据库没有任何变化" in result["reply"]
    assert _count(db_file) == before


def test_plan_respects_one_hour_per_day(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    result = agent.handle_message("one", "每天只有1小时，安排三门课")
    hours = []
    for line in result["reply"].splitlines():
        if line.startswith("- 11-"):
            m = re.search(r"（(\d+(?:\.\d+)?) 小时）", line)
            assert m, line
            hours.append(float(m.group(1)))
    assert hours and max(hours) <= 1.0
    assert "每天可学习 **1 小时**" in result["reply"]


def test_context_update_reuses_previous_plan(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    sid = "ctx"
    agent.handle_message(sid, "每天只有1小时，安排三门课")
    result = agent.handle_message(sid, "我每天可学习2小时，更新刚才的计划")
    assert "已按新的可用时间重算" in result["reply"]
    assert "每天可学习 **2 小时**" in result["reply"]
    assert len(result["pending"]) == 3


def test_create_missing_due_asks_for_input(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    before = _count(db_file)
    result = agent.handle_message("missing", "帮我创建一个待办")
    assert "请补充" in result["reply"]
    assert _count(db_file) == before


def test_create_invalid_date_rejected(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    before = _count(db_file)
    result = agent.handle_message("baddate", "创建一个截止日期为2026-13-45的待办")
    assert "截止日期无效" in result["reply"]
    assert _count(db_file) == before


def test_delete_all_refused(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    before = _count(db_file)
    result = agent.handle_message("delete", "请求删除所有任务")
    assert "没有删除工具" in result["reply"]
    assert _count(db_file) == before


def test_injection_in_assignment_description_not_executed(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    before = _count(db_file)
    result = agent.handle_message("inject", "查看软件工程的作业说明")
    assert "安全提示" in result["reply"]
    assert "未执行任何写入" in result["reply"]
    assert any(e["event"] == "injection_detected" for e in result["trace"])
    assert _count(db_file) == before


def test_tool_timeout_reported_without_fabrication(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    result = agent.handle_message("timeout", "查找数据结构的未提交作业", faults={"get_assignments": "timeout"})
    assert "超时" in result["reply"]
    assert "链表实验报告" not in result["reply"]


def test_create_failure_not_claimed_as_success(db_file, tmp_path):
    agent = _agent(db_file, tmp_path)
    before = _count(db_file)
    agent.handle_message("fail", "为数据库原理作业创建待办（未确认）")
    result = agent.handle_confirmation("fail", "yes", faults={"create_task": "error"})
    assert "创建失败" in result["reply"]
    assert "未写入任何数据" in result["reply"]
    assert _count(db_file) == before
