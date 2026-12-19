"""技术栈数据访问（两级架构：领域 → 技术栈，状态与权重都在技术栈上）。"""
from __future__ import annotations

from datetime import datetime

from app.db.connection import execute, query, tx


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%dT%H:%M:%S")


def list_all() -> list:
    return query("SELECT * FROM tech ORDER BY sort_order ASC, id ASC")


def get(tech_id: int):
    rows = query("SELECT * FROM tech WHERE id = ?", (tech_id,))
    return rows[0] if rows else None


def get_by_name(name: str):
    # Windows 目录不区分大小写：Vue3 与 vue3 会落到同一个文件夹，重名检测必须也不区分
    rows = query("SELECT * FROM tech WHERE name = ? COLLATE NOCASE", (name,))
    return rows[0] if rows else None


def create(name: str, domain: str, color: str) -> int:
    max_order = query("SELECT COALESCE(MAX(sort_order), 0) AS m FROM tech")[0]["m"]
    return execute(
        "INSERT INTO tech(name, domain, color, source, sort_order, updated_at)"
        " VALUES (?,?,?,'custom',?,?)",
        (name, domain, color, max_order + 1, _now()),
    )


def delete(tech_id: int) -> None:
    # 内置与自定义技术栈都允许删除（资料目录由调用方先归档）
    execute("DELETE FROM tech WHERE id = ?", (tech_id,))


def rename(tech_id: int, name: str, domain: str) -> None:
    execute("UPDATE tech SET name = ?, domain = ? WHERE id = ?", (name, domain, tech_id))


def update(tech_id: int, name: str | None = None, color: str | None = None,
           intro: str | None = None, status: int | None = None,
           importance: int | None = None, difficulty: int | None = None,
           domain: str | None = None) -> None:
    sets, params = [], []
    if name is not None:
        sets.append("name=?"); params.append(name)
    if color is not None:
        sets.append("color=?"); params.append(color)
    if intro is not None:
        sets.append("intro=?"); params.append(intro)
    if domain is not None:
        sets.append("domain=?"); params.append(domain)
    if status is not None:
        sets.append("status=?"); params.append(status)
        sets.append("updated_at=?"); params.append(_now())
    if importance is not None:
        sets.append("importance=?"); params.append(importance)
    if difficulty is not None:
        sets.append("difficulty=?"); params.append(difficulty)
    if not sets:
        return
    params.append(tech_id)
    execute(f"UPDATE tech SET {', '.join(sets)} WHERE id=?", tuple(params))


def set_status(tech_id: int, status: int) -> None:
    execute("UPDATE tech SET status = ?, updated_at = ? WHERE id = ?",
            (status, _now(), tech_id))


def reorder(ids: list[int]) -> None:
    """按给定 id 顺序重写 sort_order（只动 tech 自己，不动领域）。"""
    with tx() as conn:
        for order, tech_id in enumerate(ids, start=1):
            conn.execute("UPDATE tech SET sort_order = ? WHERE id = ?", (order, tech_id))
