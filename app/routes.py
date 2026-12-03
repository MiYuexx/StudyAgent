"""HTTP 路由与 JSON API。"""
from __future__ import annotations

from flask import Blueprint, current_app, jsonify, render_template, request

from . import config

bp = Blueprint("main", __name__)


def _agent():
    return current_app.extensions["study_agent"]


@bp.get("/")
def index():
    return render_template(
        "index.html",
        reference_date=config.reference_date().isoformat(),
        engine_mode=config.engine_mode(),
    )


@bp.post("/api/chat")
def chat():
    payload = request.get_json(silent=True) or {}
    text = str(payload.get("message", "")).strip()
    if not text:
        return jsonify({"ok": False, "error": "message 不能为空"}), 400
    if len(text) > 2000:
        return jsonify({"ok": False, "error": "单条消息不能超过 2000 字"}), 400

    result = _agent().handle_message(payload.get("session_id"), text)
    return jsonify({"ok": True, **result})


@bp.post("/api/confirm")
def confirm():
    payload = request.get_json(silent=True) or {}
    session_id = payload.get("session_id")
    decision = str(payload.get("decision", "")).lower()
    if not session_id:
        return jsonify({"ok": False, "error": "session_id 不能为空"}), 400
    if decision not in ("yes", "no"):
        return jsonify({"ok": False, "error": "decision 只能是 yes 或 no"}), 400

    result = _agent().handle_confirmation(session_id, decision)
    return jsonify({"ok": True, **result})


@bp.get("/api/health")
def health():
    agent = _agent()
    return jsonify(
        {
            "ok": True,
            "reference_date": agent.reference.isoformat(),
            "mode": agent.mode,
            "llm_configured": agent.llm.available,
            "tools": ["get_assignments", "get_tasks", "create_task", "search_materials"],
        }
    )


@bp.get("/api/session/<session_id>")
def session_state(session_id: str):
    store = current_app.extensions["study_store"]
    session = store.get(session_id)
    if not session:
        return jsonify({"ok": False, "error": "session 不存在"}), 404
    return jsonify({"ok": True, **session.public_state(), "history": session.history[-12:], "trace": session.trace[-40:]})


@bp.errorhandler(404)
def not_found(_):
    return jsonify({"ok": False, "error": "not found"}), 404
