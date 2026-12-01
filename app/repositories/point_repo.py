"""知识点数据访问。"""
from __future__ import annotations

import uuid
from datetime import datetime

from app.db.connection import execute, query, query_one, tx

_BASE = """
SELECT p.*, t.name AS tech_name, t.domain AS domain, t.color AS color
FROM point p
JOIN tech t ON t.id = p.tech_id
"""


def list_all(domain: str = "", tech_id: int | None = None, status: int | None = None,
             keyword: str = "", include_archived: bool = False) -> list:
    where, params = ["1=1"], []
    if not include_archived:
        where.append("p.archived = 0")
    if domain:
        where.append("t.domain = ?")
        params.append(domain)
    if tech_id:
        where.append("p.tech_id = ?")
        params.append(tech_id)
    if status is not None and status >= 0:
        where.append("p.status = ?")
        params.append(status)
    if keyword:
        where.append("(p.title LIKE ? OR p.detail LIKE ? OR t.name LIKE ?)")
        like = f"%{keyword}%"
        params.extend([like, like, like])
    sql = _BASE + " WHERE " + " AND ".join(where) + " ORDER BY t.sort_order, p.code"
    return query(sql, params)


def get(point_id: int):
    rows = query(_BASE + " WHERE p.id = ?", (point_id,))
    return rows[0] if rows else None


def create(tech_id: int, title: str, detail: str = "",
           importance: int = 2, difficulty: int = 3) -> int:
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    code = "C-" + uuid.uuid4().hex[:8]
    return execute(
        "INSERT INTO point(code, tech_id, title, detail, status, importance, difficulty,"
        " source, archived, created_at, updated_at) VALUES (?,?,?,?,0,?,?,'custom',0,?,?)",
        (code, tech_id, title, detail, importance, difficulty, now, now),
    )


def set_status(point_id: int, status: int) -> None:
    execute("UPDATE point SET status = ?, updated_at = ? WHERE id = ?",
            (status, datetime.now().strftime("%Y-%m-%dT%H:%M:%S"), point_id))


def update_fields(point_id: int, fields: dict) -> None:
    allowed = {"title", "detail", "importance", "difficulty", "archived",
               "doc_path", "doc_dir", "tech_id"}
    sets, params = [], []
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key} = ?")
            params.append(value)
    if not sets:
        return
    sets.append("updated_at = ?")
    params.append(datetime.now().strftime("%Y-%m-%dT%H:%M:%S"))
    params.append(point_id)
    with tx() as conn:
        conn.execute(f"UPDATE point SET {', '.join(sets)} WHERE id = ?", params)


def delete(point_id: int) -> None:
    execute("DELETE FROM point WHERE id = ? AND source = 'custom'", (point_id,))


def bulk_status(tech_id: int, status: int) -> int:
    """把某个技术栈下的知识点整体设为同一状态，返回影响行数。"""
    now = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
    with tx() as conn:
        cur = conn.execute(
            "UPDATE point SET status = ?, updated_at = ? WHERE tech_id = ? AND archived = 0",
            (status, now, tech_id))
        return cur.rowcount


def all_for_score() -> list:
    """评分用：全部有效知识点（含技术栈字段）。"""
    return query(
        "SELECT p.id, p.tech_id, p.status, p.difficulty, p.importance,"
        " t.name AS tech_name, t.domain AS domain"
        " FROM point p JOIN tech t ON t.id = p.tech_id"
        " WHERE p.archived = 0 ORDER BY t.sort_order, p.code"
    )


def count() -> int:
    return int(query_one("SELECT COUNT(*) AS c FROM point WHERE archived = 0")["c"])
