"""Flask 应用工厂。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from flask import Flask

from . import config
from .agent import Agent, SessionStore
from .db import init_db
from .routes import bp


def create_app(db_path: Optional[str | Path] = None, mode: Optional[str] = None) -> Flask:
    app = Flask(__name__, template_folder="../templates", static_folder="../static")
    app.config["JSON_AS_ASCII"] = False

    target = Path(db_path) if db_path else config.db_path()
    init_db(target, reset=False)

    store = SessionStore()
    agent = Agent(store, str(target), mode=mode)
    app.extensions["study_agent"] = agent
    app.extensions["study_store"] = store

    app.register_blueprint(bp)
    return app
