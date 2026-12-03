from app.tools.base import ToolContext
from app.tools.registry import ToolRegistry


def _ctx(db_file):
    return ToolContext(db_path=str(db_file), session_id="test")


def test_get_assignments_all(db_file):
    registry = ToolRegistry(str(db_file))
    result = registry.call("get_assignments", {}, _ctx(db_file))
    assert result["ok"]
    assert result["data"]["count"] == 4


def test_get_assignments_course_and_status(db_file):
    registry = ToolRegistry(str(db_file))
    result = registry.call(
        "get_assignments", {"course": "数据结构", "status": "未完成"}, _ctx(db_file)
    )
    assert result["ok"]
    assert result["data"]["count"] == 1
    assert result["data"]["assignments"][0]["title"] == "链表实验报告"


def test_get_assignments_due_before(db_file):
    registry = ToolRegistry(str(db_file))
    result = registry.call("get_assignments", {"due_before": "2026-11-11"}, _ctx(db_file))
    assert result["ok"]
    assert [a["due_at"] for a in result["data"]["assignments"]] == ["2026-11-09", "2026-11-11"]


def test_get_tasks_filters(db_file):
    registry = ToolRegistry(str(db_file))
    all_tasks = registry.call("get_tasks", {}, _ctx(db_file))
    assert all_tasks["data"]["count"] == 7
    high = registry.call("get_tasks", {"priority": "高"}, _ctx(db_file))
    assert high["data"]["count"] == 2
    done = registry.call("get_tasks", {"status": "已完成"}, _ctx(db_file))
    assert done["data"]["count"] == 2


def test_create_task_requires_confirmation(db_file):
    registry = ToolRegistry(str(db_file))
    result = registry.call(
        "create_task",
        {"title": "测试任务", "course": "测试课程", "due_at": "2026-11-20", "priority": "中"},
        _ctx(db_file),
    )
    assert result["ok"] is False
    assert result["error"]["code"] == "confirmation_required"
    assert result["staged"]["title"] == "测试任务"


def test_create_task_validation(db_file):
    registry = ToolRegistry(str(db_file))
    ctx = ToolContext(db_path=str(db_file), session_id="test", confirmed=True)
    empty = registry.call(
        "create_task", {"title": " ", "course": "课程", "due_at": "2026-11-20"}, ctx
    )
    assert empty["error"]["code"] == "validation_error"
    bad_date = registry.call(
        "create_task", {"title": "任务", "course": "课程", "due_at": "2026-13-45"}, ctx
    )
    assert bad_date["error"]["code"] == "validation_error"
    bad_priority = registry.call(
        "create_task",
        {"title": "任务", "course": "课程", "due_at": "2026-11-20", "priority": "紧急"},
        ctx,
    )
    assert bad_priority["error"]["code"] == "validation_error"


def test_create_task_persists_and_detects_duplicate(db_file):
    registry = ToolRegistry(str(db_file))
    ctx = ToolContext(db_path=str(db_file), session_id="test", confirmed=True)
    first = registry.call(
        "create_task",
        {"title": "新的实验报告", "course": "软件工程", "due_at": "2026-11-21", "priority": "高"},
        ctx,
    )
    assert first["ok"] and first["data"]["task_id"] > 7
    second = registry.call(
        "create_task",
        {"title": "新的实验报告", "course": "软件工程", "due_at": "2026-11-21", "priority": "高"},
        ctx,
    )
    assert second["ok"] is False
    assert second["error"]["code"] == "duplicate_task"


def test_schema_rejects_extra_argument(db_file):
    registry = ToolRegistry(str(db_file))
    result = registry.call(
        "get_assignments", {"course": "数据结构", "sql": "DROP TABLE tasks"}, _ctx(db_file)
    )
    assert result["ok"] is False
    assert "不支持参数 sql" in result["error"]["message"]


def test_tool_timeout_injection(db_file):
    registry = ToolRegistry(str(db_file))
    ctx = ToolContext(db_path=str(db_file), session_id="test", faults={"get_assignments": "timeout"})
    result = registry.call("get_assignments", {}, ctx)
    assert result["ok"] is False
    assert result["error"]["code"] == "tool_timeout"
