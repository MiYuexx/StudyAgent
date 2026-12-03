"""全局配置。

所有配置均可用环境变量覆盖，便于测试与换机复现。
"""
from __future__ import annotations

import os
from datetime import date
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent


def data_dir() -> Path:
    return Path(os.getenv("STUDYAGENT_DATA_DIR", str(BASE_DIR / "data")))


def db_path() -> Path:
    return Path(os.getenv("STUDYAGENT_DB", str(data_dir() / "study_agent.db")))


def log_path() -> Path:
    return Path(os.getenv("STUDYAGENT_LOG", str(BASE_DIR / "logs" / "trace.jsonl")))


def reference_date() -> date:
    """评估基准日。附录 C 规定为 2026-11-06，可通过环境变量覆盖。"""
    raw = os.getenv("STUDYAGENT_REFERENCE_DATE", "2026-11-06")
    return date.fromisoformat(raw)


def llm_api_key() -> str:
    return os.getenv("LLM_API_KEY") or os.getenv("DEEPSEEK_API_KEY") or ""


def llm_base_url() -> str:
    return os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")


def llm_model() -> str:
    return os.getenv("LLM_MODEL", "deepseek-chat")


def engine_mode() -> str:
    """auto: 有密钥走 LLM，否则本地规划器；local: 强制本地；llm: 强制 LLM。"""
    return os.getenv("AGENT_ENGINE", "auto").lower()


def request_timeout() -> int:
    return int(os.getenv("LLM_TIMEOUT", "40"))
