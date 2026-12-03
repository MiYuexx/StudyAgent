from app.agent import Agent, SessionStore
from app.agent.llm import LLMError
from app.db import connect


class FakeLLM:
    available = True

    def __init__(self, responses):
        self.responses = responses
        self.calls = 0

    def chat(self, messages, tools=None, temperature=0.2):
        self.calls += 1
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def _agent(db_file, tmp_path, responses):
    agent = Agent(SessionStore(), str(db_file), mode="llm", trace_path=str(tmp_path / "llm.jsonl"))
    agent.llm = FakeLLM(responses)
    return agent


def _count(db_file):
    with connect(db_file) as conn:
        return conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]


def _tool_call(name, args, cid="call-1"):
    return {"id": cid, "type": "function", "function": {"name": name, "arguments": args}}


def test_llm_tool_call_then_answer(db_file, tmp_path):
    agent = _agent(
        db_file,
        tmp_path,
        [
            {"content": "", "tool_calls": [_tool_call("get_assignments", '{"course": "数据结构"}')]},
            {"content": "数据结构的链表实验报告截止 2026-11-09。"},
        ],
    )
    result = agent.handle_message("llm1", "查一下数据结构的作业")
    assert "2026-11-09" in result["reply"]
    tools = [e["tool"] for e in result["trace"] if e["event"] == "tool_call"]
    assert tools == ["get_assignments"]


def test_llm_create_task_is_blocked_without_confirmation(db_file, tmp_path):
    before = _count(db_file)
    agent = _agent(
        db_file,
        tmp_path,
        [
            {
                "content": "",
                "tool_calls": [
                    _tool_call(
                        "create_task",
                        '{"title": "LLM 直接创建", "course": "软件工程", "due_at": "2026-11-21"}',
                    )
                ],
            }
        ],
    )
    result = agent.handle_message("llm2", "直接创建这个待办")
    assert len(result["pending"]) == 1
    assert "确认创建" in result["reply"]
    assert _count(db_file) == before


def test_llm_batch_create_staged_together(db_file, tmp_path):
    before = _count(db_file)
    agent = _agent(
        db_file,
        tmp_path,
        [
            {
                "content": "",
                "tool_calls": [
                    _tool_call("create_task", '{"title": "任务A", "course": "课程A", "due_at": "2026-11-21"}', "c1"),
                    _tool_call("create_task", '{"title": "任务B", "course": "课程B", "due_at": "2026-11-22"}', "c2"),
                ],
            }
        ],
    )
    result = agent.handle_message("llm3", "批量创建两个待办")
    assert len(result["pending"]) == 2
    assert _count(db_file) == before
    confirmed = agent.handle_confirmation("llm3", "yes")
    assert _count(db_file) == before + 2
    assert "已创建 **2** 条待办" in confirmed["reply"]


def test_llm_error_falls_back_to_local(db_file, tmp_path):
    agent = _agent(db_file, tmp_path, [LLMError("连接超时")])
    result = agent.handle_message("llm4", "查看我的全部待办")
    assert result["engine"] == "local-fallback"
    assert "在线模型调用失败" in result["reply"]
    assert "共 **7** 条待办" in result["reply"]
