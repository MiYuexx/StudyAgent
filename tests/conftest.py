import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.db import init_db  # noqa: E402


@pytest.fixture()
def db_file(tmp_path):
    path = tmp_path / "test.db"
    init_db(path, reset=True)
    return path
