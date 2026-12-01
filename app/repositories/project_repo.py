"""个人项目数据访问。"""
from __future__ import annotations

from datetime import datetime

from app.db.connection import execute, query


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def list_all() -> list:
    return query("SELECT * FROM project ORDER BY sort_order ASC, id ASC")


def get(pid: int):
    rows = query("SELECT * FROM project WHERE id = ?", (pid,))
    return rows[0] if rows else None


def create(name: str, intro: str = "", role: str = "", tech_ids: str = "",
           status: int = 0, link: str = "", highlights: str = "") -> int:
    now = _now()
    order = query("SELECT COALESCE(MAX(sort_order), 0) AS m FROM project")[0]["m"]
    return execute(
        "INSERT INTO project(name, intro, role, tech_ids, status, link, highlights,"
        " sort_order, dir, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,'',?,?)",
        (name, intro, role, tech_ids, status, link, highlights, order + 1, now, now),
    )


def update(pid: int, **fields) -> None:
    allowed = {"name", "intro", "role", "tech_ids", "status", "link",
               "highlights", "sort_order", "dir"}
    sets, params = [], []
    for key, value in fields.items():
        if key in allowed:
            sets.append(f"{key}=?")
            params.append(value)
    if not sets:
        return
    sets.append("updated_at=?")
    params.append(_now())
    params.append(pid)
    execute(f"UPDATE project SET {', '.join(sets)} WHERE id=?", tuple(params))


def delete(pid: int) -> None:
    execute("DELETE FROM project WHERE id=?", (pid,))


def reorder(ids: list[int]) -> None:
    for index, pid in enumerate(ids, start=1):
        execute("UPDATE project SET sort_order=? WHERE id=?", (index, pid))
