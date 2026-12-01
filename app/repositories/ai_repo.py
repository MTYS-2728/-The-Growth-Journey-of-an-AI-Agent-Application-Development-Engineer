"""AI 评估历史数据访问。"""
from __future__ import annotations

import json
from datetime import datetime

from app.db.connection import execute, query


def create(mode: str, target_type: str, target_id: int | None, title: str,
           score: int | None, verdict: str, payload: dict, model: str) -> int:
    return execute(
        "INSERT INTO ai_review(mode, target_type, target_id, title, score, verdict,"
        " payload, model, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (mode, target_type, target_id, title, score, verdict,
         json.dumps(payload, ensure_ascii=False),
         model, datetime.now().strftime("%Y-%m-%dT%H:%M:%S")),
    )


def list_recent(limit: int = 20) -> list:
    return query("SELECT id, mode, target_type, target_id, title, score, verdict,"
                 " model, created_at FROM ai_review ORDER BY id DESC LIMIT ?", (limit,))


def get(review_id: int):
    rows = query("SELECT * FROM ai_review WHERE id = ?", (review_id,))
    if not rows:
        return None
    row = dict(rows[0])
    try:
        row["payload"] = json.loads(row["payload"] or "{}")
    except json.JSONDecodeError:
        row["payload"] = {}
    return row


def latest_for_point(point_id: int):
    rows = query("SELECT score, verdict, created_at FROM ai_review"
                 " WHERE target_type = 'point' AND target_id = ?"
                 " ORDER BY id DESC LIMIT 1", (point_id,))
    return dict(rows[0]) if rows else None
