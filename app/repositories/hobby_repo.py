"""其他技能/爱好数据访问。"""
from __future__ import annotations

import json
from datetime import datetime

from app.db.connection import execute, query


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def list_all() -> list:
    rows = query("SELECT * FROM hobby ORDER BY ai_score DESC, id DESC")
    items = []
    for row in rows:
        item = dict(row)
        try:
            item["ai_payload"] = json.loads(item["ai_payload"] or "{}")
        except json.JSONDecodeError:
            item["ai_payload"] = {}
        items.append(item)
    return items


def get(hobby_id: int):
    rows = query("SELECT * FROM hobby WHERE id = ?", (hobby_id,))
    if not rows:
        return None
    item = dict(rows[0])
    try:
        item["ai_payload"] = json.loads(item["ai_payload"] or "{}")
    except json.JSONDecodeError:
        item["ai_payload"] = {}
    return item


def create(name: str, category: str, level: int, years: float, note: str) -> int:
    now = _now()
    return execute(
        "INSERT INTO hobby(name, category, level, years, note, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?,?)",
        (name, category, level, years, note, now, now),
    )


def update(hobby_id: int, fields: dict) -> None:
    allowed = {"name", "category", "level", "years", "note"}
    sets, params = [], []
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key} = ?")
            params.append(value)
    if not sets:
        return
    sets.append("updated_at = ?")
    params.extend([_now(), hobby_id])
    execute(f"UPDATE hobby SET {', '.join(sets)} WHERE id = ?", params)


def delete(hobby_id: int) -> None:
    execute("DELETE FROM hobby WHERE id = ?", (hobby_id,))


def set_ai(hobby_id: int, score: int | None, payload: dict) -> None:
    execute("UPDATE hobby SET ai_score = ?, ai_payload = ?, ai_updated = ?, updated_at = ?"
            " WHERE id = ?",
            (score, json.dumps(payload, ensure_ascii=False), _now(), _now(), hobby_id))
