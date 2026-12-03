"""选做工具：本地课程资料关键词检索。"""
from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..config import BASE_DIR


def _materials_dir() -> Path:
    return BASE_DIR / "docs" / "materials"


def search_materials(query: str, top_k: int = 3) -> dict:
    query = (query or "").strip()
    if not query:
        return {"count": 0, "hits": [], "note": "检索词为空"}
    terms = [t for t in query.split() if t]
    hits: list[dict] = []
    root = _materials_dir()
    if root.exists():
        for path in sorted(root.glob("*.md")):
            text = path.read_text(encoding="utf-8")
            for idx, line in enumerate(text.splitlines(), start=1):
                if any(term.lower() in line.lower() for term in terms):
                    hits.append(
                        {
                            "file": path.name,
                            "line": idx,
                            "snippet": line.strip()[:160],
                        }
                    )
                    break
    return {"count": len(hits[:top_k]), "hits": hits[:top_k], "source": "本地课程资料目录 docs/materials"}
