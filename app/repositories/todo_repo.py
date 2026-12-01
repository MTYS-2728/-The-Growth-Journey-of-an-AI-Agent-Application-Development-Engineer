"""首页「个人待办」数据访问。

刻意做得很薄：一条待办就是一行文本 + 是否完成，不挂知识点、不参与算分。
未完成排在前面，已完成的沉到底部。
"""
from __future__ import annotations

from datetime import datetime

from app.db.connection import execute, query, query_one

MAX_ITEMS = 30   # 一屏能扫完的量，超了就不是「小标签」了
MAX_LEN = 60     # 用户要的「几十个字」
_WRITABLE = {"text", "done", "sort_order"}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def list_all() -> list:
    return query("SELECT * FROM todo ORDER BY done, sort_order, id")


def get(todo_id: int):
    return query_one("SELECT * FROM todo WHERE id = ?", (todo_id,))


def count() -> int:
    row = query_one("SELECT COUNT(*) AS n FROM todo")
    return int(row["n"]) if row else 0


def create(text: str) -> int:
    row = query_one("SELECT COALESCE(MAX(sort_order), 0) + 1 AS nxt FROM todo")
    order = int(row["nxt"]) if row else 1
    now = _now()
    return execute(
        "INSERT INTO todo(text, done, sort_order, created_at, updated_at)"
        " VALUES (?, 0, ?, ?, ?)",
        (text, order, now, now),
    )


def update_fields(todo_id: int, fields: dict) -> None:
    if not fields:
        return
    # 列名只允许白名单，值全部走占位符，避免拼 SQL 出问题
    data = {k: v for k, v in fields.items() if k in _WRITABLE}
    if not data:
        return
    data["updated_at"] = _now()
    cols = ", ".join(f"{name} = ?" for name in data)
    execute(f"UPDATE todo SET {cols} WHERE id = ?", (*data.values(), todo_id))


def delete(todo_id: int) -> None:
    execute("DELETE FROM todo WHERE id = ?", (todo_id,))
