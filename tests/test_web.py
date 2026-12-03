import json

from app import create_app
from app.db import connect


def _client(db_file):
    app = create_app(db_file, mode="local")
    app.config.update(TESTING=True)
    return app.test_client(), app


def _count(db_file):
    with connect(db_file) as conn:
        return conn.execute("SELECT COUNT(*) FROM tasks").fetchone()[0]


def test_index_page(db_file):
    client, _ = _client(db_file)
    resp = client.get("/")
    assert resp.status_code == 200
    html = resp.get_data(as_text=True)
    assert "StudyAgent" in html
    assert "工具轨迹" in html


def test_chat_api_and_confirm(db_file):
    client, _ = _client(db_file)
    before = _count(db_file)
    resp = client.post("/api/chat", json={"message": "我每天能学2小时，帮我制定下周计划"})
    assert resp.status_code == 200
    data = resp.get_json()
    assert data["ok"] is True
    assert len(data["pending"]) == 3
    assert data["confirmation_state"] == "pending"
    assert _count(db_file) == before

    sid = data["session_id"]
    resp = client.post("/api/confirm", json={"session_id": sid, "decision": "yes"})
    data = resp.get_json()
    assert data["ok"] is True
    assert "已创建 **3** 条待办" in data["reply"]
    assert _count(db_file) == before + 3


def test_chat_api_rejects_empty_message(db_file):
    client, _ = _client(db_file)
    resp = client.post("/api/chat", json={"message": "  "})
    assert resp.status_code == 400
    assert resp.get_json()["ok"] is False


def test_health(db_file):
    client, _ = _client(db_file)
    data = client.get("/api/health").get_json()
    assert data["ok"] is True
    assert data["reference_date"] == "2026-11-06"
    assert "create_task" in data["tools"]


def test_session_endpoint(db_file):
    client, _ = _client(db_file)
    data = client.post("/api/chat", json={"message": "查看我的全部待办"}).get_json()
    sid = data["session_id"]
    state = client.get(f"/api/session/{sid}").get_json()
    assert state["ok"] is True
    assert state["turns"] == 1
    assert state["history"][0]["role"] == "user"
