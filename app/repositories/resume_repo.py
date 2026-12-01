"""个人简历数据访问：整份存 JSON，段落可自由增删。"""
from __future__ import annotations

import json
from datetime import datetime

from app.db.connection import execute, query


def get() -> dict:
    rows = query("SELECT data, updated_at FROM resume WHERE id = 1")
    if not rows:
        return {"data": {}, "updated_at": ""}
    try:
        data = json.loads(rows[0]["data"] or "{}")
    except (TypeError, ValueError):
        data = {}
    return {"data": data if isinstance(data, dict) else {},
            "updated_at": rows[0]["updated_at"] or ""}


def save(data: dict) -> dict:
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    payload = json.dumps(data if isinstance(data, dict) else {}, ensure_ascii=False)
    execute("UPDATE resume SET data=?, updated_at=? WHERE id=1", (payload, now))
    return {"updated_at": now}
