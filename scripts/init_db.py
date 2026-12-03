"""初始化 SQLite 数据库并写入附录 C 样例数据。"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.db import init_db  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--db", default=None, help="数据库路径，默认 data/study_agent.db")
    parser.add_argument("--keep", action="store_true", help="保留已有数据库，不重建")
    args = parser.parse_args()
    path = init_db(args.db, reset=not args.keep)
    print(f"数据库已初始化：{path}")


if __name__ == "__main__":
    main()
